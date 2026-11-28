import json
import duckdb

from src.text_preprocessor import process_document


INPUT_FILE = (
    r"D:\Asloob\data\raw\CulturaX_Urdu\ur"
    r"\ur_part_00000.parquet"
)

OUTPUT_FILE = (
    r"D:\Asloob\data\processed"
    r"\culturax_exact_sample.jsonl"
)


query = f"""
SELECT
    text,
    url,
    source,
    timestamp
FROM read_parquet('{INPUT_FILE}')
LIMIT 100
"""


documents = duckdb.sql(query).df()


total_sentences = 0


with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8"
) as output:

    for doc_index, row in documents.iterrows():

        document_id = f"cx_{doc_index:08d}"

        sentences = process_document(
            text=row["text"],
            url=row["url"],
            source=row["source"],
            timestamp=row["timestamp"],
            document_id=document_id
        )

        for sentence in sentences:

            output.write(
                json.dumps(
                    sentence,
                    ensure_ascii=False
                )
                + "\n"
            )

            total_sentences += 1


print("Documents processed:", len(documents))

print(
    "Valid sentences generated:",
    total_sentences
)

print(
    "Saved to:",
    OUTPUT_FILE
)