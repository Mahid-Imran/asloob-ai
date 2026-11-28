from src.database import (
    create_exact_collection,
    create_indexes
)


print("Creating Asloob exact collection...")

create_exact_collection()

create_indexes()

print("Qdrant setup completed.")