from pathlib import Path

dataset_path = Path(
    r"D:\Asloob\data\raw\CulturaX_Urdu\ur"
)

print("Dataset folder exists:", dataset_path.exists())

files = list(dataset_path.glob("*.parquet"))

print("Parquet files found:", len(files))

for file in files:
    print(file.name)