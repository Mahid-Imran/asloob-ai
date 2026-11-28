from qdrant_client import QdrantClient
from qdrant_client import models


QDRANT_URL = "http://localhost:6333"

FULL_COLLECTION = "asloob_exact_full"


client = QdrantClient(
    url=QDRANT_URL
)


# ---------------------------------------------------------
# CHECK IF COLLECTION ALREADY EXISTS
# ---------------------------------------------------------

if client.collection_exists(
    FULL_COLLECTION
):

    print(
        f"Collection '{FULL_COLLECTION}' already exists."
    )


else:

    # -----------------------------------------------------
    # CREATE COLLECTION
    # -----------------------------------------------------

    client.create_collection(
        collection_name=FULL_COLLECTION,

        # Exact plagiarism does not need vectors yet
        vectors_config={}
    )

    print(
        f"Collection '{FULL_COLLECTION}' created successfully."
    )


# ---------------------------------------------------------
# CREATE INDEX FOR EXACT HASH SEARCH
# ---------------------------------------------------------

client.create_payload_index(
    collection_name=FULL_COLLECTION,
    field_name="sentence_hash",
    field_schema=models.PayloadSchemaType.KEYWORD,
    wait=True
)


print(
    "Keyword index created on 'sentence_hash'."
)

print(
    "\nFull exact-plagiarism collection is ready."
)