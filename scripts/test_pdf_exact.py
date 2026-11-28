from src.exact_checker import (
    check_pdf_exact_plagiarism
)


PDF_PATH = (
    r"D:\Asloob\test_pdfs\02_full_plagiarism.pdf"
)


report = check_pdf_exact_plagiarism(
    PDF_PATH
)


summary = report["summary"]


print("\n")
print("=" * 100)
print("ASLOOB EXACT PLAGIARISM REPORT")
print("=" * 100)


print(
    "\nTotal Pages:",
    summary["total_pages"]
)

print(
    "Sentences Checked:",
    summary["total_checked_sentences"]
)

print(
    "Matched Sentences:",
    summary["matched_sentences"]
)

print(
    "\nTotal Checked Words:",
    summary["total_words"]
)

print(
    "Matched Words:",
    summary["matched_words"]
)

print(
    "\nExact Plagiarism:",
    f'{summary["exact_plagiarism_percentage"]}%'
)

print(
    "Sentence Match Percentage:",
    f'{summary["sentence_match_percentage"]}%'
)


print("\n")
print("=" * 100)
print("MATCH DETAILS")
print("=" * 100)


for result in report["results"]:

    print("\n")
    print("-" * 100)

    print(
        "Page:",
        result["page_number"]
    )

    print(
        "\nUploaded Sentence:"
    )

    print(
        result["uploaded_sentence"]
    )

    print(
        "\nWords:",
        result["word_count"]
    )


    if result["is_exact_match"]:

        print(
            "\n✅ EXACT MATCH"
        )

        print(
            "\nMatched Database Text:"
        )

        print(
            result["matched_text"]
        )

        print(
            "\nReferences:"
        )


        for i, source in enumerate(
            result["sources"],
            start=1
        ):

            print(
                f"\nSource {i}"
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

    else:

        print(
            "\n❌ NO EXACT MATCH"
        )