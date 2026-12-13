
from pathlib import Path

import chromadb

from .embeddings import generate_embeddings


# Resolve project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Connect to persistent ChromaDB
client = chromadb.PersistentClient(
    path=str(BASE_DIR / "chromaDB")
)

collection = client.get_collection(
    name="safebite_knowledge"
)


def search_knowledge(question, top_k=5, category=None):

    # Apply category filter when provided
    where_filter = (
        {"category": category}
        if category
        else None
    )

    # Count matching records correctly
    if where_filter:
        matching_records = collection.get(
            where=where_filter,
            include=[]
        )
        total_records = len(matching_records["ids"])
    else:
        total_records = collection.count()

    if total_records == 0:
        return []

    # Generate query embedding
    query_embedding = generate_embeddings([question])

    # Prepare query arguments
    query_args = {
        "query_embeddings": query_embedding.tolist(),
        "n_results": min(top_k, total_records)
    }

    if where_filter:
        query_args["where"] = where_filter

    # Retrieve relevant chunks
    results = collection.query(**query_args)

    retrieved_chunks = []

    if not results["documents"] or not results["documents"][0]:
        return []

    for i in range(len(results["documents"][0])):

        metadata = results["metadatas"][0][i]

        retrieved_chunks.append({
            "text": results["documents"][0][i],
            "source": metadata["source"],
            "category": metadata["category"],
            "page_start": metadata["page_start"],
            "page_end": metadata["page_end"],
            "distance": results["distances"][0][i]
        })

    return retrieved_chunks


def get_relevant_context(question, top_k=5, category=None):

    chunks = search_knowledge(
        question=question,
        top_k=top_k,
        category=category
    )

    context_parts = []
    sources = []

    for chunk in chunks:

        context_parts.append(
            f"""
Source: {chunk['source']}
Category: {chunk['category']}
Pages: {chunk['page_start']} - {chunk['page_end']}

Content:
{chunk['text']}
"""
        )

        sources.append({
            "source": chunk["source"],
            "category": chunk["category"],
            "page_start": chunk["page_start"],
            "page_end": chunk["page_end"]
        })

    return {
        "context": "\n".join(context_parts),
        "sources": sources
    }


if __name__ == "__main__":

    question = "What are the allergen labelling requirements?"

    result = get_relevant_context(
        question=question,
        top_k=5,
        category="food_safety"
    )

    print("\nRETRIEVED CONTEXT:")
    print(result["context"])

    print("\nSOURCE REFERENCES:")

    for source in result["sources"]:
        print(source)
