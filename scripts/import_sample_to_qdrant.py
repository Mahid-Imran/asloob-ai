import json
import uuid

from qdrant_client import models

from src.database import (
    get_client,
    COLLECTION_NAME
)


INPUT_FILE = (
    r"D:\Asloob\data\processed"
    r"\culturax_exact_unique.jsonl"
)


client = get_client()


BATCH_SIZE = 200

batch = []

total_inserted = 0


def make_point_id(sentence_hash):

    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            sentence_hash
        )
    )


def upload_batch(points):

    global total_inserted

    if not points:
        return

    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points,
        wait=True
    )

    total_inserted += len(points)

    print(
        "Inserted:",
        total_inserted
    )


with open(
    INPUT_FILE,
    "r",
    encoding="utf-8"
) as file:

    for line in file:

        item = json.loads(line)

        point_id = make_point_id(
            item["sentence_hash"]
        )

        payload = {
            "original_text":
                item["original_text"],

            "normalized_text":
                item["normalized_text"],

            "sentence_hash":
                item["sentence_hash"],

            "sources":
                item["sources"],

            "source_count":
                item["source_count"],

            "corpus":
                "CulturaX_Urdu"
        }

        point = models.PointStruct(
            id=point_id,
            vector={},
            payload=payload
        )

        batch.append(point)

        if len(batch) >= BATCH_SIZE:

            upload_batch(batch)

            batch = []


# Upload remaining records
upload_batch(batch)


print("\nImport complete.")

print(
    "Total inserted:",
    total_inserted
)