import argparse
import json

from pathlib import Path

from src.semantic_checker import (
    check_pdf_semantic_plagiarism
)


# =========================================================
# OUTPUT
# =========================================================

PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)


OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_pdf_test_report.json"
)


# =========================================================
# MAIN
# =========================================================

def main():

    parser = argparse.ArgumentParser(

        description=(
            "Test Asloob semantic plagiarism "
            "detection on an Urdu PDF."
        )
    )


    parser.add_argument(

        "pdf_path",

        help=(
            "Full path to Urdu PDF"
        )
    )


    args = parser.parse_args()


    pdf_path = Path(
        args.pdf_path
    )


    if not pdf_path.exists():

        print(
            "ERROR: PDF not found:"
        )

        print(
            pdf_path
        )

        return


    print()
    print("=" * 80)

    print(
        "ASLOOB - MODULE 2"
    )

    print(
        "PHASE 8: PDF SEMANTIC PLAGIARISM TEST"
    )

    print("=" * 80)

    print()

    print(
        "PDF:"
    )

    print(
        pdf_path
    )

    print()


    report = (
        check_pdf_semantic_plagiarism(

            str(
                pdf_path
            )
        )
    )


    # =====================================================
    # SUMMARY
    # =====================================================

    summary = report[
        "summary"
    ]


    print()
    print("=" * 80)

    print(
        "SEMANTIC PLAGIARISM SUMMARY"
    )

    print("=" * 80)


    print(
        "Pages:",
        summary[
            "total_pages"
        ]
    )


    print(
        "Checked sentences:",
        summary[
            "total_checked_sentences"
        ]
    )


    print(
        "Semantic matches:",
        summary[
            "semantic_matched_sentences"
        ]
    )


    print(
        "Unmatched sentences:",
        summary[
            "unmatched_sentences"
        ]
    )


    print(
        "Checked words:",
        summary[
            "total_words"
        ]
    )


    print(
        "Semantic matched words:",
        summary[
            "semantic_matched_words"
        ]
    )


    print()

    print(
        "Semantic plagiarism:",
        f"{summary['semantic_plagiarism_percentage']:.2f}%"
    )


    print(
        "Sentence match percentage:",
        f"{summary['sentence_match_percentage']:.2f}%"
    )


    print()

    print(
        "Threshold:",
        f"{summary['semantic_threshold_percentage']:.2f}%"
    )


    print(
        "Semantic vectors searched:",
        f"{summary['semantic_database_vectors']:,}"
    )


    print(
        "Search time:",
        summary[
            "semantic_search_time_seconds"
        ],
        "seconds"
    )


    # =====================================================
    # PRINT FIRST 10 MATCHES
    # =====================================================

    print()
    print("=" * 80)

    print(
        "FIRST SEMANTIC MATCHES"
    )

    print("=" * 80)


    for index, match in enumerate(

        report[
            "matches"
        ][0:10],

        start=1
    ):


        print()

        print(
            f"MATCH {index}"
        )

        print("-" * 80)


        print(
            "Page:",
            match[
                "page_number"
            ]
        )


        print(
            "Similarity:",
            f"{match['similarity_percentage']:.2f}%"
        )


        print()

        print(
            "Uploaded:"
        )

        print(
            match[
                "uploaded_sentence"
            ]
        )


        print()

        print(
            "Matched CulturaX:"
        )

        print(
            match[
                "matched_text"
            ]
        )


        print()

        print(
            "Source:"
        )

        print(
            match[
                "source_url"
            ]
        )


    # =====================================================
    # SAVE JSON
    # =====================================================

    with open(

        OUTPUT_FILE,

        "w",

        encoding="utf-8"

    ) as file:


        json.dump(

            report,

            file,

            ensure_ascii=False,

            indent=2
        )


    print()
    print("=" * 80)

    print(
        "PHASE 8 PDF SEMANTIC TEST COMPLETE"
    )

    print("=" * 80)


    print()

    print(
        "Full JSON report:"
    )

    print(
        OUTPUT_FILE
    )


if __name__ == "__main__":

    main()