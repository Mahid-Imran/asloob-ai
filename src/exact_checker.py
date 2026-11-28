from src.pdf_extractor import (
    extract_pdf_pages
)

from src.text_preprocessor import (
    process_document,
    count_words
)

from src.database import (
    find_many_by_hashes
)


# =========================================================
# SOURCES
# =========================================================

def build_sources(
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


        # -------------------------------------------------
        # Full CulturaX database format
        # -------------------------------------------------

        if (
            payload.get(
                "source_url"
            )

            or

            payload.get(
                "document_id"
            )
        ):

            source = {

                "url":
                    payload.get(
                        "source_url"
                    ),

                "source":
                    payload.get(
                        "source_dataset"
                    ),

                "timestamp":
                    payload.get(
                        "timestamp"
                    ),

                "document_id":
                    payload.get(
                        "document_id"
                    ),

                "parquet_file":
                    payload.get(
                        "parquet_file"
                    ),

                "row_group":
                    payload.get(
                        "row_group"
                    )
            }


            key = (

                source["url"],

                source["document_id"]
            )


            if key not in seen:

                seen.add(
                    key
                )

                sources.append(
                    source
                )


        # -------------------------------------------------
        # Old sample DB format
        # -------------------------------------------------

        old_sources = payload.get(
            "sources",
            []
        )


        if isinstance(
            old_sources,
            list
        ):

            for source in old_sources:

                if not isinstance(
                    source,
                    dict
                ):

                    continue


                normalized_source = {

                    "url":
                        source.get(
                            "url"
                        ),

                    "source":
                        source.get(
                            "source"
                        ),

                    "timestamp":
                        source.get(
                            "timestamp"
                        ),

                    "document_id":
                        source.get(
                            "document_id"
                        )
                }


                key = (

                    normalized_source[
                        "url"
                    ],

                    normalized_source[
                        "document_id"
                    ]
                )


                if key in seen:

                    continue


                seen.add(
                    key
                )


                sources.append(
                    normalized_source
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
# EXACT PDF CHECK
# =========================================================

def check_pdf_exact_plagiarism(
    pdf_path
):

    pages = extract_pdf_pages(
        pdf_path
    )


    sentence_items = []


    # =====================================================
    # PREPROCESS PDF FIRST
    # =====================================================

    for page in pages:

        page_number = (
            page[
                "page_number"
            ]
        )


        processed = process_document(

            text=
                page[
                    "text"
                ],

            document_id=(
                f"uploaded_page_"
                f"{page_number}"
            )
        )


        for sentence in processed:

            normalized_text = (
                sentence[
                    "normalized_text"
                ]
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
                        count_words(
                            normalized_text
                        )
                }
            )


    # =====================================================
    # NO VALID TEXT
    # =====================================================

    if not sentence_items:

        return {

            "summary": {

                "total_pages":
                    len(pages),

                "total_checked_sentences":
                    0,

                "matched_sentences":
                    0,

                "unmatched_sentences":
                    0,

                "total_words":
                    0,

                "matched_words":
                    0,

                "unmatched_words":
                    0,

                "exact_plagiarism_percentage":
                    0.0,

                "sentence_match_percentage":
                    0.0
            },

            "matches": [],

            "unmatched": [],

            "results": []
        }


    # =====================================================
    # ONE BATCH QDRANT SEARCH
    # =====================================================

    hashes = [

        item[
            "sentence_hash"
        ]

        for item
        in sentence_items
    ]


    matches_by_hash = (
        find_many_by_hashes(

            hashes,

            per_hash_limit=1,

            page_size=256
        )
    )


    # =====================================================
    # BUILD REPORT
    # =====================================================

    results = []


    total_words = 0

    matched_words = 0

    matched_sentences = 0


    for item in sentence_items:

        word_count = (
            item[
                "word_count"
            ]
        )


        total_words += (
            word_count
        )


        matches = (
            matches_by_hash.get(

                item[
                    "sentence_hash"
                ],

                []
            )
        )


        if matches:

            matched_sentences += 1

            matched_words += (
                word_count
            )


            first_payload = (

                matches[0].payload
                or {}
            )


            sources = (
                build_sources(
                    matches
                )
            )


            result = {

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

                "word_count":
                    word_count,

                "sentence_hash":
                    item[
                        "sentence_hash"
                    ],

                "is_exact_match":
                    True,

                "matched_text":
                    first_payload.get(
                        "original_text"
                    ),

                "sources":
                    sources,

                "source_count":
                    len(
                        sources
                    )
            }


        else:

            result = {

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

                "word_count":
                    word_count,

                "sentence_hash":
                    item[
                        "sentence_hash"
                    ],

                "is_exact_match":
                    False,

                "matched_text":
                    None,

                "sources":
                    [],

                "source_count":
                    0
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


    if total_words:

        exact_percentage = (

            matched_words
            /
            total_words
            *
            100
        )

    else:

        exact_percentage = 0.0


    if total_sentences:

        sentence_percentage = (

            matched_sentences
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
            "is_exact_match"
        ]
    ]


    unmatched = [

        result

        for result in results

        if not result[
            "is_exact_match"
        ]
    ]


    # =====================================================
    # FINAL
    # =====================================================

    return {

        "summary": {

            "total_pages":
                len(pages),

            "total_checked_sentences":
                total_sentences,

            "matched_sentences":
                matched_sentences,

            "unmatched_sentences":
                (
                    total_sentences
                    -
                    matched_sentences
                ),

            "total_words":
                total_words,

            "matched_words":
                matched_words,

            "unmatched_words":
                (
                    total_words
                    -
                    matched_words
                ),

            "exact_plagiarism_percentage":
                round(
                    exact_percentage,
                    2
                ),

            "sentence_match_percentage":
                round(
                    sentence_percentage,
                    2
                )
        },

        "matches":
            matches,

        "unmatched":
            unmatched,

        "results":
            results
    }