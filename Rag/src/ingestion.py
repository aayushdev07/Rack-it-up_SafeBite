
from pathlib import Path
from pypdf import PdfReader


def extract_pdf(file_path: str):
    reader = PdfReader(file_path)

    pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        if text.strip():
            pages.append({
                "text": text,
                "page": page_number,
                "source": Path(file_path).name
            })

    return pages


if __name__ == "__main__":
    result = extract_pdf(
        "documents/food_safety/sample.pdf"
    )

    print(f"Extracted {len(result)} pages")

    if result:
        print("\nFirst page content:\n")
        print(result[0]["text"][:1000])

