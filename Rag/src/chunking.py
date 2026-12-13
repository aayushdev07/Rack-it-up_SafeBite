
from .ingestion import extract_pdf


def create_chunks(pages, chunk_size=500, overlap=75):

    if overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk size")

    words_with_pages = []

    for page_data in pages:
        words = page_data["text"].split()

        for word in words:
            words_with_pages.append({
                "word": word,
                "page": page_data["page"]
            })

    chunks = []
    step = chunk_size - overlap

    for start in range(0, len(words_with_pages), step):

        batch = words_with_pages[start:start + chunk_size]

        if not batch:
            break

        text = " ".join(item["word"] for item in batch)

        chunks.append({
            "text": text,
            "source": pages[0]["source"],
            "page_start": batch[0]["page"],
            "page_end": batch[-1]["page"]
        })

    return chunks


if __name__ == "__main__":

    pages = extract_pdf(
        "documents/food_safety/sample.pdf"
    )

    chunks = create_chunks(pages)

    print("Total chunks:", len(chunks))
    print("\nFirst chunk:")
    print(chunks[0]["text"][:500])
    print("\nMetadata:", {
        "source": chunks[0]["source"],
        "page_start": chunks[0]["page_start"],
        "page_end": chunks[0]["page_end"]
    })
