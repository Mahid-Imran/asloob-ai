from qdrant_client import QdrantClient
from qdrant_client import models


QDRANT_URL = "http://localhost:6333"

COLLECTION_NAME = "asloob_exact_full"


client = QdrantClient(
    url=QDRANT_URL,
    timeout=3600
)


print("=" * 80)
print("ASLOOB - MOVE HASH INDEX TO COLD STORAGE")
print("=" * 80)


# ---------------------------------------------------------
# CHECK COLLECTION
# ---------------------------------------------------------

if not client.collection_exists(
    COLLECTION_NAME
):
    raise RuntimeError(
        f"Collection not found: {COLLECTION_NAME}"
    )


info = client.get_collection(
    COLLECTION_NAME
)


print("\nCollection:")
print(COLLECTION_NAME)

print("\nPoints:")
print(info.points_count)

print("\nCurrent sentence_hash index:")
print(
    info.payload_schema.get(
        "sentence_hash"
    )
)


# ---------------------------------------------------------
# CHANGE sentence_hash INDEX MEMORY TIER
# ---------------------------------------------------------

print("\nChanging sentence_hash index to COLD...")

print(
    "This can take time because the collection "
    "contains millions of points."
)


client.create_payload_index(
    collection_name=COLLECTION_NAME,

    field_name="sentence_hash",

    field_schema=models.KeywordIndexParams(
        type=models.KeywordIndexType.KEYWORD,
        memory=models.Memory.COLD
    ),

    wait=True
)


# ---------------------------------------------------------
# VERIFY
# ---------------------------------------------------------

info = client.get_collection(
    COLLECTION_NAME
)


print("\nUpdated sentence_hash index:")

print(
    info.payload_schema.get(
        "sentence_hash"
    )
)


print("\n" + "=" * 80)

print(
    "INDEX UPDATE COMPLETE"
)

print("=" * 80)