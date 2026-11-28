from src.database import (
    get_client,
    COLLECTION_NAME
)


client = get_client()


info = client.get_collection(
    COLLECTION_NAME
)


print(
    "Collection:",
    COLLECTION_NAME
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