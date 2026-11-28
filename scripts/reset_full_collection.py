from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client import models


QDRANT_URL = "http://localhost:6333"

COLLECTION_NAME = "asloob_exact_full"

CHECKPOINT_FILE = Path(
    r"D:\Asloob\data\checkpoints"
    r"\full_import_checkpoint.json"
)


client = QdrantClient(
    url=QDRANT_URL
)


# ---------------------------------------------------------
# DELETE OLD FULL COLLECTION
# ---------------------------------------------------------

if client.collection_exists(
    COLLECTION_NAME
):

    print(
        f"Deleting old collection: {COLLECTION_NAME}"
    )

    client.delete_collection(
        collection_name=COLLECTION_NAME
    )


# ---------------------------------------------------------
# CREATE CLEAN FULL COLLECTION
# ---------------------------------------------------------

client.create_collection(
    collection_name=COLLECTION_NAME,
    vectors_config={}
)


print(
    f"Created clean collection: {COLLECTION_NAME}"
)


# ---------------------------------------------------------
# CREATE HASH INDEX
# ---------------------------------------------------------

client.create_payload_index(
    collection_name=COLLECTION_NAME,
    field_name="sentence_hash",
    field_schema=models.PayloadSchemaType.KEYWORD,
    wait=True
)


print(
    "Created keyword index on sentence_hash."
)


# ---------------------------------------------------------
# DELETE OLD CHECKPOINT
# ---------------------------------------------------------

if CHECKPOINT_FILE.exists():

    CHECKPOINT_FILE.unlink()

    print(
        "Old checkpoint deleted."
    )


print("\nFull collection reset successfully.")