
from pathlib import Path

import chromadb

from .ingestion import extract_pdf
from .chunking import create_chunks
from .embeddings import generate_embeddings


# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Document directories
DOCUMENT_DIRS = {
    "food_safety": BASE_DIR / "documents" / "food_safety",
    "nutrition": BASE_DIR / "documents" / "nutrition",
}

# Persistent ChromaDB storage
client = chromadb.PersistentClient(
    path=str(BASE_DIR / "chromaDB")
)

collection = client.get_or_create_collection(
    name="safebite_knowledge",
    metadata={"hnsw:space": "cosine"}
)


def store_chunks(chunks, source_id):

    if not chunks:
        print(f"No chunks to store for {source_id}")
        return

    texts = [chunk["text"] for chunk in chunks]

    print(f"Generating embeddings for {source_id}...")

    embeddings = generate_embeddings(texts)

    ids = [
        f"{source_id}_chunk_{i}"
        for i in range(len(chunks))
    ]

    metadatas = [
        {
            "source": chunk["source"],
            "source_id": source_id,
            "category": chunk["category"],
            "page_start": chunk["page_start"],
            "page_end": chunk["page_end"]
        }
        for chunk in chunks
    ]

    # Remove previous chunks from this document
    collection.delete(
        where={"source_id": source_id}
    )

    batch_size = 50

    for start in range(0, len(chunks), batch_size):
        end = start + batch_size

        collection.upsert(
            ids=ids[start:end],
            documents=texts[start:end],
            embeddings=embeddings[start:end].tolist(),
            metadatas=metadatas[start:end]
        )

    print(f"Stored {len(chunks)} chunks from {source_id}")


def ingest_folder(folder_path, category):

    if not folder_path.exists():
        print(f"Folder not found: {folder_path}")
        return

    pdf_files = list(folder_path.glob("*.pdf"))

    print(f"\nFound {len(pdf_files)} PDFs in {category}")

    for pdf_path in pdf_files:

        print(f"\nProcessing: {pdf_path.name}")

        try:
            pages = extract_pdf(str(pdf_path))

            if not pages:
                print(f"No readable text: {pdf_path.name}")
                continue

            chunks = create_chunks(pages)

            source_id = f"{category}_{pdf_path.stem}"

            # Attach category to every chunk
            for chunk in chunks:
                chunk["category"] = category

            store_chunks(chunks, source_id)

        except Exception as e:
            print(f"ERROR processing {pdf_path.name}: {e}")


def ingest_all_documents():

    print("Starting SafeBite knowledge ingestion...")

    for category, folder_path in DOCUMENT_DIRS.items():
        ingest_folder(folder_path, category)

    print("\nIngestion completed!")
    print("Total records in ChromaDB:", collection.count())


if __name__ == "__main__":
    ingest_all_documents()
