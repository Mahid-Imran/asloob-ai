import json

from pathlib import Path

from src.semantic_search import (
    search_semantic
)


# =========================================================
# PATH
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
    / "semantic_search_test_results.json"
)


# =========================================================
# TEST QUERIES
# =========================================================

TEST_QUERIES = [

    # ---------------------------------------------
    # Query 1
    # ---------------------------------------------

    (
        "پاکستان میں بڑھتی ہوئی مہنگائی "
        "سے عام لوگوں کی قوت خرید کم ہو رہی ہے۔"
    ),


    # ---------------------------------------------
    # Query 2
    # ---------------------------------------------

    (
        "انٹرنیٹ کے ذریعے تعلیم حاصل کرنے "
        "سے طلبہ کے لیے نئے مواقع پیدا ہوئے ہیں۔"
    ),


    # ---------------------------------------------
    # Query 3
    # ---------------------------------------------

    (
        "گرمی کی شدت میں اضافے کے باعث "
        "لوگوں کو مشکلات کا سامنا ہے۔"
    )
]


# =========================================================
# PRINT RESULT
# =========================================================

def print_search_result(
    report
):

    print()
    print("=" * 80)

    print(
        "QUERY:"
    )

    print(
        report["query"]
    )

    print()

    print(
        "Vectors searched:",
        f"{report['searched_vectors']:,}"
    )

    print(
        "Search time:",
        report[
            "search_time_seconds"
        ],
        "seconds"
    )

    print("=" * 80)


    for result in report[
        "results"
    ]:

        print()

        print(
            f"MATCH "
            f"{result['rank']}"
        )

        print("-" * 80)


        print(
            "Similarity:"
        )

        print(
            f"{result['similarity_percentage']:.2f}%"
        )


        print()

        print(
            "Matched CulturaX text:"
        )

        print(
            result["text"]
        )


        print()

        print(
            "Source URL:"
        )

        print(
            result["source_url"]
        )


        print()

        print(
            "Dataset:"
        )

        print(
            result[
                "source_dataset"
            ]
        )


        print("-" * 80)


# =========================================================
# MAIN
# =========================================================

def main():

    print()
    print("=" * 80)

    print(
        "ASLOOB - MODULE 2"
    )

    print(
        "PHASE 5: SEMANTIC SEARCH TEST"
    )

    print("=" * 80)


    all_reports = []


    for query in TEST_QUERIES:


        report = search_semantic(

            query_text=query,

            top_k=5
        )


        all_reports.append(
            report
        )


        print_search_result(
            report
        )


    # =====================================================
    # SAVE RESULTS
    # =====================================================

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(

            all_reports,

            file,

            ensure_ascii=False,

            indent=2
        )


    print()
    print("=" * 80)

    print(
        "SEMANTIC SEARCH TEST COMPLETE"
    )

    print("=" * 80)

    print()

    print(
        "Results also saved to:"
    )

    print(
        OUTPUT_FILE
    )


if __name__ == "__main__":

    main()