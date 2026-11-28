import argparse
import json

from pathlib import Path

from src.combined_checker import (
    check_pdf_combined_plagiarism
)


PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)


OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "combined_plagiarism_report.json"
)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "pdf_path"
    )

    args = parser.parse_args()


    pdf_path = Path(
        args.pdf_path
    )


    if not pdf_path.exists():

        print(
            "ERROR: PDF does not exist."
        )

        print(
            pdf_path
        )

        return


    print()
    print("=" * 80)

    print(
        "ASLOOB COMBINED PLAGIARISM TEST"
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
        check_pdf_combined_plagiarism(

            str(
                pdf_path
            )
        )
    )


    summary = report[
        "summary"
    ]


    print()
    print("=" * 80)

    print(
        "FINAL ASLOOB PLAGIARISM REPORT"
    )

    print("=" * 80)


    print(
        "Pages:",
        summary[
            "total_pages"
        ]
    )


    print(
        "Sentences:",
        summary[
            "total_sentences"
        ]
    )


    print(
        "Words:",
        summary[
            "total_words"
        ]
    )


    print()


    print(
        "Exact sentences:",
        summary[
            "exact_sentences"
        ]
    )


    print(
        "Semantic sentences:",
        summary[
            "semantic_sentences"
        ]
    )


    print(
        "Original sentences:",
        summary[
            "original_sentences"
        ]
    )


    print()

    print(
        "EXACT PLAGIARISM:",
        f"{summary['exact_plagiarism_percentage']:.2f}%"
    )


    print(
        "SEMANTIC PLAGIARISM:",
        f"{summary['semantic_plagiarism_percentage']:.2f}%"
    )


    print(
        "OVERALL PLAGIARISM:",
        f"{summary['overall_plagiarism_percentage']:.2f}%"
    )


    print(
        "ORIGINAL:",
        f"{summary['original_percentage']:.2f}%"
    )


    print()

    print(
        "Semantic threshold:",
        f"{summary['semantic_threshold_percentage']:.2f}%"
    )


    # =====================================================
    # SAVE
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
    print(
        "Report saved to:"
    )

    print(
        OUTPUT_FILE
    )


    print()
    print("=" * 80)

    print(
        "COMBINED TEST COMPLETE"
    )

    print("=" * 80)


if __name__ == "__main__":

    main()