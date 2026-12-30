"""Private source retention and occurrence-safe sentence mappings for PDF rewrites."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import threading

from src.pdf_extractor import extract_pdf_pages
from src.text_preprocessor import clean_document_text

MUTATION_LOCK = threading.RLock()
_ID = re.compile(r'^[0-9a-f]{32}$')


def directory(store, report_id):
    if not _ID.fullmatch(report_id):
        raise ValueError('Invalid report identifier.')
    return Path(store) / 'source_documents' / report_id


def shadow_text(text):
    """Map collapsed whitespace back to the full cleaned page, including line breaks."""
    flattened, positions = [], []
    for match in re.finditer(r'\s+|\S+', text):
        value = match.group()
        if value.isspace():
            flattened.append(' ')
            positions.append((match.start(), match.end()))
        else:
            for offset, character in enumerate(value):
                flattened.append(character)
                positions.append((match.start() + offset, match.start() + offset + 1))
    return ''.join(flattened), positions


def build_manifest(pages, results):
    cleaned = [{'page_number': p['page_number'], 'text': clean_document_text(p['text'])} for p in pages]
    by_page = {p['page_number']: p for p in cleaned}
    shadows = {number: shadow_text(p['text']) for number, p in by_page.items()}
    cursors, spans = {}, []
    for index, result in enumerate(results):
        number = result['page_number']
        sentence = result['uploaded_sentence']
        if number not in shadows or not sentence:
            raise ValueError('The analyzed sentence cannot be mapped to its source page.')
        flat, positions = shadows[number]
        start = flat.find(sentence, cursors.get(number, 0))
        if start < 0:
            raise ValueError('The analyzed sentence cannot be mapped safely to the source document.')
        end = start + len(sentence)
        cursors[number] = end
        spans.append({'sentence_id': index, 'page_number': number, 'start': positions[start][0],
                      'end': positions[end - 1][1], 'text': sentence})
    return {'version': 1, 'pages': cleaned, 'sentences': spans}


def persist(store, report_id, pdf_path, report):
    if not report.get('results'):
        return False
    manifest = build_manifest(extract_pdf_pages(pdf_path), report['results'])
    path = directory(store, report_id)
    path.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(pdf_path, path / 'original.pdf')
        temporary = path / 'manifest.tmp'
        temporary.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
        temporary.replace(path / 'manifest.json')
    except Exception:
        remove(store, report_id)
        raise
    return True


def available(store, report_id):
    try:
        path = directory(store, report_id)
        return (path / 'original.pdf').is_file() and (path / 'manifest.json').is_file()
    except ValueError:
        return False


def load(store, report_id):
    path = directory(store, report_id)
    raw = (path / 'manifest.json').read_bytes()
    manifest = json.loads(raw)
    if manifest.get('version') != 1:
        raise ValueError('Unsupported source mapping version.')
    return manifest, hashlib.sha256(raw).hexdigest()


def remove(store, report_id):
    try:
        path = directory(store, report_id)
    except ValueError:
        return
    # Only remove the known private files for this validated identifier.
    for name in ('original.pdf', 'manifest.json', 'manifest.tmp'):
        (path / name).unlink(missing_ok=True)
    if path.is_dir() and not any(path.iterdir()):
        path.rmdir()


def apply_replacements(manifest, replacements):
    spans = {item['sentence_id']: item for item in manifest['sentences']}
    grouped = {}
    for sentence_id, replacement in replacements.items():
        if sentence_id not in spans or not isinstance(replacement, str) or not replacement.strip():
            raise ValueError('Invalid sentence replacement.')
        span = spans[sentence_id]
        grouped.setdefault(span['page_number'], []).append((span, replacement))
    output = []
    for page in manifest['pages']:
        text = page['text']
        entries = sorted(grouped.get(page['page_number'], []), key=lambda pair: pair[0]['start'])
        for previous, current in zip(entries, entries[1:]):
            if previous[0]['end'] > current[0]['start']:
                raise ValueError('Source mappings overlap; the document cannot be safely updated.')
        for span, replacement in reversed(entries):
            actual, _positions = shadow_text(text[span['start']:span['end']])
            if actual != span['text']:
                raise ValueError('Source text changed after analysis. Upload and analyze the document again.')
            text = text[:span['start']] + replacement + text[span['end']:]
        output.append({'page_number': page['page_number'], 'text': text})
    return output
