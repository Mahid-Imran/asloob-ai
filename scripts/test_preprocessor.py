import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.text_preprocessor import (
    normalize_for_exact,
    create_sentence_hash,
    process_document
)



from src.text_preprocessor import (
    normalize_for_exact,
    create_sentence_hash,
    process_document
)


sentence1 = "مصنوعی ذہانت، تعلیم میں اہم کردار ادا کرتی ہے۔"

sentence2 = "مصنوعی  ذہانت تعلیم میں اہم کردار ادا کرتی ہے"

sentence3 = "مصنوعی ذہانت تعلیم میں بہت اہم کردار ادا کرتی ہے۔"


normalized1 = normalize_for_exact(sentence1)
normalized2 = normalize_for_exact(sentence2)
normalized3 = normalize_for_exact(sentence3)


print("Sentence 1:")
print(sentence1)

print("\nSentence 2:")
print(sentence2)

print("\nNormalized 1:")
print(normalized1)

print("\nNormalized 2:")
print(normalized2)


hash1 = create_sentence_hash(normalized1)
hash2 = create_sentence_hash(normalized2)
hash3 = create_sentence_hash(normalized3)


print("\nHash 1:")
print(hash1)

print("\nHash 2:")
print(hash2)

print("\nSame content hashes equal:")
print(hash1 == hash2)

print("\nChanged sentence hash equal:")
print(hash1 == hash3)



print("\n\nDOCUMENT TEST")
print("=" * 70)

document = """
مصنوعی ذہانت تعلیم میں اہم کردار ادا کرتی ہے۔
پاکستان میں جدید ٹیکنالوجی تیزی سے ترقی کر رہی ہے۔
مزید پڑھیں
طلبہ نئی ٹیکنالوجی سے مختلف طریقوں سے فائدہ حاصل کر رہے ہیں۔
"""

results = process_document(document)

for i, item in enumerate(results, start=1):
    print(f"\nSentence {i}")
    print("Original:")
    print(item["original_text"])

    print("Normalized:")
    print(item["normalized_text"])

    print("Hash:")
    print(item["sentence_hash"])