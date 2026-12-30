"""Retrieval-augmented Urdu rewriting with explicit, reviewable local checks."""
from collections import Counter
import re
import time

from src import local_generation as generation
from src.database import find_by_hash, COLLECTION_NAME
from src.semantic_batch_search import search_semantic_batch
from src.semantic_checker import load_semantic_threshold
from src.semantic_verifier import score_pairs, validate_model_files, verifier_threshold
from src.text_preprocessor import clean_document_text, normalize_for_exact, create_sentence_hash, split_urdu_sentences, DIGIT_MAP

MAX_WORDS = 80
MAX_CHARS = 1000


def urdu_fraction(text):
    letters = [c for c in text if c.isalpha()]
    return sum('\u0600' <= c <= '\u06ff' for c in letters) / len(letters) if letters else 0


def validate_input(text, protected_terms=()):
    text = clean_document_text(text)
    if not text or len(text.split()) < 3 or urdu_fraction(text) < .6:
        raise ValueError('Enter at least three words of Urdu text.')
    if len(text) > MAX_CHARS or len(text.split()) > MAX_WORDS or len(split_urdu_sentences(text)) > 3:
        raise ValueError('Use up to 80 words and three sentences for this preview.')
    terms = list(dict.fromkeys(t.strip() for t in protected_terms if t.strip()))
    if len(terms) > 8 or any(len(t) > 40 or t not in text for t in terms):
        raise ValueError('Use up to eight protected terms, each present in the original text.')
    return text, terms


def number_tokens(text):
    return Counter(re.findall(r'\d+(?:[.,/:-]\d+)*', text.translate(DIGIT_MAP)))


def has_explicit_future(text):
    """Conservative cue only; this is not a complete Urdu tense classifier."""
    words = set(re.findall(r'[^\W\d_]+', text))
    return bool(words & {'گا', 'گی', 'گے', 'ہوگا', 'ہوگی', 'ہوںگے', 'ہوںگی',
                         'ہونگے', 'ہونگی', 'جائےگا', 'جائےگی', 'جائیںگے'})


def temporal_cues(text):
    return set(re.findall(r'[^\W\d_]+', text)) & {'دوران', 'تک', 'پہلے', 'بعد'}


def retrieve_context(text):
    search = search_semantic_batch([text], top_k=5)
    if len(search['reports']) != 1:
        raise RuntimeError('Reference retrieval returned an unexpected response.')
    context, seen = [], set()
    for match in search['reports'][0]['results']:
        original = match.get('text') or ''
        normalized = normalize_for_exact(original)
        if not normalized or normalized in seen or match['similarity_score'] < load_semantic_threshold():
            continue
        seen.add(normalized)
        context.append({'text': original[:450], 'source_url': match.get('source_url'),
                        'point_id': str(match.get('point_id', match.get('semantic_index', ''))),
                        'similarity_score': match['similarity_score']})
        if len(context) == 2:
            break
    return context, {'backend': search.get('backend'), 'collection': search.get('collection'),
                     'vector_count': search.get('searched_vectors'), 'context_count': len(context)}


def exact_references(text):
    sources = []
    for sentence in split_urdu_sentences(text):
        hashed = create_sentence_hash(normalize_for_exact(sentence))
        for point in find_by_hash(hashed, limit=2):
            payload = point.payload or {}
            candidates = payload.get('sources') if isinstance(payload.get('sources'), list) else []
            first = next((source for source in candidates if isinstance(source, dict)), {})
            sources.append({'text': payload.get('original_text') or payload.get('normalized_text'),
                            'source_url': payload.get('source_url') or first.get('url'), 'collection': COLLECTION_NAME})
    return sources[:6]


def paraphrase(text, alternatives=2, protected_terms=()):
    started = time.perf_counter()
    text, protected_terms = validate_input(text, protected_terms)
    generation.settings()
    validate_model_files()
    context, retrieval = retrieve_context(text)
    generated = generation.generate(text, [c['text'] for c in context], alternatives, protected_terms)
    distinct, seen = [], {normalize_for_exact(text)}
    for value in generated['alternatives'][:alternatives]:
        candidate = clean_document_text(value).replace('。', '۔')
        normalized = normalize_for_exact(candidate)
        if normalized in seen or urdu_fraction(candidate) < .6 or len(candidate.split()) > MAX_WORDS * 2:
            continue
        seen.add(normalized)
        distinct.append(candidate)
    if not distinct:
        raise generation.GenerationError('Local Qwen3 produced no distinct Urdu rewrites. Try a different passage.')
    evidence = score_pairs([(text, candidate) for candidate in distinct])
    if len(evidence) != len(distinct):
        raise RuntimeError('Meaning verification returned an unexpected response.')
    choices = []
    for index, (candidate, check) in enumerate(zip(distinct, evidence)):
        numeric_match = number_tokens(text) == number_tokens(candidate)
        future_cues_match = has_explicit_future(text) == has_explicit_future(candidate)
        time_cues_match = temporal_cues(text) == temporal_cues(candidate)
        missing_terms = [t for t in protected_terms if t not in candidate]
        references = exact_references(candidate)
        meaning_match = check['status'] == 'scored' and check.get('score') is not None and check['score'] >= verifier_threshold()
        warnings = []
        if not meaning_match:
            warnings.append('Equivalent meaning was not confirmed. Review the original and rewrite carefully.')
        if not numeric_match:
            warnings.append('Numbers or dates changed. Check the original facts before using this rewrite.')
        if not future_cues_match:
            warnings.append('Future-tense wording changed. Review whether the event time still matches the original.')
        if not time_cues_match:
            warnings.append('Time relationships changed. Review words such as during, until, before and after against the original.')
        if missing_terms:
            warnings.append('Some protected terms changed or disappeared.')
        if references:
            warnings.append('Some wording matches the reference corpus. Review the available sources.')
        choices.append({'id': index + 1, 'text': candidate, 'status': 'checks_passed' if not warnings else 'needs_review',
                        'meaning_check': check, 'digit_tokens_preserved': numeric_match, 'missing_terms': missing_terms,
                        'future_cues_preserved': future_cues_match,
                        'temporal_cues_preserved': time_cues_match,
                        'reference_matches': references, 'warnings': warnings})
    return {'original_text': text, 'alternatives': choices, 'requested_alternatives': alternatives,
            'provider': generated['provider'], 'model': generated['model'],
            'model_revision': generated.get('model_revision'), 'retrieval': retrieval,
            'reference_context': context, 'elapsed_seconds': round(time.perf_counter() - started, 2),
            'notice': 'Review meaning, names and facts before using a rewrite. Checks do not guarantee originality or factual accuracy.'}
