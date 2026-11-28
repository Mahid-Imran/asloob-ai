import json

from src.text_preprocessor import (
    normalize_for_exact,
    create_sentence_hash
)

from src.database import find_by_hash


# ---------------------------------------------------------
# STEP 1: Get one real sentence from our processed dataset
# ---------------------------------------------------------

FILE_PATH = (
    r"D:\Asloob\data\processed"
    r"\culturax_exact_unique.jsonl"
)


with open(
    FILE_PATH,
    "r",
    encoding="utf-8"
) as file:

    first_line = file.readline()

    record = json.loads(first_line)


sentence = record["original_text"]


# ---------------------------------------------------------
# STEP 2: Show the sentence we are testing
# ---------------------------------------------------------

print("\nTEST SENTENCE:")
print(sentence)


# ---------------------------------------------------------
# STEP 3: Normalize it
# ---------------------------------------------------------

normalized = normalize_for_exact(
    sentence
)

print("\nNORMALIZED SENTENCE:")
print(normalized)


# ---------------------------------------------------------
# STEP 4: Create its exact hash
# ---------------------------------------------------------

sentence_hash = create_sentence_hash(
    normalized
)

print("\nHASH:")
print(sentence_hash)


# ---------------------------------------------------------
# STEP 5: Search Qdrant using that hash
# ---------------------------------------------------------

matches = find_by_hash(
    sentence_hash
)


# ---------------------------------------------------------
# STEP 6: Show result
# ---------------------------------------------------------

print("\nMATCHES FOUND:")
print(len(matches))


if len(matches) == 0:

    print("\n❌ No exact match found.")

else:

    print("\n✅ EXACT PLAGIARISM MATCH FOUND")

    for match in matches:

        payload = match.payload

        print("\n" + "=" * 100)

        print("MATCHED DATABASE SENTENCE:")
        print(
            payload.get("original_text")
        )

        print("\nNORMALIZED DATABASE SENTENCE:")
        print(
            payload.get("normalized_text")
        )

        print("\nSOURCE COUNT:")
        print(
            payload.get("source_count")
        )

        print("\nREFERENCES:")

        sources = payload.get(
            "sources",
            []
        )

        for i, source in enumerate(
            sources,
            start=1
        ):

            print(
                f"\nSource {i}:"
            )

            print(
                "URL:",
                source.get("url")
            )

            print(
                "Dataset:",
                source.get("source")
            )

            print(
                "Timestamp:",
                source.get("timestamp")
            )

            print(
                "Document ID:",
                source.get("document_id")
            )