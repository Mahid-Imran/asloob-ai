import os
import gc
import time
import uuid

from pathlib import Path

from dotenv import load_dotenv

from qdrant_client import (
    QdrantClient,
    models
)

from src.culturax_reader import (
    get_parquet_info,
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
# LOAD ENVIRONMENT
# =========================================================

load_dotenv()


# =========================================================
# CONFIGURATION
# =========================================================

QDRANT_URL = os.getenv(
    "QDRANT_URL",
    "http://localhost:6333"
)


COLLECTION_NAME = os.getenv(
    "QDRANT_FULL_COLLECTION",
    "asloob_exact_full"
)


CULTURAX_PATH = Path(
    os.getenv(
        "CULTURAX_PATH",
        r"D:\Asloob\data\raw\CulturaX_Urdu\ur"
    )
)


QDRANT_BATCH_SIZE = 500


# =========================================================
# CULTURAX FILES
# =========================================================

PARQUET_FILES = [

    CULTURAX_PATH / "ur_part_00000.parquet",

    CULTURAX_PATH / "ur_part_00001.parquet",

    CULTURAX_PATH / "ur_part_00002.parquet",

    CULTURAX_PATH / "ur_part_00003.parquet"
]


# =========================================================
# CHECK FILES
# =========================================================

for parquet_file in PARQUET_FILES:

    if not parquet_file.exists():

        raise FileNotFoundError(
            f"Missing CulturaX file: {parquet_file}"
        )


print("\n" + "=" * 80)
print("CULTURAX FILES FOUND")
print("=" * 80)


for file_number, parquet_file in enumerate(
    PARQUET_FILES
):

    print(
        file_number,
        "->",
        parquet_file.name
    )


# =========================================================
# CONNECT TO QDRANT
# =========================================================

client = QdrantClient(
    url=QDRANT_URL,
    timeout=120
)


if not client.collection_exists(
    COLLECTION_NAME
):

    raise RuntimeError(
        f"Qdrant collection does not exist: "
        f"{COLLECTION_NAME}"
    )


print("\nQdrant connected.")

print(
    "Collection:",
    COLLECTION_NAME
)


# =========================================================
# CLEAN METADATA
# =========================================================

def safe_string(value):

    if value is None:
        return None


    try:

        # Detect NaN values
        if value != value:
            return None

    except Exception:

        pass


    return str(value)


# =========================================================
# CREATE DETERMINISTIC POINT ID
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
# QDRANT UPLOAD WITH RETRY
# =========================================================

def upload_points(
    points,
    max_retries=5
):

    if not points:
        return


    for attempt in range(
        1,
        max_retries + 1
    ):

        try:

            client.upsert(

                collection_name=
                    COLLECTION_NAME,

                points=points,

                wait=True
            )


            return


        except Exception as error:

            print(
                f"\nQdrant upload error "
                f"(attempt {attempt}/{max_retries})"
            )

            print(
                error
            )


            if attempt == max_retries:

                raise


            wait_seconds = (
                attempt * 5
            )


            print(
                f"Retrying in "
                f"{wait_seconds} seconds..."
            )


            time.sleep(
                wait_seconds
            )


# =========================================================
# LOAD CHECKPOINT
# =========================================================

checkpoint = load_checkpoint()


# Make sure old checkpoint also has these fields

checkpoint.setdefault(
    "file_index",
    0
)

checkpoint.setdefault(
    "next_row_group",
    0
)

checkpoint.setdefault(
    "documents_processed",
    0
)

checkpoint.setdefault(
    "empty_documents",
    0
)

checkpoint.setdefault(
    "valid_sentences",
    0
)

checkpoint.setdefault(
    "points_inserted",
    0
)

checkpoint.setdefault(
    "completed_files",
    []
)

checkpoint.setdefault(
    "import_complete",
    False
)


# =========================================================
# SHOW RESUME INFORMATION
# =========================================================

print("\n")
print("=" * 80)

print(
    "FULL CULTURAX IMPORT"
)

print("=" * 80)


print(
    "Starting file index:",
    checkpoint["file_index"]
)


print(
    "Starting row group:",
    checkpoint["next_row_group"]
)


print(
    "Previous documents processed:",
    checkpoint["documents_processed"]
)


print(
    "Previous valid sentences:",
    checkpoint["valid_sentences"]
)


print(
    "Previous Qdrant points:",
    checkpoint["points_inserted"]
)


print(
    "Completed files:",
    checkpoint["completed_files"]
)


# =========================================================
# CHECK IF ALREADY COMPLETE
# =========================================================

if checkpoint["file_index"] >= len(
    PARQUET_FILES
):

    print("\n")
    print("=" * 80)

    print(
        "FULL IMPORT IS ALREADY COMPLETE."
    )

    print("=" * 80)

    raise SystemExit


# =========================================================
# START TIMER
# =========================================================

program_start_time = time.time()


# =========================================================
# MAIN IMPORT
# =========================================================

try:

    while checkpoint[
        "file_index"
    ] < len(
        PARQUET_FILES
    ):


        # =================================================
        # CURRENT FILE
        # =================================================

        file_index = checkpoint[
            "file_index"
        ]


        parquet_file = PARQUET_FILES[
            file_index
        ]


        parquet_file_name = (
            parquet_file.name
        )


        # =============================================
        # GET FILE INFORMATION
        # =============================================

        file_info = get_parquet_info(
            parquet_file
        )


        total_row_groups = file_info[
            "num_row_groups"
        ]


        start_row_group = checkpoint[
            "next_row_group"
        ]


        print("\n")
        print("=" * 80)

        print(
            f"FILE {file_index + 1}"
            f"/{len(PARQUET_FILES)}"
        )

        print(
            "File:",
            parquet_file_name
        )

        print(
            "Total documents:",
            file_info["num_rows"]
        )

        print(
            "Total row groups:",
            total_row_groups
        )

        print(
            "Starting row group:",
            start_row_group
        )

        print("=" * 80)


        # =============================================
        # FILE ALREADY FINISHED BUT TRANSITION
        # CHECKPOINT WAS NOT SAVED
        # =============================================

        if start_row_group >= total_row_groups:

            print(
                "All row groups in this file "
                "are already processed."
            )


            if (
                parquet_file_name
                not in checkpoint[
                    "completed_files"
                ]
            ):

                checkpoint[
                    "completed_files"
                ].append(
                    parquet_file_name
                )


            checkpoint[
                "file_index"
            ] = file_index + 1


            checkpoint[
                "next_row_group"
            ] = 0


            save_checkpoint(
                checkpoint
            )


            continue


        # =================================================
        # READ ROW GROUPS
        # =================================================

        for (
            row_group_index,
            total_groups,
            df
        ) in read_parquet_row_groups(

            parquet_file,

            start_row_group=
                start_row_group
        ):


            row_group_start_time = (
                time.time()
            )


            print("\n")
            print("-" * 80)

            print(
                f"FILE "
                f"{file_index + 1}"
                f"/{len(PARQUET_FILES)}"
            )

            print(
                f"ROW GROUP "
                f"{row_group_index + 1}"
                f"/{total_groups}"
            )

            print(
                "Documents in row group:",
                len(df)
            )

            print("-" * 80)


            # =============================================
            # ROW GROUP COUNTERS
            # =============================================

            row_group_documents = 0

            row_group_empty = 0

            row_group_sentences = 0

            row_group_inserted = 0


            qdrant_batch = []


            # =============================================
            # RESET DATAFRAME INDEX
            # =============================================

            df = df.reset_index(
                drop=True
            )


            # =============================================
            # PROCESS DOCUMENTS
            # =============================================

            for (
                document_position,
                row
            ) in df.iterrows():


                text = row["text"]


                # -----------------------------------------
                # SKIP EMPTY DOCUMENT
                # -----------------------------------------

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


                # -----------------------------------------
                # CLEAN METADATA
                # -----------------------------------------

                source_url = safe_string(
                    row["url"]
                )


                source_dataset = safe_string(
                    row["source"]
                )


                timestamp = safe_string(
                    row["timestamp"]
                )


                # -----------------------------------------
                # STABLE DOCUMENT ID
                # -----------------------------------------

                document_id = (

                    f"{parquet_file.stem}_"

                    f"rg"
                    f"{row_group_index:05d}_"

                    f"doc"
                    f"{document_position:05d}"
                )


                # -----------------------------------------
                # PREPROCESS DOCUMENT
                # -----------------------------------------

                sentences = process_document(

                    text=text,

                    url=source_url,

                    source=source_dataset,

                    timestamp=timestamp,

                    document_id=document_id
                )


                row_group_sentences += len(
                    sentences
                )


                # =========================================
                # CREATE QDRANT POINTS
                # =========================================

                for sentence in sentences:


                    point_id = create_point_id(

                        parquet_file=
                            parquet_file_name,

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
                            source_url,

                        "source_dataset":
                            source_dataset,

                        "timestamp":
                            timestamp,

                        "document_id":
                            document_id,

                        "sentence_number":
                            sentence[
                                "sentence_number"
                            ],

                        "parquet_file":
                            parquet_file_name,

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


                    # =====================================
                    # UPLOAD EVERY 500 POINTS
                    # =====================================

                    if len(
                        qdrant_batch
                    ) >= QDRANT_BATCH_SIZE:


                        upload_points(
                            qdrant_batch
                        )


                        row_group_inserted += len(
                            qdrant_batch
                        )


                        qdrant_batch = []


            # =============================================
            # UPLOAD REMAINING POINTS
            # =============================================

            if qdrant_batch:

                upload_points(
                    qdrant_batch
                )


                row_group_inserted += len(
                    qdrant_batch
                )


                qdrant_batch = []


            # =============================================
            # UPDATE CHECKPOINT
            #
            # ONLY AFTER COMPLETE ROW GROUP SUCCESS
            # =============================================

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


            checkpoint[
                "file_index"
            ] = file_index


            checkpoint[
                "next_row_group"
            ] = row_group_index + 1


            checkpoint[
                "current_file"
            ] = parquet_file_name


            checkpoint[
                "import_complete"
            ] = False


            save_checkpoint(
                checkpoint
            )


            # =============================================
            # TIME STATISTICS
            # =============================================

            row_group_elapsed = (

                time.time()
                -
                row_group_start_time
            )


            total_elapsed = (

                time.time()
                -
                program_start_time
            )


            # =============================================
            # DISPLAY STATUS
            # =============================================

            print("\nROW GROUP COMPLETE ✅")


            print(
                "Documents processed:",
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
                "Qdrant points:",
                row_group_inserted
            )


            print(
                "Row group time:",
                round(
                    row_group_elapsed,
                    2
                ),
                "seconds"
            )


            print("\nOVERALL PROGRESS")


            print(
                "Total documents processed:",
                checkpoint[
                    "documents_processed"
                ]
            )


            print(
                "Total valid sentences:",
                checkpoint[
                    "valid_sentences"
                ]
            )


            print(
                "Total points inserted:",
                checkpoint[
                    "points_inserted"
                ]
            )


            print(
                "Next row group:",
                checkpoint[
                    "next_row_group"
                ]
            )


            print(
                "Program running time:",
                round(
                    total_elapsed / 60,
                    2
                ),
                "minutes"
            )


            # =============================================
            # FREE MEMORY
            # =============================================

            del df

            gc.collect()


        # =================================================
        # CURRENT PARQUET FILE COMPLETE
        # =================================================

        print("\n")
        print("=" * 80)

        print(
            "PARQUET FILE COMPLETE ✅"
        )

        print(
            parquet_file_name
        )

        print("=" * 80)


        if (
            parquet_file_name
            not in checkpoint[
                "completed_files"
            ]
        ):

            checkpoint[
                "completed_files"
            ].append(
                parquet_file_name
            )


        # Move to next file

        checkpoint[
            "file_index"
        ] = file_index + 1


        checkpoint[
            "next_row_group"
        ] = 0


        save_checkpoint(
            checkpoint
        )


    # =====================================================
    # ALL FOUR FILES FINISHED
    # =====================================================

    checkpoint[
        "import_complete"
    ] = True


    checkpoint[
        "current_file"
    ] = None


    save_checkpoint(
        checkpoint
    )


    total_elapsed = (

        time.time()
        -
        program_start_time
    )


    print("\n")
    print("=" * 80)

    print(
        "FULL CULTURAX IMPORT COMPLETE ✅"
    )

    print("=" * 80)


    print(
        "Completed files:",
        checkpoint[
            "completed_files"
        ]
    )


    print(
        "Documents processed:",
        checkpoint[
            "documents_processed"
        ]
    )


    print(
        "Empty documents:",
        checkpoint[
            "empty_documents"
        ]
    )


    print(
        "Valid sentences:",
        checkpoint[
            "valid_sentences"
        ]
    )


    print(
        "Qdrant points:",
        checkpoint[
            "points_inserted"
        ]
    )


    print(
        "Total runtime:",
        round(
            total_elapsed / 3600,
            2
        ),
        "hours"
    )


    print("=" * 80)


# =========================================================
# SAFE MANUAL STOP
# =========================================================

except KeyboardInterrupt:

    print("\n")
    print("=" * 80)

    print(
        "IMPORT STOPPED BY USER"
    )

    print("=" * 80)


    print(
        "Your completed row groups "
        "are already saved."
    )


    print(
        "Last saved file index:",
        checkpoint[
            "file_index"
        ]
    )


    print(
        "Next row group:",
        checkpoint[
            "next_row_group"
        ]
    )


    print(
        "\nRun the same command again "
        "to continue."
    )


# =========================================================
# OTHER ERROR
# =========================================================

except Exception as error:

    print("\n")
    print("=" * 80)

    print(
        "IMPORT STOPPED DUE TO ERROR"
    )

    print("=" * 80)


    print(
        error
    )


    print(
        "\nCompleted row groups are safe."
    )


    print(
        "Last checkpoint:"
    )


    print(
        "File index:",
        checkpoint[
            "file_index"
        ]
    )


    print(
        "Next row group:",
        checkpoint[
            "next_row_group"
        ]
    )


    raise