"""Download the embedding model into HF_HOME before running the service."""
from sentence_transformers import SentenceTransformer

SentenceTransformer("intfloat/multilingual-e5-small", device="cpu")
print("Semantic model cached and ready.")
