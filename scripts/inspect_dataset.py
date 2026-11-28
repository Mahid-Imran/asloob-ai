import duckdb

file_path = r"D:\Asloob\data\raw\CulturaX_Urdu\ur\ur_part_00000.parquet"

df = duckdb.sql(f"""
    SELECT text, timestamp, url, source
    FROM read_parquet('{file_path}')
    LIMIT 5
""").df()

print(df)