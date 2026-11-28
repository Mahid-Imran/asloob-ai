import json
from collections import Counter


FILE_PATH = (
    r"D:\Asloob\data\processed"
    r"\culturax_exact_sample.jsonl"
)


hashes = []


with open(
    FILE_PATH,
    "r",
    encoding="utf-8"
) as file:

    for line in file:

        item = json.loads(line)

        hashes.append(
            item["sentence_hash"]
        )


counter = Counter(hashes)


duplicate_hashes = {
    sentence_hash: count
    for sentence_hash, count in counter.items()
    if count > 1
}


print("Total sentences:", len(hashes))

print(
    "Unique sentences:",
    len(set(hashes))
)

print(
    "Duplicate sentence hashes:",
    len(duplicate_hashes)
)


print("\nTop duplicates:")

for sentence_hash, count in sorted(
    duplicate_hashes.items(),
    key=lambda x: x[1],
    reverse=True
)[:10]:

    print(count, sentence_hash)