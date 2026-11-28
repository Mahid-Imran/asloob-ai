from pathlib import Path

import pyarrow.parquet as pq


def get_parquet_info(file_path):
    """
    Show basic information about a Parquet file.
    """

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Parquet file not found: {file_path}"
        )

    parquet_file = pq.ParquetFile(
        file_path
    )

    return {
        "file_name": file_path.name,
        "num_rows": parquet_file.metadata.num_rows,
        "num_row_groups": parquet_file.num_row_groups,
        "columns": parquet_file.schema.names
    }


def read_parquet_batches(
    file_path,
    batch_size=100
):
    """
    Read CulturaX Parquet file in small batches.

    Does NOT load the complete file into memory.
    """

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Parquet file not found: {file_path}"
        )

    parquet_file = pq.ParquetFile(
        file_path
    )

    batches = parquet_file.iter_batches(
        batch_size=batch_size,

        columns=[
            "text",
            "timestamp",
            "url",
            "source"
        ]
    )

    for batch_number, batch in enumerate(
        batches,
        start=1
    ):

        dataframe = batch.to_pandas()

        yield batch_number, dataframe




        








def read_parquet_row_groups(
    file_path,
    start_row_group=0
):
    """
    Read a Parquet file one row group at a time.

    This is useful for the full CulturaX import because
    a checkpoint can resume directly from a row group.
    """

    file_path = Path(file_path)

    if not file_path.exists():

        raise FileNotFoundError(
            f"Parquet file not found: {file_path}"
        )


    parquet_file = pq.ParquetFile(
        file_path
    )


    total_row_groups = (
        parquet_file.num_row_groups
    )


    if start_row_group >= total_row_groups:

        return


    for row_group_index in range(
        start_row_group,
        total_row_groups
    ):

        table = parquet_file.read_row_group(
            row_group_index,

            columns=[
                "text",
                "timestamp",
                "url",
                "source"
            ]
        )


        dataframe = table.to_pandas()


        yield (
            row_group_index,
            total_row_groups,
            dataframe
        )