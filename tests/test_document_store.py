from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from src import document_store as store
from src.docx_export import export_docx

A = 'یہ ایک اہم اردو جملہ ہے۔'
B = 'یہ دوسری اصل عبارت محفوظ رہے گی۔'
REWRITE = 'یہ اردو کا ایک اہم جملہ ہے۔'


def result(text, page=1):
    return {'page_number': page, 'uploaded_sentence': text}


def test_duplicate_sentences_only_replace_selected_occurrence():
    pages = [{'page_number': 1, 'text': f'Title\n{A}\n{B}\n{A}\nEnglish note 2026'}]
    manifest = store.build_manifest(pages, [result(A), result(B), result(A)])
    updated = store.apply_replacements(manifest, {2: REWRITE})[0]['text']
    assert updated == f'Title\n{A}\n{B}\n{REWRITE}\nEnglish note 2026'
    assert manifest['pages'][0]['text'] == pages[0]['text']


def test_wrapped_sentence_maps_without_removing_surrounding_text():
    source = 'Header\nیہ ایک اہم\nاردو جملہ ہے۔\n' + B
    manifest = store.build_manifest([{'page_number': 1, 'text': source}], [result(A), result(B)])
    assert store.apply_replacements(manifest, {0: REWRITE})[0]['text'] == 'Header\n' + REWRITE + '\n' + B


def test_multi_page_unselected_text_and_pages_are_retained():
    pages = [{'page_number': 1, 'text': A}, {'page_number': 2, 'text': B + '\nUnanalysed English text.'}]
    manifest = store.build_manifest(pages, [result(A), result(B, 2)])
    output = store.apply_replacements(manifest, {0: REWRITE})
    assert output[0]['text'] == REWRITE
    assert output[1] == pages[1]


def test_unsafe_mapping_is_rejected_instead_of_guessing():
    with pytest.raises(ValueError, match='mapped'):
        store.build_manifest([{'page_number': 1, 'text': B}], [result(A)])
    manifest = store.build_manifest([{'page_number': 1, 'text': A}], [result(A)])
    manifest['pages'][0]['text'] = B
    with pytest.raises(ValueError, match='changed'):
        store.apply_replacements(manifest, {0: REWRITE})


def test_private_paths_reject_traversal_and_cleanup_is_scoped(tmp_path):
    with pytest.raises(ValueError):
        store.directory(tmp_path, '../outside')
    report_id = 'a' * 32
    directory = store.directory(tmp_path, report_id)
    directory.mkdir(parents=True)
    (directory / 'original.pdf').write_bytes(b'fixture')
    store.remove(tmp_path, report_id)
    assert not directory.exists()
    assert tmp_path.exists()


def test_docx_contains_unicode_text_and_rtl_properties_without_active_content():
    content = export_docx([{'page_number': 1, 'text': A + '\nEnglish <note> & text'},
                           {'page_number': 2, 'text': B}])
    with ZipFile(BytesIO(content)) as archive:
        assert set(archive.namelist()) == {'[Content_Types].xml', '_rels/.rels', 'word/document.xml'}
        root = ET.fromstring(archive.read('word/document.xml'))
    ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    texts = [node.text for node in root.findall('.//w:t', ns)]
    assert texts == [A, 'English <note> & text', B]
    assert len(root.findall('.//w:bidi', ns)) == 2
    assert len(root.findall('.//w:br', ns)) == 1
