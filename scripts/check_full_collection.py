from qdrant_client import QdrantClient


client = QdrantClient(
    url="http://localhost:6333"
)


collection_name = "asloob_exact_full"


info = client.get_collection(
    collection_name
)


print(
    "Collection:",
    collection_name
)

print(
    "Points:",
    info.points_count
)

print(
    "Payload schema:"
)

print(
    info.payload_schema
)