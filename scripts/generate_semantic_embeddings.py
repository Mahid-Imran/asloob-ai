import json
from pathlib import Path

import numpy as np

from src.semantic_model import (
    get_semantic_model,
    EMBEDDING_SIZE
)


# =========================================================
# PATHS
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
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

CHECKPOINT_FILE = (
    PROJECT_ROOT
    / "data"
    / "semantic"
    / "embedding_checkpoint.json"
)


# =========================================================
# SETTINGS
# =========================================================

BATCH_SIZE = 64

EXPECTED_VECTOR_SIZE = 384


# =========================================================
# COUNT RECORDS
# =========================================================

def count_records(file_path):

    count = 0

    with open(
        file_path,
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:

            if line.strip():
                count += 1

    return count


# =========================================================
# CHECKPOINT
# =========================================================

def load_checkpoint():

    if not CHECKPOINT_FILE.exists():

        return {
            "next_index": 0,
            "complete": False
        }

    try:

        with open(
            CHECKPOINT_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            return json.load(file)

    except Exception:

        return {
            "next_index": 0,
            "complete": False
        }


def save_checkpoint(
    next_index,
    total_records,
    complete=False
):

    data = {
        "next_index": next_index,
        "total_records": total_records,
        "complete": complete
    }

    temp_file = (
        CHECKPOINT_FILE.with_suffix(
            ".tmp"
        )
    )

    with open(
        temp_file,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    temp_file.replace(
        CHECKPOINT_FILE
    )


# =========================================================
# CREATE EMBEDDINGS
# =========================================================

def encode_batch(
    model,
    texts
):

    formatted_texts = [

        "passage: " + text.strip()

        for text in texts
    ]

    embeddings = model.encode(

        formatted_texts,

        batch_size=BATCH_SIZE,

        normalize_embeddings=True,

        convert_to_numpy=True,

        show_progress_bar=False
    )

    return embeddings.astype(
        np.float32
    )


# =========================================================
# MAIN
# =========================================================

def main():

    print()
    print("=" * 70)
    print("ASLOOB - MODULE 2")
    print("PHASE 4: GENERATE SEMANTIC EMBEDDINGS")
    print("=" * 70)
    print()


    # -----------------------------------------------------
    # CHECK INPUT
    # -----------------------------------------------------

    if not INPUT_FILE.exists():

        print(
            "ERROR: Semantic sample file not found."
        )

        print(INPUT_FILE)

        return


    print("Input:")
    print(INPUT_FILE)
    print()

    print("Vector output:")
    print(VECTOR_FILE)
    print()


    # -----------------------------------------------------
    # COUNT RECORDS
    # -----------------------------------------------------

    print(
        "Counting semantic records..."
    )

    total_records = count_records(
        INPUT_FILE
    )

    print(
        "Total records:",
        f"{total_records:,}"
    )

    print()


    if total_records == 0:

        print(
            "ERROR: No records found."
        )

        return


    # -----------------------------------------------------
    # LOAD MODEL
    # -----------------------------------------------------

    print(
        "Loading semantic model..."
    )

    model = get_semantic_model()

    vector_dimension = (
        model.get_sentence_embedding_dimension()
    )

    print(
        "Embedding dimension:",
        vector_dimension
    )

    if (
        vector_dimension
        !=
        EXPECTED_VECTOR_SIZE
    ):

        print(
            "ERROR: Vector dimension "
            "is not 384."
        )

        return


    print()


    # -----------------------------------------------------
    # LOAD CHECKPOINT
    # -----------------------------------------------------

    checkpoint = load_checkpoint()

    start_index = int(
        checkpoint.get(
            "next_index",
            0
        )
    )


    # -----------------------------------------------------
    # CREATE / OPEN VECTOR FILE
    # -----------------------------------------------------

    if (
        start_index == 0
        or
        not VECTOR_FILE.exists()
    ):

        print(
            "Creating new vector file..."
        )

        vectors = np.lib.format.open_memmap(

            VECTOR_FILE,

            mode="w+",

            dtype=np.float32,

            shape=(
                total_records,
                EMBEDDING_SIZE
            )
        )

        start_index = 0

    else:

        print(
            "Resuming previous generation..."
        )

        print(
            "Resume from:",
            f"{start_index:,}"
        )

        vectors = np.lib.format.open_memmap(

            VECTOR_FILE,

            mode="r+"
        )


    print()

    print(
        "Vector shape:",
        vectors.shape
    )

    print()


    # -----------------------------------------------------
    # READ SENTENCES
    # -----------------------------------------------------

    batch_texts = []
    batch_indices = []


    with open(
        INPUT_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        for index, line in enumerate(file):

            # Resume support
            if index < start_index:
                continue


            if not line.strip():
                continue


            record = json.loads(
                line
            )

            text = record.get(
                "text",
                ""
            )


            if not text.strip():
                continue


            batch_texts.append(
                text
            )

            batch_indices.append(
                index
            )


            # ---------------------------------------------
            # PROCESS FULL BATCH
            # ---------------------------------------------

            if len(batch_texts) >= BATCH_SIZE:

                embeddings = encode_batch(
                    model,
                    batch_texts
                )


                for position, vector_index in enumerate(
                    batch_indices
                ):

                    vectors[
                        vector_index
                    ] = embeddings[
                        position
                    ]


                vectors.flush()


                next_index = (
                    batch_indices[-1]
                    + 1
                )


                save_checkpoint(

                    next_index=
                        next_index,

                    total_records=
                        total_records,

                    complete=False
                )


                # -----------------------------------------
                # PROGRESS
                # -----------------------------------------

                if (
                    next_index % 1000
                    <
                    BATCH_SIZE
                ):

                    percentage = (

                        next_index
                        /
                        total_records
                        *
                        100
                    )


                    print(

                        f"Embeddings: "
                        f"{next_index:,}"
                        f"/"
                        f"{total_records:,}"

                        f" | "
                        f"{percentage:.2f}%"
                    )


                batch_texts = []
                batch_indices = []


        # =================================================
        # LAST PARTIAL BATCH
        # =================================================

        if batch_texts:

            embeddings = encode_batch(
                model,
                batch_texts
            )


            for position, vector_index in enumerate(
                batch_indices
            ):

                vectors[
                    vector_index
                ] = embeddings[
                    position
                ]


            vectors.flush()


            next_index = (
                batch_indices[-1]
                + 1
            )


            save_checkpoint(

                next_index=
                    next_index,

                total_records=
                    total_records,

                complete=False
            )


    # =====================================================
    # COMPLETE
    # =====================================================

    vectors.flush()


    save_checkpoint(

        next_index=
            total_records,

        total_records=
            total_records,

        complete=True
    )


    # -----------------------------------------------------
    # VERIFY
    # -----------------------------------------------------

    final_vectors = np.load(

        VECTOR_FILE,

        mmap_mode="r"
    )


    first_norm = np.linalg.norm(
        final_vectors[0]
    )

    last_norm = np.linalg.norm(
        final_vectors[-1]
    )


    print()
    print("=" * 70)
    print("EMBEDDING GENERATION COMPLETE")
    print("=" * 70)

    print()

    print(
        "Total embeddings:",
        f"{final_vectors.shape[0]:,}"
    )

    print(
        "Vector dimension:",
        final_vectors.shape[1]
    )

    print(
        "Data type:",
        final_vectors.dtype
    )

    print()

    print(
        "First vector norm:",
        round(
            float(first_norm),
            4
        )
    )

    print(
        "Last vector norm:",
        round(
            float(last_norm),
            4
        )
    )

    print()

    print(
        "Saved vectors:"
    )

    print(
        VECTOR_FILE
    )

    print()

    print(
        "Checkpoint:"
    )

    print(
        CHECKPOINT_FILE
    )

    print()

    print(
        "PHASE 4 COMPLETE"
    )


if __name__ == "__main__":

    main()