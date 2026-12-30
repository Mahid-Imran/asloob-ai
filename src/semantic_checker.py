import json
from src.semantic_verifier import candidate_limit, verify_search_report

from pathlib import Path

from src.pdf_extractor import (
    extract_pdf_pages
)

from src.text_preprocessor import (
    process_document,
    count_words
)

from src.semantic_batch_search import (
    search_semantic_batch
)


# =========================================================
# PATHS
# =========================================================

PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)


THRESHOLD_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_threshold.json"
)


DEFAULT_THRESHOLD = 0.83


# =========================================================
# LOAD THRESHOLD
# =========================================================

def load_semantic_threshold():

    if not THRESHOLD_FILE.exists():

        return DEFAULT_THRESHOLD


    try:

        with open(
            THRESHOLD_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(
                file
            )


        return float(

            data.get(

                "semantic_threshold",

                DEFAULT_THRESHOLD
            )
        )


    except Exception:

        return DEFAULT_THRESHOLD


# =========================================================
# SEMANTIC PDF CHECKER
# =========================================================

def check_pdf_semantic_plagiarism(
    pdf_path,
    threshold=None
):
    """
    Check semantic plagiarism in an Urdu PDF.

    IMPORTANT:
    This is Module 2 standalone testing.

    Module 9 will later combine exact + semantic
    so exact matches are not counted twice.
    """


    # -----------------------------------------------------
    # Threshold
    # -----------------------------------------------------

    if threshold is None:

        threshold = (
            load_semantic_threshold()
        )


    # -----------------------------------------------------
    # Extract PDF
    # -----------------------------------------------------

    pages = extract_pdf_pages(
        pdf_path
    )


    sentence_items = []


    # =====================================================
    # PREPROCESS PDF SENTENCES
    # =====================================================

    for page in pages:


        page_number = (
            page[
                "page_number"
            ]
        )


        text = (
            page[
                "text"
            ]
        )


        processed = process_document(

            text=text,

            document_id=(
                f"semantic_uploaded_page_"
                f"{page_number}"
            )
        )


        for sentence in processed:


            normalized_text = (
                sentence[
                    "normalized_text"
                ]
            )


            word_count = count_words(
                normalized_text
            )


            sentence_items.append(
                {

                    "page_number":
                        page_number,

                    "original_text":
                        sentence[
                            "original_text"
                        ],

                    "normalized_text":
                        normalized_text,

                    "sentence_hash":
                        sentence[
                            "sentence_hash"
                        ],

                    "word_count":
                        word_count
                }
            )


    # -----------------------------------------------------
    # No valid text
    # -----------------------------------------------------

    if not sentence_items:

        return {

            "success": True,

            "message":
                (
                    "No extractable valid Urdu "
                    "text was found in this PDF."
                ),

            "summary": {

                "total_pages":
                    len(pages),

                "total_checked_sentences":
                    0,

                "semantic_matched_sentences":
                    0,

                "unmatched_sentences":
                    0,

                "total_words":
                    0,

                "semantic_matched_words":
                    0,

                "semantic_plagiarism_percentage":
                    0.0,

                "sentence_match_percentage":
                    0.0,

                "semantic_threshold":
                    threshold,

                "semantic_threshold_percentage":
                    round(
                        threshold * 100,
                        2
                    )
            },

            "matches": [],

            "unmatched": [],

            "results": []
        }


    # =====================================================
    # BATCH SEARCH
    # =====================================================

    query_texts = [

        item[
            "original_text"
        ]

        for item in sentence_items
    ]


    search_report = search_semantic_batch(

        query_texts=
            query_texts,

        top_k=candidate_limit()
    )


    search_report = verify_search_report(search_report, query_texts, threshold)

    # =====================================================
    # CLASSIFY RESULTS
    # =====================================================

    results = []


    total_words = 0

    semantic_matched_words = 0

    semantic_matched_sentences = 0


    for sentence_item, query_report in zip(

        sentence_items,

        search_report[
            "reports"
        ]
    ):


        total_words += (
            sentence_item[
                "word_count"
            ]
        )


        best_match = None


        if query_report[
            "results"
        ]:

            best_match = (
                query_report[
                    "results"
                ][0]
            )


        if best_match is None:

            similarity = 0.0

        else:

            similarity = float(

                best_match[
                    "similarity_score"
                ]
            )


        is_semantic_match = (

            similarity
            >=
            threshold
        )


        if is_semantic_match:

            semantic_matched_sentences += 1

            semantic_matched_words += (

                sentence_item[
                    "word_count"
                ]
            )


        result = {

            "page_number":
                sentence_item[
                    "page_number"
                ],

            "uploaded_sentence":
                sentence_item[
                    "original_text"
                ],

            "normalized_sentence":
                sentence_item[
                    "normalized_text"
                ],

            "sentence_hash":
                sentence_item[
                    "sentence_hash"
                ],

            "word_count":
                sentence_item[
                    "word_count"
                ],

            "is_semantic_match":
                is_semantic_match,
            "semantic_review": query_report.get('verification_review'),
            "semantic_verification": best_match.get('verification') if best_match else None,

            "similarity_score":
                round(
                    similarity,
                    6
                ),

            "similarity_percentage":
                round(
                    similarity * 100,
                    2
                ),

            "matched_text":
                (
                    best_match.get(
                        "text"
                    )

                    if best_match
                    else None
                ),

            "source_url":
                (
                    best_match.get(
                        "source_url"
                    )

                    if best_match
                    else None
                ),

            "source_dataset":
                (
                    best_match.get(
                        "source_dataset"
                    )

                    if best_match
                    else None
                ),

            "timestamp":
                (
                    best_match.get(
                        "timestamp"
                    )

                    if best_match
                    else None
                ),

            "semantic_index":
                (
                    best_match.get(
                        "semantic_index"
                    )

                    if best_match
                    else None
                )
        }


        results.append(
            result
        )


    # =====================================================
    # PERCENTAGES
    # =====================================================

    total_sentences = len(
        sentence_items
    )


    if total_words > 0:

        semantic_percentage = (

            semantic_matched_words
            /
            total_words
            *
            100
        )

    else:

        semantic_percentage = 0.0


    if total_sentences > 0:

        sentence_percentage = (

            semantic_matched_sentences
            /
            total_sentences
            *
            100
        )

    else:

        sentence_percentage = 0.0


    matches = [

        result

        for result in results

        if result[
            "is_semantic_match"
        ]
    ]


    unmatched = [

        result

        for result in results

        if not result[
            "is_semantic_match"
        ]
    ]


    # =====================================================
    # FINAL REPORT
    # =====================================================

    return {

        "success": True,

        "message":
            (
                "Semantic plagiarism "
                "check completed."
            ),

        "summary": {

            "total_pages":
                len(pages),

            "total_checked_sentences":
                total_sentences,

            "semantic_matched_sentences":
                semantic_matched_sentences,

            "unmatched_sentences":
                (
                    total_sentences
                    -
                    semantic_matched_sentences
                ),

            "total_words":
                total_words,

            "semantic_matched_words":
                semantic_matched_words,

            "unmatched_words":
                (
                    total_words
                    -
                    semantic_matched_words
                ),

            "semantic_plagiarism_percentage":
                round(
                    semantic_percentage,
                    2
                ),

            "sentence_match_percentage":
                round(
                    sentence_percentage,
                    2
                ),

            "semantic_threshold":
                threshold,

            "semantic_threshold_percentage":
                round(
                    threshold * 100,
                    2
                ),

            "semantic_database_vectors":
                search_report[
                    "searched_vectors"
                ],

            "semantic_search_time_seconds":
                search_report[
                    "search_time_seconds"
                ]
        },

        "matches":
            matches,

        "unmatched":
            unmatched,

        "results":
            results
    }
