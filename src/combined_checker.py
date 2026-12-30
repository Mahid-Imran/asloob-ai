from src.pdf_extractor import (
    extract_pdf_pages
)

from src.text_preprocessor import (
    process_document,
    count_words
)

from src.database import (
    find_by_hash
)

from src.semantic_batch_search import (
    search_semantic_batch
)

from src.semantic_checker import (
    load_semantic_threshold
)
from src.semantic_verifier import candidate_limit, verify_search_report


# =========================================================
# NORMALIZE EXACT SOURCES
# =========================================================

def _build_sources(
    matches,
    max_sources=5
):

    sources = []

    seen = set()


    for point in matches:

        payload = (
            point.payload
            or {}
        )


        # =================================================
        # NEW FULL-DATABASE PAYLOAD FORMAT
        # =================================================

        source_url = payload.get(
            "source_url"
        )


        source_dataset = payload.get(
            "source_dataset"
        )


        timestamp = payload.get(
            "timestamp"
        )


        document_id = payload.get(
            "document_id"
        )


        parquet_file = payload.get(
            "parquet_file"
        )


        row_group = payload.get(
            "row_group"
        )


        if (
            source_url
            or
            source_dataset
            or
            document_id
        ):

            source = {

                "url":
                    source_url,

                "source":
                    source_dataset,

                "timestamp":
                    timestamp,

                "document_id":
                    document_id,

                "parquet_file":
                    parquet_file,

                "row_group":
                    row_group
            }


            key = (

                source.get("url"),

                source.get(
                    "document_id"
                ),

                source.get(
                    "parquet_file"
                ),

                source.get(
                    "row_group"
                )
            )


            if key not in seen:

                seen.add(
                    key
                )

                sources.append(
                    source
                )


        # =================================================
        # OLD SAMPLE COLLECTION PAYLOAD FORMAT
        # =================================================

        old_sources = payload.get(
            "sources",
            []
        )


        if isinstance(
            old_sources,
            list
        ):

            for old_source in old_sources:

                if not isinstance(
                    old_source,
                    dict
                ):

                    continue


                source = {

                    "url":
                        old_source.get(
                            "url"
                        ),

                    "source":
                        old_source.get(
                            "source"
                        ),

                    "timestamp":
                        old_source.get(
                            "timestamp"
                        ),

                    "document_id":
                        old_source.get(
                            "document_id"
                        ),

                    "parquet_file":
                        old_source.get(
                            "parquet_file"
                        ),

                    "row_group":
                        old_source.get(
                            "row_group"
                        )
                }


                key = (

                    source.get("url"),

                    source.get(
                        "document_id"
                    ),

                    source.get(
                        "parquet_file"
                    ),

                    source.get(
                        "row_group"
                    )
                )


                if key in seen:

                    continue


                seen.add(
                    key
                )


                sources.append(
                    source
                )


                if (
                    len(sources)
                    >=
                    max_sources
                ):

                    return sources


        if (
            len(sources)
            >=
            max_sources
        ):

            break


    return sources


# =========================================================
# COMBINED CHECKER
# =========================================================

def check_pdf_combined_plagiarism(
    pdf_path
):
    """
    Combined Asloob plagiarism checker.

    Order:

    1. Exact plagiarism
    2. Semantic plagiarism only for exact-unmatched
       sentences
    3. Original

    A sentence is never counted twice.
    """


    # =====================================================
    # THRESHOLD
    # =====================================================

    semantic_threshold = (
        load_semantic_threshold()
    )


    # =====================================================
    # PDF EXTRACTION
    # =====================================================

    pages = extract_pdf_pages(
        pdf_path
    )


    sentence_items = []


    global_index = 0


    # =====================================================
    # PREPROCESS PDF
    # =====================================================

    for page in pages:

        page_number = page[
            "page_number"
        ]


        processed_sentences = (
            process_document(

                text=page[
                    "text"
                ],

                document_id=(
                    f"combined_page_"
                    f"{page_number}"
                )
            )
        )


        for sentence in processed_sentences:

            normalized_text = sentence[
                "normalized_text"
            ]


            word_count = count_words(
                normalized_text
            )


            sentence_items.append(
                {

                    "global_index":
                        global_index,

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


            global_index += 1


    # =====================================================
    # NO VALID URDU
    # =====================================================

    if not sentence_items:

        return {

            "success": True,

            "message":
                (
                    "No extractable valid Urdu "
                    "text was found."
                ),

            "summary": {

                "total_pages":
                    len(pages),

                "total_sentences":
                    0,

                "total_words":
                    0,

                "exact_sentences":
                    0,

                "semantic_sentences":
                    0,

                "original_sentences":
                    0,

                "exact_words":
                    0,

                "semantic_words":
                    0,

                "original_words":
                    0,

                "exact_plagiarism_percentage":
                    0.0,

                "semantic_plagiarism_percentage":
                    0.0,

                "overall_plagiarism_percentage":
                    0.0,

                "similarity_basis": "exact_matches_only",

                "original_percentage":
                    0.0,

                "semantic_threshold_percentage":
                    round(
                        semantic_threshold
                        *
                        100,
                        2
                    )
            },

            "exact_matches": [],

            "semantic_matches": [],

            "original": [],

            "results": []
        }


    # =====================================================
    # RESULT ARRAY
    # =====================================================

    results = [

        None

        for _ in sentence_items
    ]


    # =====================================================
    # COUNTERS
    # =====================================================

    total_words = sum(

        item[
            "word_count"
        ]

        for item in sentence_items
    )


    exact_words = 0

    semantic_words = 0


    exact_sentences = 0

    semantic_sentences = 0


    semantic_candidates = []


    # =====================================================
    # EXACT SEARCH
    # =====================================================

    print()
    print("=" * 70)

    print(
        "ASLOOB COMBINED CHECK"
    )

    print(
        "STEP 1: EXACT SEARCH"
    )

    print("=" * 70)


    total_sentences = len(
        sentence_items
    )


    for position, item in enumerate(

        sentence_items,

        start=1
    ):


        # -------------------------------------------------
        # Keep request small:
        # max 5 source occurrences.
        # -------------------------------------------------

        matches = find_by_hash(

            item[
                "sentence_hash"
            ],

            limit=5
        )


        # =================================================
        # EXACT MATCH
        # =================================================

        if matches:

            exact_sentences += 1


            exact_words += (
                item[
                    "word_count"
                ]
            )


            first_payload = (

                matches[0].payload
                or {}
            )


            sources = (
                _build_sources(

                    matches,

                    max_sources=5
                )
            )


            results[
                item[
                    "global_index"
                ]
            ] = {

                "page_number":
                    item[
                        "page_number"
                    ],

                "uploaded_sentence":
                    item[
                        "original_text"
                    ],

                "normalized_sentence":
                    item[
                        "normalized_text"
                    ],

                "sentence_hash":
                    item[
                        "sentence_hash"
                    ],

                "word_count":
                    item[
                        "word_count"
                    ],

                "classification":
                    "exact",

                "is_exact_match":
                    True,

                "is_semantic_match":
                    False,

                "similarity_score":
                    1.0,

                "similarity_percentage":
                    100.0,

                "matched_text":
                    first_payload.get(
                        "original_text"
                    ),

                "sources":
                    sources
            }


        # =================================================
        # NOT EXACT
        # =================================================

        else:

            semantic_candidates.append(
                item
            )


        print(

            f"Exact search: "
            f"{position}"
            f"/"
            f"{total_sentences}"
        )


    # =====================================================
    # SEMANTIC SEARCH
    # =====================================================

    semantic_search_time = 0.0
    semantic_report = {}


    if semantic_candidates:

        print()
        print("=" * 70)

        print(
            "STEP 2: SEMANTIC SEARCH"
        )

        print(
            "Exact-unmatched sentences:",
            len(
                semantic_candidates
            )
        )

        print("=" * 70)


        query_texts = [

            item[
                "original_text"
            ]

            for item
            in semantic_candidates
        ]


        semantic_report = (
            search_semantic_batch(

                query_texts=
                    query_texts,

                top_k=candidate_limit()
            )
        )


        semantic_report = verify_search_report(semantic_report, query_texts, semantic_threshold)

        semantic_search_time = (

            semantic_report[
                "search_time_seconds"
            ]
        )


        # =================================================
        # CLASSIFY SEMANTIC RESULTS
        # =================================================

        for item, query_report in zip(

            semantic_candidates,

            semantic_report[
                "reports"
            ]
        ):


            best_match = None


            if query_report[
                "results"
            ]:

                best_match = (
                    query_report[
                        "results"
                    ][0]
                )


            if best_match:

                similarity = float(

                    best_match[
                        "similarity_score"
                    ]
                )

            else:

                similarity = 0.0


            # =============================================
            # SEMANTIC MATCH
            # =============================================

            if (
                similarity
                >=
                semantic_threshold
            ):

                semantic_sentences += 1


                semantic_words += (
                    item[
                        "word_count"
                    ]
                )


                semantic_source = {

                    "url":
                        best_match.get(
                            "source_url"
                        ),

                    "source":
                        best_match.get(
                            "source_dataset"
                        ),

                    "timestamp":
                        best_match.get(
                            "timestamp"
                        ),

                    "document_id":
                        best_match.get(
                            "document_id"
                        ),

                    "parquet_file":
                        best_match.get(
                            "parquet_file"
                        ),

                    "row_group":
                        best_match.get(
                            "row_group"
                        )
                }


                results[
                    item[
                        "global_index"
                    ]
                ] = {

                    "page_number":
                        item[
                            "page_number"
                        ],

                    "uploaded_sentence":
                        item[
                            "original_text"
                        ],

                    "normalized_sentence":
                        item[
                            "normalized_text"
                        ],

                    "sentence_hash":
                        item[
                            "sentence_hash"
                        ],

                    "word_count":
                        item[
                            "word_count"
                        ],

                    "classification":
                        "semantic",

                    "is_exact_match":
                        False,

                    "is_semantic_match":
                        True,

                    "similarity_score":
                        round(
                            similarity,
                            6
                        ),

                    "similarity_percentage":
                        round(
                            similarity
                            *
                            100,
                            2
                        ),

                    "matched_text":
                        best_match.get(
                            "text"
                        ),

                    "sources":
                        [
                            semantic_source
                        ]
                }


            # =============================================
            # ORIGINAL
            # =============================================

            else:

                results[
                    item[
                        "global_index"
                    ]
                ] = {

                    "page_number":
                        item[
                            "page_number"
                        ],

                    "uploaded_sentence":
                        item[
                            "original_text"
                        ],

                    "normalized_sentence":
                        item[
                            "normalized_text"
                        ],

                    "sentence_hash":
                        item[
                            "sentence_hash"
                        ],

                    "word_count":
                        item[
                            "word_count"
                        ],

                    "classification":
                        "original",

                    "is_exact_match":
                        False,

                    "is_semantic_match":
                        False,

                    "similarity_score":
                        round(
                            similarity,
                            6
                        ),

                    "similarity_percentage":
                        round(
                            similarity
                            *
                            100,
                            2
                        ),

                    "matched_text":
                        None,

                    "sources":
                        []
                }


        for item, query_report in zip(semantic_candidates, semantic_report['reports']):
            result = results[item['global_index']]
            if query_report.get('verification_review'):
                result['semantic_review'] = query_report['verification_review']
            if result['is_semantic_match'] and query_report['results'][0].get('verification'):
                result['semantic_verification'] = query_report['results'][0]['verification']

    # =====================================================
    # ORIGINAL COUNTS
    # =====================================================

    plagiarized_words = (

        exact_words
        +
        semantic_words
    )


    original_words = max(

        total_words
        -
        plagiarized_words,

        0
    )


    original_sentences = max(

        total_sentences
        -
        exact_sentences
        -
        semantic_sentences,

        0
    )


    # =====================================================
    # PERCENTAGES
    # =====================================================

    if total_words > 0:

        exact_percentage = (

            exact_words
            /
            total_words
            *
            100
        )


        semantic_percentage = (

            semantic_words
            /
            total_words
            *
            100
        )


        # Semantic matches remain a separate diagnostic and do not increase
        # the main, word-weighted similarity percentage.
        overall_percentage = exact_percentage


        original_percentage = (

            original_words
            /
            total_words
            *
            100
        )


    else:

        exact_percentage = 0.0

        semantic_percentage = 0.0

        overall_percentage = 0.0

        original_percentage = 0.0


    # =====================================================
    # GROUP RESULTS
    # =====================================================

    exact_matches = [

        result

        for result in results

        if (
            result
            and
            result[
                "classification"
            ]
            ==
            "exact"
        )
    ]


    semantic_matches = [

        result

        for result in results

        if (
            result
            and
            result[
                "classification"
            ]
            ==
            "semantic"
        )
    ]


    original_results = [

        result

        for result in results

        if (
            result
            and
            result[
                "classification"
            ]
            ==
            "original"
        )
    ]


    # =====================================================
    # FINAL REPORT
    # =====================================================

    return {

        "success": True,

        "message":
            (
                "Combined exact and semantic "
                "plagiarism check completed."
            ),

        "summary": {

            "total_pages":
                len(pages),

            "total_sentences":
                total_sentences,

            "total_words":
                total_words,

            "exact_sentences":
                exact_sentences,

            "semantic_sentences":
                semantic_sentences,

            "original_sentences":
                original_sentences,

            "exact_words":
                exact_words,

            "semantic_words":
                semantic_words,

            "original_words":
                original_words,

            "exact_plagiarism_percentage":
                round(
                    exact_percentage,
                    2
                ),

            "semantic_plagiarism_percentage":
                round(
                    semantic_percentage,
                    2
                ),

            "overall_plagiarism_percentage":
                round(
                    overall_percentage,
                    2
                ),

            "similarity_basis": "exact_matches_only",

            "original_percentage":
                round(
                    original_percentage,
                    2
                ),

            "semantic_threshold":
                semantic_threshold,

            "semantic_threshold_percentage":
                round(
                    semantic_threshold
                    *
                    100,
                    2
                ),

            **({"semantic_database_vectors": semantic_report["searched_vectors"]} if "searched_vectors" in semantic_report else {}),
            **({'semantic_verifier': semantic_report['verifier']} if 'verifier' in semantic_report else {}),

            "semantic_search_time_seconds":
                semantic_search_time
        },

        "exact_matches":
            exact_matches,

        "semantic_matches":
            semantic_matches,

        "original":
            original_results,

        "results":
            results
    }
