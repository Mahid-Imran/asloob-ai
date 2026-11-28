import re
import html
import hashlib
import unicodedata


# ---------------------------------------------------------
# DIGIT NORMALIZATION
# ---------------------------------------------------------

DIGIT_MAP = str.maketrans({
    "۰": "0",
    "۱": "1",
    "۲": "2",
    "۳": "3",
    "۴": "4",
    "۵": "5",
    "۶": "6",
    "۷": "7",
    "۸": "8",
    "۹": "9",

    "٠": "0",
    "١": "1",
    "٢": "2",
    "٣": "3",
    "٤": "4",
    "٥": "5",
    "٦": "6",
    "٧": "7",
    "٨": "8",
    "٩": "9",
})


# ---------------------------------------------------------
# DOCUMENT CLEANING
# ---------------------------------------------------------

def clean_document_text(text):
    if not text:
        return ""

    # Convert HTML entities such as &amp;
    text = html.unescape(text)

    # Unicode normalization
    text = unicodedata.normalize("NFKC", text)

    # Remove zero-width / direction characters
    text = re.sub(
        r"[\u200B-\u200F\u202A-\u202E\u2060\uFEFF]",
        "",
        text
    )

    # Remove control characters except newline/tab
    text = re.sub(
        r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]",
        "",
        text
    )

    # Normalize repeated spaces
    text = re.sub(r"[ \t]+", " ", text)

    # Normalize too many new lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ---------------------------------------------------------
# SENTENCE SPLITTING
# ---------------------------------------------------------

def split_urdu_sentences(text):
    text = clean_document_text(text)

    if not text:
        return []

    # PDF line breaks are usually visual line wraps,
    # not real sentence boundaries.
    text = re.sub(r"\s+", " ", text).strip()

    # Split only when a real sentence-ending mark appears.
    sentences = re.split(
        r"(?<=[۔؟?!])\s+|(?<=\.)\s+",
        text
    )

    cleaned_sentences = []

    for sentence in sentences:
        sentence = sentence.strip()

        if sentence:
            cleaned_sentences.append(sentence)

    return cleaned_sentences


# ---------------------------------------------------------
# URDU CHARACTER CHECKING
# ---------------------------------------------------------

def urdu_character_count(text):
    return len(
        re.findall(r"[\u0600-\u06FF]", text)
    )


def urdu_ratio(text):
    letters = re.findall(
        r"[A-Za-z\u0600-\u06FF]",
        text
    )

    if not letters:
        return 0.0

    urdu_letters = re.findall(
        r"[\u0600-\u06FF]",
        text
    )

    return len(urdu_letters) / len(letters)


# ---------------------------------------------------------
# SENTENCE VALIDATION
# ---------------------------------------------------------

def is_valid_sentence(sentence):
    if not sentence:
        return False

    sentence = sentence.strip()

    # Avoid extremely tiny fragments
    words = sentence.split()

    if len(words) < 5:
        return False

    # Avoid extremely large broken blocks
    if len(sentence) > 1500:
        return False

    # Must contain enough Urdu characters
    if urdu_character_count(sentence) < 10:
        return False

    # Allow some English/technical terms,
    # but sentence should mainly be Urdu
    if urdu_ratio(sentence) < 0.40:
        return False

    return True


# ---------------------------------------------------------
# EXACT MATCH NORMALIZATION
# ---------------------------------------------------------

def normalize_for_exact(text):
    if not text:
        return ""

    text = html.unescape(text)

    # Unicode normalization
    text = unicodedata.normalize("NFKC", text)

    # Common Arabic → Urdu character variants
    text = text.replace("ي", "ی")
    text = text.replace("ى", "ی")
    text = text.replace("ك", "ک")

    # Normalize Urdu / Arabic digits
    text = text.translate(DIGIT_MAP)

    # Remove diacritics
    text = re.sub(
        r"[\u064B-\u065F\u0670]",
        "",
        text
    )

    # Remove tatweel
    text = text.replace("ـ", "")

    # Remove zero-width/directional characters
    text = re.sub(
        r"[\u200B-\u200F\u202A-\u202E\u2060\uFEFF]",
        "",
        text
    )

    # Treat punctuation differences as insignificant
    text = re.sub(
        r"""[۔،؛؟?!.,:;'"“”‘’()\[\]{}<>…\-–—/\\]""",
        " ",
        text
    )

    # Normalize spaces
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# ---------------------------------------------------------
# SHA-256 EXACT FINGERPRINT
# ---------------------------------------------------------

def create_sentence_hash(normalized_text):
    return hashlib.sha256(
        normalized_text.encode("utf-8")
    ).hexdigest()


# ---------------------------------------------------------
# COMPLETE DOCUMENT PROCESSING
# ---------------------------------------------------------

def process_document(
    text,
    url=None,
    source=None,
    timestamp=None,
    document_id=None
):
    sentences = split_urdu_sentences(text)

    results = []

    for sentence_number, sentence in enumerate(
        sentences,
        start=1
    ):

        if not is_valid_sentence(sentence):
            continue

        normalized = normalize_for_exact(sentence)

        if not normalized:
            continue

        sentence_hash = create_sentence_hash(
            normalized
        )

        results.append({
            "original_text": sentence,
            "normalized_text": normalized,
            "sentence_hash": sentence_hash,

            "document_id": document_id,
            "sentence_number": sentence_number,

            "source_url": url,
            "source_dataset": source,
            "timestamp": timestamp
        })

    return results


def count_words(text):
    """
    Count words after basic whitespace normalization.
    """

    if not text:
        return 0

    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        return 0

    return len(text.split())