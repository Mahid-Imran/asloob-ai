import os
import uuid

from pathlib import Path

from dotenv import load_dotenv

from qdrant_client import (
    QdrantClient,
    models
)

from src.culturax_reader import (
    read_parquet_row_groups
)

from src.text_preprocessor import (
    process_document
)

from src.checkpoint import (
    load_checkpoint,
    save_checkpoint
)


# =========================================================
# CONFIG
# =========================================================

load_dotenv()


QDRANT_URL = os.getenv(
    "QDRANT_URL",
    "http://localhost:6333"
)


COLLECTION_NAME = os.getenv(
    "QDRANT_FULL_COLLECTION",
    "asloob_exact_full"
)


FILE_PATH = Path(
    r"D:\Asloob\data\raw"
    r"\CulturaX_Urdu\ur"
    r"\ur_part_00000.parquet"
)


PARQUET_FILE_NAME = (
    FILE_PATH.name
)


QDRANT_BATCH_SIZE = 500


# IMPORTANT:
# For checkpoint testing we process
# only ONE row group per program run.
MAX_ROW_GROUPS_THIS_RUN = 1


# =========================================================
# QDRANT CONNECTION
# =========================================================

client = QdrantClient(
    url=QDRANT_URL,
    timeout=120
)


if not client.collection_exists(
    COLLECTION_NAME
):

    raise RuntimeError(
        f"Collection does not exist: "
        f"{COLLECTION_NAME}"
    )


# =========================================================
# STABLE POINT ID
# =========================================================

def create_point_id(
    parquet_file,
    row_group_index,
    document_position,
    sentence_number,
    sentence_hash
):

    unique_key = (
        f"{parquet_file}|"
        f"rg:{row_group_index}|"
        f"doc:{document_position}|"
        f"sentence:{sentence_number}|"
        f"hash:{sentence_hash}"
    )


    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            unique_key
        )
    )


# =========================================================
# UPLOAD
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
# LOAD CHECKPOINT
# =========================================================

checkpoint = load_checkpoint()


start_row_group = checkpoint[
    "next_row_group"
]


print("\n" + "=" * 80)

print("CHECKPOINT LOADED")

print("=" * 80)

print(
    "Starting from row group:",
    start_row_group
)

print(
    "Previous documents processed:",
    checkpoint["documents_processed"]
)

print(
    "Previous points inserted:",
    checkpoint["points_inserted"]
)


# =========================================================
# IMPORT
# =========================================================

row_groups_processed_this_run = 0


for (
    row_group_index,
    total_row_groups,
    df
) in read_parquet_row_groups(
    FILE_PATH,
    start_row_group=start_row_group
):


    print("\n")
    print("=" * 80)

    print(
        f"ROW GROUP "
        f"{row_group_index + 1}"
        f"/{total_row_groups}"
    )

    print(
        "Documents in row group:",
        len(df)
    )


    qdrant_batch = []


    row_group_documents = 0
    row_group_empty = 0
    row_group_sentences = 0
    row_group_inserted = 0


    # =====================================================
    # DOCUMENTS
    # =====================================================

    for document_position, row in (
        df.reset_index(
            drop=True
        ).iterrows()
    ):

        text = row["text"]


        if not isinstance(
            text,
            str
        ):

            row_group_empty += 1
            continue


        if not text.strip():

            row_group_empty += 1
            continue


        row_group_documents += 1


        # Stable document ID
        document_id = (

            f"{FILE_PATH.stem}_"

            f"rg{row_group_index:05d}_"

            f"doc{document_position:05d}"
        )


        sentences = process_document(

            text=text,

            url=row["url"],

            source=row["source"],

            timestamp=row["timestamp"],

            document_id=document_id
        )


        row_group_sentences += len(
            sentences
        )


        # =================================================
        # SENTENCES
        # =================================================

        for sentence in sentences:


            point_id = create_point_id(

                parquet_file=
                    PARQUET_FILE_NAME,

                row_group_index=
                    row_group_index,

                document_position=
                    document_position,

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
                    str(
                        sentence[
                            "timestamp"
                        ]
                    ),

                "document_id":
                    document_id,

                "sentence_number":
                    sentence[
                        "sentence_number"
                    ],

                "parquet_file":
                    PARQUET_FILE_NAME,

                "row_group":
                    row_group_index,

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


            # =============================================
            # UPLOAD 500 AT A TIME
            # =============================================

            if len(
                qdrant_batch
            ) >= QDRANT_BATCH_SIZE:


                upload_points(
                    qdrant_batch
                )


                row_group_inserted += len(
                    qdrant_batch
                )


                print(
                    "Inserted in current row group:",
                    row_group_inserted
                )


                qdrant_batch = []


    # =====================================================
    # UPLOAD REMAINING POINTS
    # =====================================================

    if qdrant_batch:

        upload_points(
            qdrant_batch
        )


        row_group_inserted += len(
            qdrant_batch
        )


    # =====================================================
    # UPDATE OVERALL CHECKPOINT
    #
    # IMPORTANT:
    # Save checkpoint ONLY after the complete
    # row group was safely inserted.
    # =====================================================

    checkpoint[
        "documents_processed"
    ] += row_group_documents


    checkpoint[
        "empty_documents"
    ] += row_group_empty


    checkpoint[
        "valid_sentences"
    ] += row_group_sentences


    checkpoint[
        "points_inserted"
    ] += row_group_inserted


    # Next run starts from following row group
    checkpoint[
        "next_row_group"
    ] = row_group_index + 1


    save_checkpoint(
        checkpoint
    )


    print("\nROW GROUP COMPLETE")

    print(
        "Documents:",
        row_group_documents
    )

    print(
        "Empty documents:",
        row_group_empty
    )

    print(
        "Valid sentences:",
        row_group_sentences
    )

    print(
        "Points inserted:",
        row_group_inserted
    )

    print(
        "Checkpoint saved."
    )

    print(
        "Next row group:",
        checkpoint[
            "next_row_group"
        ]
    )


    row_groups_processed_this_run += 1


    # =====================================================
    # SAFETY STOP FOR TEST
    # =====================================================

    if (
        row_groups_processed_this_run
        >= MAX_ROW_GROUPS_THIS_RUN
    ):

        print("\n")
        print("=" * 80)

        print(
            "CHECKPOINT TEST STOPPED SAFELY"
        )

        print(
            "Run the script again to continue "
            "from the next row group."
        )

        print("=" * 80)

        break