from sentence_transformers import SentenceTransformer
import numpy as np
import os
from huggingface_hub import try_to_load_from_cache


# =========================================================
# MODEL SETTINGS
# =========================================================

MODEL_NAME = "intfloat/multilingual-e5-small"

EMBEDDING_SIZE = 384


# =========================================================
# MODEL HOLDER
# =========================================================

_model = None


def semantic_model_cached():
    """Check local model availability without a network request."""
    local_path = os.getenv("ASLOOB_MODEL_PATH")
    if local_path:
        from pathlib import Path
        return (Path(local_path) / "config.json").exists() and (Path(local_path) / "model.safetensors").exists()
    return all(isinstance(try_to_load_from_cache(MODEL_NAME, name), str) for name in ("config.json", "model.safetensors", "tokenizer.json"))


# =========================================================
# LOAD MODEL
# =========================================================

def get_semantic_model():
    """
    Load the multilingual E5 embedding model.

    The model is loaded only once and then reused.
    """

    global _model

    if _model is None:

        print(
            f"Loading semantic model: "
            f"{MODEL_NAME}"
        )

        _model = SentenceTransformer(
            os.getenv("ASLOOB_MODEL_PATH", MODEL_NAME),
            device="cpu",
            local_files_only=True
        )

        print(
            "Semantic model loaded successfully."
        )

    return _model


# =========================================================
# CREATE QUERY EMBEDDING
# =========================================================

def create_query_embedding(text):
    """
    Create an embedding for text coming from
    the user's uploaded PDF.

    E5 expects the 'query:' prefix for search queries.
    """

    if not text:
        raise ValueError(
            "Query text cannot be empty."
        )


    model = get_semantic_model()


    formatted_text = (
        "query: "
        + text.strip()
    )


    embedding = model.encode(
        formatted_text,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False
    )


    return embedding.astype(
        np.float32
    )


# =========================================================
# CREATE PASSAGE EMBEDDING
# =========================================================

def create_passage_embedding(text):
    """
    Create an embedding for text stored in
    the CulturaX semantic database.

    E5 expects the 'passage:' prefix for corpus text.
    """

    if not text:
        raise ValueError(
            "Passage text cannot be empty."
        )


    model = get_semantic_model()


    formatted_text = (
        "passage: "
        + text.strip()
    )


    embedding = model.encode(
        formatted_text,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False
    )


    return embedding.astype(
        np.float32
    )


# =========================================================
# CREATE MANY PASSAGE EMBEDDINGS
# =========================================================

def create_passage_embeddings(
    texts,
    batch_size=32
):
    """
    Create embeddings for many CulturaX texts.

    We will use this function later when importing
    the semantic corpus.
    """

    if not texts:
        return np.empty(
            (
                0,
                EMBEDDING_SIZE
            ),
            dtype=np.float32
        )


    model = get_semantic_model()


    formatted_texts = [

        "passage: "
        + text.strip()

        for text in texts

        if text
        and text.strip()
    ]


    embeddings = model.encode(

        formatted_texts,

        batch_size=batch_size,

        normalize_embeddings=True,

        convert_to_numpy=True,

        show_progress_bar=True
    )


    return embeddings.astype(
        np.float32
    )


# =========================================================
# COSINE SIMILARITY
# =========================================================

def cosine_similarity(
    vector_a,
    vector_b
):
    """
    Calculate cosine similarity between two normalized
    embeddings.

    Because embeddings are already normalized,
    dot product equals cosine similarity.
    """

    score = np.dot(
        vector_a,
        vector_b
    )


    return float(score)


# =========================================================
# COMPARE QUERY WITH PASSAGE
# =========================================================

def compare_semantic_similarity(
    query_text,
    passage_text
):
    """
    Compare an uploaded sentence against a corpus sentence.
    """

    query_embedding = (
        create_query_embedding(
            query_text
        )
    )


    passage_embedding = (
        create_passage_embedding(
            passage_text
        )
    )


    score = cosine_similarity(
        query_embedding,
        passage_embedding
    )


    return score
