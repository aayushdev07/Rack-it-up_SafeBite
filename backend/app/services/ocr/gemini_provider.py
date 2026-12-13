"""Gemini Vision OCR provider — extracts structured ingredients & nutrition from food labels."""

from __future__ import annotations

import base64
import inspect
import io
import json
import logging
import re
import time
from typing import Any

import httpx

from app.config import get_settings
from app.services.ocr.base import OCRProvider, OCRResult

log = logging.getLogger("safebite.ocr.gemini")

_PROMPT = """You are a food-label OCR and nutrition-extraction assistant.
Read the uploaded food packaging image carefully and return ONLY a valid JSON object (no markdown fences, no commentary) with this exact schema:
{
  "product_name": "string or empty string if not visible",
  "raw_text": "full transcribed text from ingredients, allergens, and nutrition panel",
  "ingredients": ["ingredient 1", "ingredient 2"],
  "contains_allergens": ["milk", "soy"],
  "may_contain_allergens": ["tree nuts", "wheat", "barley"],
  "nutrition_per_100g": {
    "calories": null,
    "protein_g": null,
    "carbs_g": null,
    "sugar_g": null,
    "fat_g": null,
    "saturated_fat_g": null,
    "fiber_g": null,
    "sodium_mg": null,
    "potassium_mg": null
  },
  "confidence": 0.9
}

Rules:
- Read ALL columns of the nutrition panel carefully (often printed as Per 100g / Per Serve).
- Extract ingredients in order as listed on the pack, preserving key additive codes (e.g., 442, 476).
- Separate "Contains" allergens into "contains_allergens" and "May contain" allergens into "may_contain_allergens" (all lowercase).
- Normalize nutrition values to per 100g (or per 100ml if liquid) as plain numbers without units. If a value is cut off or unreadable, set it to null.
- Set "confidence" between 0.0 and 1.0 based on image legibility. If the image is not a food label or completely unreadable, set "confidence": 0.1 and leave "ingredients": [].
"""


def _prepare_image(image_bytes: bytes) -> tuple[bytes, str]:
    """Resize oversized camera photos (max 2048px) so tiny nutrition text stays sharp while uploading fast."""
    try:
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(image_bytes)) as img:
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            max_dim = 2048
            if max(img.size) > max_dim:
                img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=88, optimize=True)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        if image_bytes.startswith(b"\x89PNG"):
            return image_bytes, "image/png"
        if image_bytes.startswith(b"RIFF") and b"WEBP" in image_bytes[:16]:
            return image_bytes, "image/webp"
        return image_bytes, "image/jpeg"


def _to_float(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    if isinstance(val, str):
        m = re.search(r"-?\d+(?:\.\d+)?", val)
        if m:
            return float(m.group(0))
    return None


class GeminiOCR(OCRProvider):
    name = "gemini"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        **kwargs: Any,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.OCR_API_KEY
        self.model = model or settings.GEMINI_MODEL
        self.fallback_model = getattr(settings, "GEMINI_ANALYSIS_MODEL", "") or "gemini-2.5-flash"

    def _call_model(self, model_name: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent"
        )
        headers = {
            "x-goog-api-key": self.api_key.strip(),
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if not resp.is_success:
                log.error("Gemini OCR error (%s) on %s: %s", resp.status_code, model_name, resp.text)
                resp.raise_for_status()
            return resp.json()

    def extract_text(
        self,
        image_bytes: bytes,
        filename: str = "",
        lang: str = "eng",
        **kwargs: Any,
    ) -> OCRResult:
        if not self.api_key:
            raise RuntimeError("OCR_API_KEY is not configured for Gemini OCR.")

        compact_bytes, mime = _prepare_image(image_bytes)
        b64 = base64.b64encode(compact_bytes).decode("ascii")
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": _PROMPT},
                        {"inline_data": {"mime_type": mime, "data": b64}},
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 1536,
                "responseMimeType": "application/json",
            },
        }

        models_to_try = [self.model, self.model]
        if self.fallback_model and self.fallback_model != self.model:
            models_to_try.append(self.fallback_model)

        data: dict[str, Any] | None = None
        for idx, m_name in enumerate(models_to_try):
            try:
                data = self._call_model(m_name, payload, timeout=45.0)
                break
            except (httpx.ReadTimeout, httpx.HTTPStatusError) as exc:
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else "timeout"
                if idx < len(models_to_try) - 1:
                    log.warning("Gemini OCR (%s) hit %s, retrying...", m_name, status)
                    time.sleep(1.0)
                    continue
                raise

        assert data is not None
        parts = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [])
        )
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
        parsed = json.loads(cleaned)

        raw_nutr = parsed.get("nutrition_per_100g") or {}
        nutrition: dict[str, float] = {}
        if isinstance(raw_nutr, dict):
            for k, v in raw_nutr.items():
                num = _to_float(v)
                if num is not None:
                    nutrition[str(k)] = num

        ingredients = [str(i).strip() for i in (parsed.get("ingredients") or []) if str(i).strip()]
        contains = [
            str(a).strip().lower()
            for a in (parsed.get("contains_allergens") or parsed.get("allergens") or [])
            if str(a).strip()
        ]
        may_contain = [
            str(a).strip().lower()
            for a in (parsed.get("may_contain_allergens") or [])
            if str(a).strip()
        ]
        all_allergens = list(dict.fromkeys(contains + may_contain))
        product_name = str(parsed.get("product_name") or "").strip() or None
        confidence = _to_float(parsed.get("confidence"))
        if confidence is None:
            confidence = 0.85 if ingredients else 0.15

        lines: list[str] = []
        if product_name:
            lines.append(f"Product: {product_name}")
        if ingredients:
            lines.append(f"Ingredients: {', '.join(ingredients)}.")
        if contains:
            lines.append(f"Contains: {', '.join(contains)}.")
        if may_contain:
            lines.append(f"May contain: {', '.join(may_contain)}.")
        if nutrition:
            lines.append("Nutrition Information per 100g:")
            nutr_map = {
                "calories": ("Calories", "kcal"),
                "protein_g": ("Protein", "g"),
                "carbs_g": ("Carbohydrates", "g"),
                "sugar_g": ("Sugar", "g"),
                "fat_g": ("Total Fat", "g"),
                "saturated_fat_g": ("Saturated Fat", "g"),
                "fiber_g": ("Dietary Fiber", "g"),
                "sodium_mg": ("Sodium", "mg"),
                "potassium_mg": ("Potassium", "mg"),
            }
            for key, (label, unit) in nutr_map.items():
                if key in nutrition:
                    lines.append(f"{label}: {nutrition[key]} {unit}")

        raw_fallback = str(parsed.get("raw_text") or "").strip()
        formatted_text = "\n".join(lines) if lines else raw_fallback

        warnings: list[str] = []
        if confidence < 0.6:
            warnings.append("Low image clarity; verify extracted ingredients and nutrition values.")

        candidate_fields: dict[str, Any] = {
            "text": formatted_text,
            "raw_text": formatted_text,
            "warnings": warnings,
            "ingredients": ingredients,
            "nutrition_per_100g": nutrition,
            "confidence": confidence,
            "provider": self.name,
            "product_name": product_name,
            "allergens": all_allergens,
        }
        valid_params = set(inspect.signature(OCRResult).parameters.keys())
        filtered_fields = {k: v for k, v in candidate_fields.items() if k in valid_params}
        return OCRResult(**filtered_fields)

    def extract(self, image_bytes: bytes, filename: str = "", lang: str = "eng", **kwargs: Any) -> OCRResult:
        return self.extract_text(image_bytes, filename=filename, lang=lang, **kwargs)