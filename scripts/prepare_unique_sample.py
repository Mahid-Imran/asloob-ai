import json
from collections import OrderedDict


INPUT_FILE = (
    r"D:\Asloob\data\processed"
    r"\culturax_exact_sample.jsonl"
)

OUTPUT_FILE = (
    r"D:\Asloob\data\processed"
    r"\culturax_exact_unique.jsonl"
)


records = OrderedDict()


with open(
    INPUT_FILE,
    "r",
    encoding="utf-8"
) as file:

    for line in file:

        item = json.loads(line)

        sentence_hash = item[
            "sentence_hash"
        ]

        source_info = {
            "url": item.get("source_url"),
            "source": item.get(
                "source_dataset"
            ),
            "timestamp": item.get(
                "timestamp"
            ),
            "document_id": item.get(
                "document_id"
            )
        }

        # First time this sentence appears
        if sentence_hash not in records:

            records[sentence_hash] = {
                "original_text":
                    item["original_text"],

                "normalized_text":
                    item["normalized_text"],

                "sentence_hash":
                    sentence_hash,

                "sources": []
            }

        # Avoid duplicate URLs
        existing_urls = {
            source.get("url")
            for source
            in records[sentence_hash]["sources"]
        }

        if (
            source_info["url"]
            not in existing_urls
        ):
            records[
                sentence_hash
            ]["sources"].append(
                source_info
            )


with open(
    OUTPUT_FILE,
    "w",
    encoding="utf-8"
) as output:

    for record in records.values():

        record["source_count"] = len(
            record["sources"]
        )

        output.write(
            json.dumps(
                record,
                ensure_ascii=False
            )
            + "\n"
        )


print(
    "Original sentence records:",
    sum(
        1
        for _ in open(
            INPUT_FILE,
            encoding="utf-8"
        )
    )
)

print(
    "Unique sentences:",
    len(records)
)

print(
    "Saved:",
    OUTPUT_FILE
)