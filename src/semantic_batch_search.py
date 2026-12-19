import json
import time

from pathlib import Path

import numpy as np

from src.semantic_model import (
    get_semantic_model
)
from src.semantic_qdrant import semantic_backend, search_semantic_qdrant_batch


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


VECTOR_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "semantic_vectors_100k.npy"
)


# =========================================================
# VECTOR CACHE
# =========================================================

_semantic_vectors = None


# =========================================================
# LOAD SEMANTIC VECTORS
# =========================================================

def get_semantic_vectors():

    global _semantic_vectors


    if _semantic_vectors is None:

        if not VECTOR_FILE.exists():

            raise FileNotFoundError(
                f"Semantic vector file not found: "
                f"{VECTOR_FILE}"
            )


        print(
            "Loading semantic vectors..."
        )


        _semantic_vectors = np.load(

            VECTOR_FILE,

            mmap_mode="r"
        )


        print(
            "Semantic vectors ready."
        )


        print(
            "Shape:",
            _semantic_vectors.shape
        )


    return _semantic_vectors


# =========================================================
# LOAD ONLY REQUIRED METADATA
# =========================================================

def load_records_by_indices(
    indices
):

    required = set(

        int(index)

        for index in indices
    )


    records = {}


    if not required:

        return records


    with open(
        METADATA_FILE,
        "r",
        encoding="utf-8"
    ) as file:


        for line_number, line in enumerate(
            file
        ):


            if line_number not in required:
                continue


            if not line.strip():
                continue


            records[
                line_number
            ] = json.loads(
                line
            )


            if (
                len(records)
                ==
                len(required)
            ):

                break


    return records


# =========================================================
# BATCH SEMANTIC SEARCH
# =========================================================

def search_semantic_batch(
    query_texts,
    top_k=1,
    model_batch_size=32,
    search_batch_size=16
):
    """
    Search many uploaded Urdu sentences together.

    This is much faster than calling semantic search
    separately for every PDF sentence.
    """

    if semantic_backend() == "qdrant":
        return search_semantic_qdrant_batch(
            query_texts, top_k=top_k, model_batch_size=model_batch_size,
            search_batch_size=search_batch_size,
        )


    if not query_texts:

        return {

            "query_count": 0,

            "searched_vectors": 0,

            "search_time_seconds": 0.0,

            "reports": []
        }


    # -----------------------------------------------------
    # Validate text
    # -----------------------------------------------------

    clean_queries = []


    for text in query_texts:

        if (
            text
            and
            str(text).strip()
        ):

            clean_queries.append(
                str(text).strip()
            )

        else:

            clean_queries.append(
                ""
            )


    # -----------------------------------------------------
    # Load model
    # -----------------------------------------------------

    model = get_semantic_model()


    # -----------------------------------------------------
    # Create QUERY embeddings
    # -----------------------------------------------------

    formatted_queries = [

        "query: " + text

        for text in clean_queries
    ]


    print()

    print(
        "Generating PDF query embeddings..."
    )


    start_time = (
        time.perf_counter()
    )


    query_embeddings = model.encode(

        formatted_queries,

        batch_size=model_batch_size,

        normalize_embeddings=True,

        convert_to_numpy=True,

        show_progress_bar=True
    )


    query_embeddings = (
        query_embeddings.astype(
            np.float32
        )
    )


    # -----------------------------------------------------
    # Load CulturaX vectors
    # -----------------------------------------------------

    vectors = get_semantic_vectors()


    total_vectors = (
        vectors.shape[0]
    )


    if (
        query_embeddings.shape[1]
        !=
        vectors.shape[1]
    ):

        raise ValueError(

            "Query vector dimension does not "
            "match semantic database vectors."
        )


    if top_k < 1:

        top_k = 1


    if top_k > total_vectors:

        top_k = total_vectors


    # -----------------------------------------------------
    # Search in small batches
    # -----------------------------------------------------

    raw_results = []

    all_required_indices = set()


    total_queries = len(
        clean_queries
    )


    for batch_start in range(

        0,

        total_queries,

        search_batch_size
    ):


        batch_end = min(

            batch_start
            +
            search_batch_size,

            total_queries
        )


        query_batch = (

            query_embeddings[
                batch_start:
                batch_end
            ]
        )


        # -------------------------------------------------
        # Cosine similarity
        #
        # Both vectors are normalized.
        # Therefore dot product = cosine similarity.
        # -------------------------------------------------

        scores_matrix = np.dot(

            query_batch,

            vectors.T
        )


        # -------------------------------------------------
        # Find Top K for each query
        # -------------------------------------------------

        for local_index in range(

            scores_matrix.shape[0]
        ):


            scores = (
                scores_matrix[
                    local_index
                ]
            )


            top_indices = np.argpartition(

                scores,

                -top_k

            )[-top_k:]


            top_indices = top_indices[

                np.argsort(
                    scores[
                        top_indices
                    ]
                )[::-1]

            ]


            query_results = []


            for rank, index in enumerate(

                top_indices,

                start=1
            ):


                index = int(
                    index
                )


                score = float(
                    scores[
                        index
                    ]
                )


                all_required_indices.add(
                    index
                )


                query_results.append(
                    {

                        "rank":
                            rank,

                        "semantic_index":
                            index,

                        "similarity_score":
                            score
                    }
                )


            raw_results.append(
                query_results
            )


        print(

            f"Semantic search: "
            f"{batch_end:,}"
            f"/"
            f"{total_queries:,}"
        )


    # -----------------------------------------------------
    # Read metadata only once
    # -----------------------------------------------------

    metadata = load_records_by_indices(

        all_required_indices
    )


    # -----------------------------------------------------
    # Build final reports
    # -----------------------------------------------------

    reports = []


    for query_index, query_results in enumerate(
        raw_results
    ):


        final_matches = []


        for raw_match in query_results:


            semantic_index = (
                raw_match[
                    "semantic_index"
                ]
            )


            score = (
                raw_match[
                    "similarity_score"
                ]
            )


            record = metadata.get(
                semantic_index,
                {}
            )


            final_matches.append(
                {

                    "rank":
                        raw_match[
                            "rank"
                        ],

                    "semantic_index":
                        semantic_index,

                    "similarity_score":
                        round(
                            score,
                            6
                        ),

                    "similarity_percentage":
                        round(
                            score * 100,
                            2
                        ),

                    "text":
                        record.get(
                            "text"
                        ),

                    "normalized_text":
                        record.get(
                            "normalized_text"
                        ),

                    "sentence_hash":
                        record.get(
                            "sentence_hash"
                        ),

                    "source_url":
                        record.get(
                            "source_url"
                        ),

                    "source_dataset":
                        record.get(
                            "source_dataset"
                        ),

                    "timestamp":
                        record.get(
                            "timestamp"
                        ),

                    "document_id":
                        record.get(
                            "document_id"
                        ),

                    "parquet_file":
                        record.get(
                            "parquet_file"
                        ),

                    "row_group":
                        record.get(
                            "row_group"
                        )
                }
            )


        reports.append(
            {

                "query_index":
                    query_index,

                "query":
                    clean_queries[
                        query_index
                    ],

                "results":
                    final_matches
            }
        )


    elapsed_time = (

        time.perf_counter()
        -
        start_time
    )


    return {

        "query_count":
            total_queries,

        "searched_vectors":
            int(
                total_vectors
            ),

        "top_k":
            top_k,

        "search_time_seconds":
            round(
                elapsed_time,
                4
            ),

        "reports":
            reports
    }
