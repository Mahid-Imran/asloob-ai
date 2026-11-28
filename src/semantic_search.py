import json
import time

from pathlib import Path

import numpy as np

from src.semantic_model import (
    create_query_embedding
)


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
# VECTOR HOLDER
# =========================================================

_semantic_vectors = None


# =========================================================
# LOAD VECTORS
# =========================================================

def get_semantic_vectors():
    """
    Load semantic vectors using memory mapping.

    mmap_mode='r' means NumPy does not need to copy
    the full vector matrix into RAM.
    """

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
            "Vector shape:",
            _semantic_vectors.shape
        )


    return _semantic_vectors


# =========================================================
# GET METADATA FOR MATCHED INDICES
# =========================================================

def load_records_by_indices(
    required_indices
):
    """
    Read only the metadata records that correspond
    to the top matching vector indices.

    This avoids loading all 100,000 JSON records
    into RAM.
    """

    required_indices = set(
        int(index)
        for index in required_indices
    )


    records = {}


    with open(
        METADATA_FILE,
        "r",
        encoding="utf-8"
    ) as file:


        for line_number, line in enumerate(file):


            if line_number not in required_indices:
                continue


            if not line.strip():
                continue


            record = json.loads(
                line
            )


            records[
                line_number
            ] = record


            if (
                len(records)
                ==
                len(required_indices)
            ):

                break


    return records


# =========================================================
# SEMANTIC SEARCH
# =========================================================

def search_semantic(
    query_text,
    top_k=5
):
    """
    Search the semantic CulturaX corpus.

    Steps:

    1. Convert user query into E5 query embedding.
    2. Compare it with all stored passage embeddings.
    3. Select highest cosine similarities.
    4. Return text and source information.
    """

    if (
        not query_text
        or
        not query_text.strip()
    ):

        raise ValueError(
            "Query text cannot be empty."
        )


    if top_k < 1:

        raise ValueError(
            "top_k must be at least 1."
        )


    # -----------------------------------------------------
    # LOAD VECTOR MATRIX
    # -----------------------------------------------------

    vectors = get_semantic_vectors()


    total_vectors = vectors.shape[0]


    if top_k > total_vectors:

        top_k = total_vectors


    # -----------------------------------------------------
    # CREATE QUERY EMBEDDING
    # -----------------------------------------------------

    start_time = (
        time.perf_counter()
    )


    query_vector = (
        create_query_embedding(
            query_text
        )
    )


    # -----------------------------------------------------
    # VALIDATE DIMENSIONS
    # -----------------------------------------------------

    if (
        query_vector.shape[0]
        !=
        vectors.shape[1]
    ):

        raise ValueError(

            "Query embedding dimension "
            "does not match stored vectors."
        )


    # -----------------------------------------------------
    # COSINE SIMILARITY
    # -----------------------------------------------------
    #
    # Both query and stored embeddings are normalized.
    #
    # Therefore:
    #
    # cosine similarity
    # =
    # dot product
    #
    # -----------------------------------------------------

    scores = np.dot(
        vectors,
        query_vector
    )


    # -----------------------------------------------------
    # FIND TOP K
    # -----------------------------------------------------

    top_indices = np.argpartition(

        scores,

        -top_k

    )[-top_k:]


    # Sort best to worst

    top_indices = top_indices[

        np.argsort(
            scores[top_indices]
        )[::-1]

    ]


    # -----------------------------------------------------
    # LOAD METADATA
    # -----------------------------------------------------

    metadata = (
        load_records_by_indices(
            top_indices
        )
    )


    # -----------------------------------------------------
    # BUILD RESULTS
    # -----------------------------------------------------

    results = []


    for rank, index in enumerate(
        top_indices,
        start=1
    ):

        index = int(index)


        score = float(
            scores[index]
        )


        record = metadata.get(
            index,
            {}
        )


        result = {

            "rank":
                rank,

            "semantic_index":
                index,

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


        results.append(
            result
        )


    # -----------------------------------------------------
    # SEARCH TIME
    # -----------------------------------------------------

    elapsed_time = (

        time.perf_counter()
        -
        start_time
    )


    return {

        "query":
            query_text,

        "searched_vectors":
            int(total_vectors),

        "top_k":
            top_k,

        "search_time_seconds":
            round(
                elapsed_time,
                4
            ),

        "results":
            results
    }