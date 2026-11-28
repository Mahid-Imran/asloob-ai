import uuid

from qdrant_client import QdrantClient
from qdrant_client import models

from src.culturax_reader import (
    read_parquet_batches
)

from src.text_preprocessor import (
    process_document
)


# =========================================================
# CONFIGURATION
# =========================================================

QDRANT_URL = "http://localhost:6333"

COLLECTION_NAME = "asloob_exact_full"

FILE_PATH = (
    r"D:\Asloob\data\raw"
    r"\CulturaX_Urdu\ur"
    r"\ur_part_00000.parquet"
)

PARQUET_FILE_NAME = "ur_part_00000.parquet"


DOCUMENT_BATCH_SIZE = 100

QDRANT_BATCH_SIZE = 500


# =========================================================
# CONNECT TO QDRANT
# =========================================================

client = QdrantClient(
    url=QDRANT_URL
)


# =========================================================
# DETERMINISTIC POINT ID
# =========================================================

def create_point_id(
    parquet_file,
    document_id,
    sentence_number,
    sentence_hash
):

    unique_key = (
        f"{parquet_file}|"
        f"{document_id}|"
        f"{sentence_number}|"
        f"{sentence_hash}"
    )

    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            unique_key
        )
    )


# =========================================================
# QDRANT UPLOAD FUNCTION
# =========================================================

def upload_points(points):

    if not points:
        return

    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points,
        wait=True
    )


# =========================================================
# STATISTICS
# =========================================================

total_documents = 0
total_sentences = 0
total_inserted = 0
empty_documents = 0


qdrant_batch = []


# =========================================================
# READ PARQUET IN SMALL BATCHES
# =========================================================

for batch_number, df in read_parquet_batches(
    FILE_PATH,
    batch_size=DOCUMENT_BATCH_SIZE
):

    print("\n" + "=" * 80)

    print(
        "DOCUMENT BATCH:",
        batch_number
    )

    print(
        "Documents:",
        len(df)
    )


    # =====================================================
    # PROCESS DOCUMENTS
    # =====================================================

    for row_position, row in df.iterrows():

        text = row["text"]


        # -------------------------------------------------
        # SKIP EMPTY DOCUMENTS
        # -------------------------------------------------

        if not isinstance(text, str):

            empty_documents += 1

            continue


        if not text.strip():

            empty_documents += 1

            continue


        total_documents += 1


        # -------------------------------------------------
        # CREATE DOCUMENT ID
        # -------------------------------------------------

        document_id = (
            f"ur00000_"
            f"batch{batch_number:06d}_"
            f"doc{row_position}"
        )


        # -------------------------------------------------
        # PREPROCESS DOCUMENT
        # -------------------------------------------------

        sentences = process_document(
            text=text,
            url=row["url"],
            source=row["source"],
            timestamp=row["timestamp"],
            document_id=document_id
        )


        total_sentences += len(
            sentences
        )


        # -------------------------------------------------
        # CREATE QDRANT POINT FOR EVERY SENTENCE OCCURRENCE
        # -------------------------------------------------

        for sentence in sentences:

            point_id = create_point_id(

                parquet_file=
                    PARQUET_FILE_NAME,

                document_id=
                    document_id,

                sentence_number=
                    sentence[
                        "sentence_number"
                    ],

                sentence_hash=
                    sentence[
                        "sentence_hash"
                    ]
            )


            payload = {

                "sentence_hash":
                    sentence[
                        "sentence_hash"
                    ],

                "original_text":
                    sentence[
                        "original_text"
                    ],

                "normalized_text":
                    sentence[
                        "normalized_text"
                    ],

                "source_url":
                    sentence[
                        "source_url"
                    ],

                "source_dataset":
                    sentence[
                        "source_dataset"
                    ],

                "timestamp":
                    sentence[
                        "timestamp"
                    ],

                "document_id":
                    document_id,

                "sentence_number":
                    sentence[
                        "sentence_number"
                    ],

                "parquet_file":
                    PARQUET_FILE_NAME,

                "corpus":
                    "CulturaX_Urdu"
            }


            point = models.PointStruct(
                id=point_id,
                vector={},
                payload=payload
            )


            qdrant_batch.append(
                point
            )


            # ---------------------------------------------
            # SEND TO QDRANT IN GROUPS OF 500
            # ---------------------------------------------

            if len(
                qdrant_batch
            ) >= QDRANT_BATCH_SIZE:

                upload_points(
                    qdrant_batch
                )

                total_inserted += len(
                    qdrant_batch
                )

                print(
                    "Qdrant points inserted:",
                    total_inserted
                )

                qdrant_batch = []


    print(
        "Total documents processed:",
        total_documents
    )

    print(
        "Valid sentences generated:",
        total_sentences
    )


    # =====================================================
    # TEST ONLY FIRST 2 DOCUMENT BATCHES
    #
    # 2 × 100 = 200 DOCUMENTS
    # =====================================================

    if batch_number == 2:

        break


# =========================================================
# INSERT REMAINING POINTS
# =========================================================

if qdrant_batch:

    upload_points(
        qdrant_batch
    )

    total_inserted += len(
        qdrant_batch
    )


# =========================================================
# FINAL TEST SUMMARY
# =========================================================

print("\n")
print("=" * 80)

print(
    "PHASE 6 STEP 3 TEST COMPLETE"
)

print("=" * 80)

print(
    "Documents processed:",
    total_documents
)

print(
    "Empty documents:",
    empty_documents
)

print(
    "Valid sentences:",
    total_sentences
)

print(
    "Qdrant points inserted:",
    total_inserted
)

print(
    "Collection:",
    COLLECTION_NAME
)

print("=" * 80)