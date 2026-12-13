
from sentence_transformers import SentenceTransformer

# Load the pretrained embedding model
model = SentenceTransformer("all-MiniLM-L6-v2")


def generate_embeddings(texts):
    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        show_progress_bar=True
    )

    return embeddings


if __name__ == "__main__":
    sample_texts = [
        "Peanuts are a common food allergen.",
        "Peanut allergy can cause serious reactions.",
        "Walking improves physical fitness."
    ]

    vectors = generate_embeddings(sample_texts)

    print("Number of vectors:", len(vectors))
    print("Dimensions per vector:", len(vectors[0]))
    print("First vector:", vectors[0][:10])
