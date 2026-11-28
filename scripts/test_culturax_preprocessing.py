import duckdb

from src.text_preprocessor import process_document


file_path = (
    r"D:\Asloob\data\raw\CulturaX_Urdu\ur"
    r"\ur_part_00000.parquet"
)


query = f"""
SELECT
    text,
    url,
    source,
    timestamp
FROM read_parquet('{file_path}')
LIMIT 10
"""


documents = duckdb.sql(query).df()


print("Documents loaded:", len(documents))


for doc_index, row in documents.iterrows():

    print("\n")
    print("=" * 100)
    print(f"DOCUMENT {doc_index + 1}")
    print("=" * 100)

    print("\nSOURCE URL:")
    print(row["url"])

    print("\nRAW TEXT SAMPLE:")
    print(str(row["text"])[:500])

    sentences = process_document(
    text=row["text"],
    url=row["url"],
    source=row["source"],
    timestamp=row["timestamp"],
    document_id=f"cx_{doc_index}"
)

    print(
        "\nVALID SENTENCES FOUND:",
        len(sentences)
    )

    for sentence_index, item in enumerate(
        sentences[:5],
        start=1
    ):

        print(f"\nSentence {sentence_index}")

        print("Original:")
        print(item["original_text"])

        print("Normalized:")
        print(item["normalized_text"])

        print("Hash:")
        print(item["sentence_hash"])