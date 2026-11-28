from src.culturax_reader import (
    get_parquet_info,
    read_parquet_batches
)

from src.text_preprocessor import (
    process_document
)


FILE_PATH = (
    r"D:\Asloob\data\raw"
    r"\CulturaX_Urdu\ur"
    r"\ur_part_00000.parquet"
)


# =========================================================
# 1. SHOW PARQUET FILE INFORMATION
# =========================================================

info = get_parquet_info(
    FILE_PATH
)


print("\n" + "=" * 80)
print("CULTURAX PARQUET INFORMATION")
print("=" * 80)

print(
    "File:",
    info["file_name"]
)

print(
    "Total rows:",
    info["num_rows"]
)

print(
    "Row groups:",
    info["num_row_groups"]
)

print(
    "Columns:",
    info["columns"]
)


# =========================================================
# 2. READ PARQUET FILE IN SMALL BATCHES
# =========================================================

BATCH_SIZE = 100


for batch_number, df in read_parquet_batches(
    FILE_PATH,
    batch_size=BATCH_SIZE
):

    print("\n")
    print("=" * 80)

    print(
        "BATCH:",
        batch_number
    )

    print(
        "Documents in batch:",
        len(df)
    )


    # =====================================================
    # 3. PROCESS ALL DOCUMENTS IN CURRENT BATCH
    # =====================================================

    valid_sentence_count = 0
    empty_documents = 0

    processed_documents = 0


    for doc_index, row in df.iterrows():

        text = row["text"]


        # -------------------------------------------------
        # Skip empty or invalid document text
        # -------------------------------------------------

        if not isinstance(text, str):

            empty_documents += 1

            continue


        if not text.strip():

            empty_documents += 1

            continue


        processed_documents += 1


        # -------------------------------------------------
        # Create temporary document ID
        # -------------------------------------------------

        document_id = (
            f"file0_"
            f"batch{batch_number}_"
            f"doc{doc_index}"
        )


        # -------------------------------------------------
        # Phase 2 preprocessing
        #
        # This performs:
        # - cleaning
        # - sentence splitting
        # - Urdu validation
        # - normalization
        # - SHA-256 hash generation
        # -------------------------------------------------

        sentences = process_document(
            text=text,

            url=row["url"],

            source=row["source"],

            timestamp=row["timestamp"],

            document_id=document_id
        )


        valid_sentence_count += len(
            sentences
        )


    # =====================================================
    # 4. SHOW BATCH STATISTICS
    # =====================================================

    print(
        "Processed documents:",
        processed_documents
    )

    print(
        "Empty/rejected documents:",
        empty_documents
    )

    print(
        "Valid Urdu sentences generated:",
        valid_sentence_count
    )


    # =====================================================
    # 5. SHOW ONLY FIRST 2 RAW DOCUMENTS
    # =====================================================

    print("\nSample raw documents:")


    for index, row in df.head(2).iterrows():

        print("\n" + "-" * 80)

        print("TEXT:")

        print(
            str(row["text"])[:500]
        )

        print(
            "\nURL:",
            row["url"]
        )

        print(
            "SOURCE:",
            row["source"]
        )

        print(
            "TIMESTAMP:",
            row["timestamp"]
        )


    # =====================================================
    # 6. STOP AFTER FIRST 2 BATCHES
    #
    # IMPORTANT:
    # We are still testing.
    #
    # 2 batches × 100 documents
    # = only 200 CulturaX documents
    # =====================================================

    if batch_number == 2:

        print("\n" + "=" * 80)

        print(
            "TEST COMPLETE."
        )

        print(
            "Only first 2 batches were processed."
        )

        print(
            "No data was inserted into Qdrant."
        )

        print("=" * 80)

        break