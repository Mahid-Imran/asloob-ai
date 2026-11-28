import json
from pathlib import Path

from src.semantic_search import search_semantic


# =========================================================
# PATHS
# =========================================================

PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)


METADATA_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_sample_100k.jsonl"
)


OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_index_validation.json"
)


# =========================================================
# TEST INDICES
# =========================================================

TEST_INDICES = [
    0,
    100,
    1000,
    10000,
    50000,
    99999
]


# =========================================================
# LOAD SELECTED RECORDS
# =========================================================

def load_selected_records(indices):

    wanted = set(indices)

    records = {}


    with open(
        METADATA_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        for index, line in enumerate(file):

            if index not in wanted:
                continue

            if not line.strip():
                continue


            records[index] = json.loads(
                line
            )


            if len(records) == len(wanted):
                break


    return records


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
        "PHASE 6: SEMANTIC INDEX VALIDATION"
    )

    print("=" * 80)
    print()


    # -----------------------------------------------------
    # CHECK FILE
    # -----------------------------------------------------

    if not METADATA_FILE.exists():

        print(
            "ERROR: Metadata file not found."
        )

        print(
            METADATA_FILE
        )

        return


    # -----------------------------------------------------
    # LOAD TEST RECORDS
    # -----------------------------------------------------

    records = load_selected_records(
        TEST_INDICES
    )


    validation_results = []

    top1_passes = 0
    top5_passes = 0


    # =====================================================
    # TEST EACH SENTENCE
    # =====================================================

    for expected_index in TEST_INDICES:

        record = records.get(
            expected_index
        )


        if record is None:

            print(
                f"Record {expected_index} "
                f"could not be loaded."
            )

            continue


        query_text = record[
            "text"
        ]


        print()
        print("=" * 80)

        print(
            "Testing semantic index:",
            expected_index
        )

        print("-" * 80)


        # -------------------------------------------------
        # Search same sentence
        # -------------------------------------------------

        report = search_semantic(

            query_text=query_text,

            top_k=5
        )


        results = report[
            "results"
        ]


        # -------------------------------------------------
        # Find expected record rank
        # -------------------------------------------------

        expected_rank = None

        expected_score = None


        for result in results:

            if (
                result[
                    "semantic_index"
                ]
                ==
                expected_index
            ):

                expected_rank = result[
                    "rank"
                ]

                expected_score = result[
                    "similarity_percentage"
                ]

                break


        top_result = results[0]


        # -------------------------------------------------
        # PASS / FAIL
        # -------------------------------------------------

        top1_pass = (
            expected_rank == 1
        )


        top5_pass = (
            expected_rank is not None
        )


        if top1_pass:

            top1_passes += 1


        if top5_pass:

            top5_passes += 1


        print(
            "Expected index:",
            expected_index
        )


        print(
            "Returned Top-1 index:",
            top_result[
                "semantic_index"
            ]
        )


        print(
            "Top-1 similarity:",
            f"{top_result['similarity_percentage']:.2f}%"
        )


        print(
            "Expected record rank:",
            expected_rank
        )


        if expected_score is not None:

            print(
                "Expected record similarity:",
                f"{expected_score:.2f}%"
            )


        print()


        if top1_pass:

            print(
                "RESULT: PASS - "
                "correct record is Top 1"
            )

        elif top5_pass:

            print(
                "RESULT: PARTIAL PASS - "
                "correct record is inside Top 5"
            )

        else:

            print(
                "RESULT: FAIL - "
                "correct record not found in Top 5"
            )


        validation_results.append(
            {
                "expected_index":
                    expected_index,

                "query_text":
                    query_text,

                "expected_rank":
                    expected_rank,

                "expected_similarity":
                    expected_score,

                "top_result_index":
                    top_result[
                        "semantic_index"
                    ],

                "top_result_similarity":
                    top_result[
                        "similarity_percentage"
                    ],

                "top1_pass":
                    top1_pass,

                "top5_pass":
                    top5_pass,

                "search_time_seconds":
                    report[
                        "search_time_seconds"
                    ]
            }
        )


    # =====================================================
    # SUMMARY
    # =====================================================

    total_tests = len(
        validation_results
    )


    print()
    print("=" * 80)

    print(
        "VALIDATION SUMMARY"
    )

    print("=" * 80)


    print(
        "Tests:",
        total_tests
    )


    print(
        "Top-1 correct:",
        f"{top1_passes}/{total_tests}"
    )


    print(
        "Top-5 correct:",
        f"{top5_passes}/{total_tests}"
    )


    if total_tests > 0:

        top1_accuracy = (

            top1_passes
            /
            total_tests
            *
            100
        )


        top5_accuracy = (

            top5_passes
            /
            total_tests
            *
            100
        )


    else:

        top1_accuracy = 0

        top5_accuracy = 0


    print(
        "Top-1 accuracy:",
        f"{top1_accuracy:.2f}%"
    )


    print(
        "Top-5 accuracy:",
        f"{top5_accuracy:.2f}%"
    )


    # =====================================================
    # SAVE
    # =====================================================

    output = {

        "total_tests":
            total_tests,

        "top1_correct":
            top1_passes,

        "top5_correct":
            top5_passes,

        "top1_accuracy":
            round(
                top1_accuracy,
                2
            ),

        "top5_accuracy":
            round(
                top5_accuracy,
                2
            ),

        "tests":
            validation_results
    }


    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(

            output,

            file,

            ensure_ascii=False,

            indent=2
        )


    print()

    print(
        "Results saved to:"
    )

    print(
        OUTPUT_FILE
    )


    print()

    print("=" * 80)

    print(
        "PHASE 6 VALIDATION COMPLETE"
    )

    print("=" * 80)


if __name__ == "__main__":

    main()