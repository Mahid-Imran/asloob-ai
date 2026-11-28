import json
import os

from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv


load_dotenv()


CHECKPOINT_PATH = Path(
    os.getenv(
        "FULL_IMPORT_CHECKPOINT",
        r"D:\Asloob\data\checkpoints"
        r"\full_import_checkpoint.json"
    )
)


def create_default_checkpoint():

    return {

        "version": 1,

        # Which parquet file we are processing
        "file_index": 0,

        # Next row group that should be processed
        "next_row_group": 0,

        # Overall statistics
        "documents_processed": 0,

        "empty_documents": 0,

        "valid_sentences": 0,

        "points_inserted": 0,

        # Files completely finished
        "completed_files": [],

        "last_updated": None
    }


def load_checkpoint():

    if not CHECKPOINT_PATH.exists():

        return create_default_checkpoint()


    with open(
        CHECKPOINT_PATH,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def save_checkpoint(state):

    CHECKPOINT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )


    state["last_updated"] = (
        datetime.now().isoformat(
            timespec="seconds"
        )
    )


    # Write to temporary file first.
    # This reduces the chance of corrupting
    # the real checkpoint if the program stops.
    temp_path = CHECKPOINT_PATH.with_suffix(
        ".tmp"
    )


    with open(
        temp_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            state,
            file,
            indent=4,
            ensure_ascii=False
        )


    temp_path.replace(
        CHECKPOINT_PATH
    )


def reset_checkpoint():

    if CHECKPOINT_PATH.exists():

        CHECKPOINT_PATH.unlink()


    return create_default_checkpoint()