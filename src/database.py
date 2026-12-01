import os
import time

from pathlib import Path

from dotenv import load_dotenv

from qdrant_client import (
    QdrantClient,
    models
)


# =========================================================
# PROJECT ROOT
# =========================================================

PROJECT_ROOT = (
    Path(__file__)
    .resolve()
    .parents[1]
)


# =========================================================
# LOAD ENVIRONMENT
# =========================================================

load_dotenv(
    PROJECT_ROOT / ".env"
)


# =========================================================
# QDRANT SETTINGS
# =========================================================

QDRANT_URL = os.getenv(
    "QDRANT_URL",
    "http://localhost:6333"
)


COLLECTION_NAME = os.getenv(
    "QDRANT_COLLECTION",
    "asloob_exact_full"
)


QDRANT_TIMEOUT = float(
    os.getenv(
        "QDRANT_TIMEOUT",
        "60"
    )
)


QDRANT_MAX_RETRIES = int(
    os.getenv(
        "QDRANT_MAX_RETRIES",
        "4"
    )
)


# =========================================================
# PAYLOAD FIELDS
# =========================================================

EXACT_PAYLOAD_FIELDS = [

    "sentence_hash",

    "original_text",

    "normalized_text",

    "source_url",

    "source_dataset",

    "timestamp",

    "document_id",

    "sentence_number",

    "parquet_file",

    "row_group",

    "sources",

    "source_count"
]


# =========================================================
# CLIENT HOLDER
# =========================================================

_client = None


# =========================================================
# CREATE CLIENT
# =========================================================

def _create_client():

    return QdrantClient(

        url=QDRANT_URL,

        timeout=QDRANT_TIMEOUT,

        prefer_grpc=False
    )


# =========================================================
# GET CLIENT
# =========================================================

def get_client():

    global _client


    if _client is None:

        _client = _create_client()


    return _client


# =========================================================
# RESET CLIENT
# =========================================================

def reset_client():

    global _client


    if _client is not None:

        try:

            _client.close()

        except Exception:

            pass


    _client = _create_client()


    return _client


# =========================================================
# RETRY QDRANT OPERATIONS
# =========================================================

def _run_with_retry(
    operation_name,
    operation
):

    last_error = None


    for attempt in range(
        1,
        QDRANT_MAX_RETRIES + 1
    ):

        try:

            return operation(
                get_client()
            )


        except Exception as error:

            last_error = error


            print()
            print(
                f"Qdrant {operation_name} failed"
            )

            print(
                f"Attempt: "
                f"{attempt}/"
                f"{QDRANT_MAX_RETRIES}"
            )

            print(
                "Reason:",
                str(error)
            )


            if (
                attempt
                >=
                QDRANT_MAX_RETRIES
            ):

                break


            reset_client()


            delay = min(
                2 ** (attempt - 1),
                5
            )


            print(
                f"Retrying in "
                f"{delay} second(s)..."
            )


            time.sleep(
                delay
            )


    raise RuntimeError(

        f"Qdrant {operation_name} failed "
        f"after {QDRANT_MAX_RETRIES} attempts. "
        f"Last error: {last_error}"

    ) from last_error


# =========================================================
# CHECK QDRANT
# =========================================================

def check_qdrant_connection():

    try:

        def operation(client):

            return client.get_collection(
                COLLECTION_NAME
            )


        info = _run_with_retry(

            "health check",

            operation
        )


        return {

            "ok":
                bool(info.points_count),

            "collection":
                COLLECTION_NAME,

            "points":
                info.points_count
                or 0,

            "status":
                str(
                    info.status
                ),

            "message":
                ("Qdrant exact database is ready." if info.points_count else "The Qdrant collection is empty. Import reference sentences first.")
        }


    except Exception as error:

        return {

            "ok":
                False,

            "collection":
                COLLECTION_NAME,

            "points":
                0,

            "status":
                "unavailable",

            "message":
                str(error)
        }


# =========================================================
# CREATE COLLECTION
# =========================================================

def create_exact_collection():

    client = get_client()


    if client.collection_exists(
        COLLECTION_NAME
    ):

        print(
            f"Collection "
            f"'{COLLECTION_NAME}' "
            f"already exists."
        )

        return


    client.create_collection(

        collection_name=
            COLLECTION_NAME,

        vectors_config={}
    )


    print(
        f"Collection "
        f"'{COLLECTION_NAME}' "
        f"created."
    )


# =========================================================
# CREATE INDEX
# =========================================================
#
# IMPORTANT:
# Do not run this again on your existing 45M database.
#
# =========================================================

def create_indexes():

    client = get_client()


    client.create_payload_index(

        collection_name=
            COLLECTION_NAME,

        field_name=
            "sentence_hash",

        field_schema=
            models.KeywordIndexParams(

                type=
                    models.KeywordIndexType.KEYWORD,

                memory=
                    models.Memory.COLD
            ),

        wait=True
    )


# =========================================================
# SINGLE EXACT HASH SEARCH
# =========================================================

def find_by_hash(
    sentence_hash,
    limit=5
):

    if not sentence_hash:

        return []


    limit = max(
        1,
        min(
            int(limit),
            5
        )
    )


    def operation(client):

        points, _ = client.scroll(

            collection_name=
                COLLECTION_NAME,

            scroll_filter=
                models.Filter(

                    must=[

                        models.FieldCondition(

                            key=
                                "sentence_hash",

                            match=
                                models.MatchValue(

                                    value=
                                        sentence_hash
                                )
                        )
                    ]
                ),

            limit=
                limit,

            with_payload=
                EXACT_PAYLOAD_FIELDS,

            with_vectors=
                False
        )


        return points


    return _run_with_retry(

        "single exact hash search",

        operation
    )


# =========================================================
# FAST MULTIPLE-HASH SEARCH
# =========================================================

def find_many_by_hashes(
    sentence_hashes,
    per_hash_limit=1,
    page_size=512
):
    """
    Search many PDF sentence hashes together.

    Old method:
        30 sentences = 30 HTTP requests to Qdrant.

    New method:
        30 sentence hashes are searched together
        using MatchAny.

    Usually this requires only one or a few Qdrant
    requests.
    """


    # -----------------------------------------------------
    # Remove empty hashes and duplicates
    # -----------------------------------------------------

    unique_hashes = list(

        dict.fromkeys(

            hash_value

            for hash_value
            in sentence_hashes

            if hash_value
        )
    )


    results = {

        hash_value: []

        for hash_value
        in unique_hashes
    }


    if not unique_hashes:

        return results


    per_hash_limit = max(
        1,
        int(
            per_hash_limit
        )
    )


    page_size = max(
        50,
        int(
            page_size
        )
    )


    print()
    print("=" * 70)

    print(
        "BATCH EXACT SEARCH"
    )

    print("=" * 70)

    print(
        "Unique PDF hashes:",
        len(
            unique_hashes
        )
    )


    # -----------------------------------------------------
    # IMPORTANT:
    #
    # Keep the MatchAny filter constant while paging.
    #
    # Do not change the hash list between offsets.
    # -----------------------------------------------------

    offset = None

    page_number = 0

    max_pages = 50


    while (
        page_number
        <
        max_pages
    ):

        page_number += 1


        def operation(client):

            return client.scroll(

                collection_name=
                    COLLECTION_NAME,

                scroll_filter=
                    models.Filter(

                        must=[

                            models.FieldCondition(

                                key=
                                    "sentence_hash",

                                match=
                                    models.MatchAny(

                                        any=
                                            unique_hashes
                                    )
                            )
                        ]
                    ),

                offset=
                    offset,

                limit=
                    page_size,

                with_payload=
                    EXACT_PAYLOAD_FIELDS,

                with_vectors=
                    False
            )


        points, next_offset = (
            _run_with_retry(

                "batch exact hash search",

                operation
            )
        )


        # -------------------------------------------------
        # Save returned points by hash
        # -------------------------------------------------

        for point in points:

            payload = (
                point.payload
                or {}
            )


            hash_value = (
                payload.get(
                    "sentence_hash"
                )
            )


            if (
                hash_value
                not in results
            ):

                continue


            if (
                len(
                    results[
                        hash_value
                    ]
                )
                >=
                per_hash_limit
            ):

                continue


            results[
                hash_value
            ].append(
                point
            )


        # -------------------------------------------------
        # Check whether all possible requested hashes
        # already have at least one result.
        # -------------------------------------------------

        found_count = sum(

            1

            for matches
            in results.values()

            if matches
        )


        print(

            f"Batch page {page_number}: "
            f"{found_count}/"
            f"{len(unique_hashes)} "
            f"hashes matched"
        )


        # -------------------------------------------------
        # No more Qdrant results
        # -------------------------------------------------

        if not points:

            break


        if next_offset is None:

            break


        # -------------------------------------------------
        # All requested hashes matched
        # -------------------------------------------------

        if (
            found_count
            ==
            len(
                unique_hashes
            )
        ):

            break


        offset = next_offset


    # =====================================================
    # FINAL SUMMARY
    # =====================================================

    matched_count = sum(

        1

        for matches
        in results.values()

        if matches
    )


    print()

    print(
        "Exact hashes matched:",
        matched_count
    )


    print(
        "Exact hashes unmatched:",
        (
            len(unique_hashes)
            -
            matched_count
        )
    )


    print("=" * 70)
    print()


    return results
