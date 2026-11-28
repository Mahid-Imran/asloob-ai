from qdrant_client import QdrantClient

client = QdrantClient(
    url="http://localhost:6333"
)

result = client.get_collections()

print(result)
print("Qdrant connection successful!")