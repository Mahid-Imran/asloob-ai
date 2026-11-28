import json
from pathlib import Path

import pyarrow.parquet as pq

from src.text_preprocessor import process_document


# =========================================================
# PROJECT PATHS
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

CULTURAX_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "CulturaX_Urdu"
    / "ur"
    / "ur_part_00000.parquet"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "semantic"
)

OUTPUT_FILE = (
    OUTPUT_DIR
    / "semantic_sample_100k.jsonl"
)


# =========================================================
# SETTINGS
# =========================================================

TARGET_UNIQUE_SENTENCES = 100_000


# =========================================================
# MAIN
# =========================================================

def main():

    print()
    print("=" * 70)
    print("ASLOOB - MODULE 2")
    print("PHASE 3: PREPARE SEMANTIC SAMPLE")
    print("=" * 70)
    print()

    # -----------------------------------------------------
    # Check input file
    # -----------------------------------------------------

    if not CULTURAX_FILE.exists():

        print("ERROR:")
        print("CulturaX file not found:")
        print(CULTURAX_FILE)

        return


    # -----------------------------------------------------
    # Create output directory
    # -----------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )


    print("Input file:")
    print(CULTURAX_FILE)
    print()

    print("Output file:")
    print(OUTPUT_FILE)
    print()

    print(
        "Target unique sentences:",
        f"{TARGET_UNIQUE_SENTENCES:,}"
    )
    print()


    # -----------------------------------------------------
    # Open parquet file
    # -----------------------------------------------------

    parquet_file = pq.ParquetFile(
        CULTURAX_FILE
    )

    total_row_groups = (
        parquet_file.num_row_groups
    )


    print(
        "Total row groups:",
        total_row_groups
    )

    print()


    # -----------------------------------------------------
    # Statistics
    # -----------------------------------------------------

    seen_hashes = set()

    unique_sentences = 0
    documents_processed = 0
    duplicate_sentences = 0
    empty_documents = 0


    # -----------------------------------------------------
    # Write JSONL
    # -----------------------------------------------------

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as output_file:


        # =================================================
        # Process row groups
        # =================================================

        for row_group_index in range(
            total_row_groups
        ):

            table = parquet_file.read_row_group(

                row_group_index,

                columns=[
                    "text",
                    "timestamp",
                    "url",
                    "source"
                ]
            )


            dataframe = table.to_pandas()


            # =============================================
            # Process each document
            # =============================================

            for document_position, row in (
                dataframe.iterrows()
            ):

                text = row.get("text")

                documents_processed += 1


                # -----------------------------------------
                # Skip empty document
                # -----------------------------------------

                if (
                    text is None
                    or
                    not str(text).strip()
                ):

                    empty_documents += 1
                    continue


                url = row.get("url")
                source = row.get("source")
                timestamp = row.get("timestamp")


                document_id = (

                    f"semantic_"
                    f"file0_"
                    f"rg{row_group_index}_"
                    f"doc{document_position}"
                )


                # -----------------------------------------
                # Use existing Module 1 preprocessing
                # -----------------------------------------

                sentence_records = (
                    process_document(

                        text=str(text),

                        url=(
                            None
                            if url is None
                            else str(url)
                        ),

                        source=(
                            None
                            if source is None
                            else str(source)
                        ),

                        timestamp=(
                            None
                            if timestamp is None
                            else str(timestamp)
                        ),

                        document_id=document_id
                    )
                )


                # =========================================
                # Deduplicate
                # =========================================

                for record in sentence_records:

                    sentence_hash = record[
                        "sentence_hash"
                    ]


                    if sentence_hash in seen_hashes:

                        duplicate_sentences += 1
                        continue


                    seen_hashes.add(
                        sentence_hash
                    )


                    # =====================================
                    # Save semantic record
                    # =====================================

                    semantic_record = {

                        "semantic_id":
                            unique_sentences,

                        "text":
                            record[
                                "original_text"
                            ],

                        "normalized_text":
                            record[
                                "normalized_text"
                            ],

                        "sentence_hash":
                            sentence_hash,

                        "source_url":
                            record.get(
                                "source_url"
                            ),

                        "source_dataset":
                            record.get(
                                "source_dataset"
                            ),

                        "timestamp":
                            record.get(
                                "timestamp"
                            ),

                        "document_id":
                            record.get(
                                "document_id"
                            ),

                        "sentence_number":
                            record.get(
                                "sentence_number"
                            ),

                        "parquet_file":
                            CULTURAX_FILE.name,

                        "row_group":
                            row_group_index
                    }


                    output_file.write(

                        json.dumps(
                            semantic_record,
                            ensure_ascii=False
                        )

                        + "\n"
                    )


                    unique_sentences += 1


                    # -------------------------------------
                    # Progress
                    # -------------------------------------

                    if (
                        unique_sentences
                        % 5000
                        == 0
                    ):

                        print(

                            "Unique sentences: "
                            f"{unique_sentences:,}"
                            " / "
                            f"{TARGET_UNIQUE_SENTENCES:,}"
                        )


                    # -------------------------------------
                    # Target completed
                    # -------------------------------------

                    if (
                        unique_sentences
                        >=
                        TARGET_UNIQUE_SENTENCES
                    ):

                        break


                if (
                    unique_sentences
                    >=
                    TARGET_UNIQUE_SENTENCES
                ):

                    break


            print(

                f"Row group "
                f"{row_group_index + 1}"
                f"/{total_row_groups}"

                f" | Documents: "
                f"{documents_processed:,}"

                f" | Unique: "
                f"{unique_sentences:,}"
            )


            if (
                unique_sentences
                >=
                TARGET_UNIQUE_SENTENCES
            ):

                break


    # =====================================================
    # FINISHED
    # =====================================================

    print()
    print("=" * 70)
    print("SEMANTIC SAMPLE CREATED")
    print("=" * 70)

    print()

    print(
        "Documents processed:",
        f"{documents_processed:,}"
    )

    print(
        "Unique sentences:",
        f"{unique_sentences:,}"
    )

    print(
        "Duplicates skipped:",
        f"{duplicate_sentences:,}"
    )

    print(
        "Empty documents:",
        f"{empty_documents:,}"
    )

    print()

    print("Saved to:")
    print(OUTPUT_FILE)

    print()

    print(
        "PHASE 3 PREPARATION COMPLETE"
    )


if __name__ == "__main__":

    main()