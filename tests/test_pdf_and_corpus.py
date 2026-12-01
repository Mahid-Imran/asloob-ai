from pathlib import Path
from unittest.mock import Mock, MagicMock
import pytest
import pymupdf
from src import pdf_extractor, checkpoint, culturax_reader
import pyarrow as pa
import pyarrow.parquet as pq


def test_ut04_real_machine_readable_pdf(tmp_path):
    path = tmp_path / 'sample.pdf'
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), 'ASLOOB test fixture')
        doc.new_page()
        doc.save(path)
    pages = pdf_extractor.extract_pdf_pages(path)
    assert [page['page_number'] for page in pages] == [1, 2]
    assert pages[0]['text'].strip() == 'ASLOOB test fixture'
    assert pages[1]['text'].strip() == ''


def test_ut04_urdu_extraction_contract(monkeypatch, tmp_path):
    # Tests the extractor contract; actual Urdu font/rendering requires a real Urdu PDF fixture.
    path = tmp_path / 'urdu.pdf'
    path.touch()
    urdu = 'پاکستان میں تعلیم بہت اہم ہے۔'
    page = Mock()
    page.get_text.return_value = urdu
    doc = MagicMock()
    doc.__len__ = Mock(return_value=1)
    doc.__getitem__ = Mock(return_value=page)
    monkeypatch.setattr(pdf_extractor.pymupdf, 'open', lambda _: doc)
    assert pdf_extractor.extract_pdf_pages(path) == [{'page_number': 1, 'text': urdu}]
    page.get_text.assert_called_once_with('text', sort=False)
    doc.close.assert_called_once()


def test_ut04_missing_pdf(tmp_path):
    with pytest.raises(FileNotFoundError):
        pdf_extractor.extract_pdf_pages(tmp_path / 'missing.pdf')


def test_ut04_corrupt_pdf(tmp_path):
    path = tmp_path / 'bad.pdf'
    path.write_bytes(b'not a PDF')
    with pytest.raises((pymupdf.FileDataError, RuntimeError)):
        pdf_extractor.extract_pdf_pages(path)


def test_ut07_parquet_batches_and_resume(tmp_path):
    path = tmp_path / 'sample.parquet'
    table = pa.table({'text': ['اردو متن ایک', 'اردو متن دو', 'اردو متن تین'], 'timestamp': ['t1','t2','t3'], 'url': ['https://example.org/a', None, 'https://example.org/c'], 'source': ['fixture'] * 3})
    pq.write_table(table, path, row_group_size=1)
    info = culturax_reader.get_parquet_info(path)
    assert info['num_rows'] == 3
    assert info['num_row_groups'] == 3
    batches = list(culturax_reader.read_parquet_batches(path, batch_size=2))
    assert sum(len(frame) for _, frame in batches) == 3
    groups = list(culturax_reader.read_parquet_row_groups(path, start_row_group=1))
    assert [i for i, _, _ in groups] == [1, 2]
    assert groups[1][2].iloc[0]['url'] == 'https://example.org/c'
    assert list(culturax_reader.read_parquet_row_groups(path, start_row_group=3)) == []


def test_ut07_checkpoint_roundtrip(monkeypatch, tmp_path):
    target = tmp_path / 'checkpoint.json'
    monkeypatch.setattr(checkpoint, 'CHECKPOINT_PATH', target)
    state = checkpoint.load_checkpoint()
    assert state['file_index'] == 0 and state['next_row_group'] == 0
    state.update(file_index=2, next_row_group=7, points_inserted=123)
    checkpoint.save_checkpoint(state)
    restored = checkpoint.load_checkpoint()
    assert restored['file_index'] == 2
    assert restored['next_row_group'] == 7
    assert restored['points_inserted'] == 123
    assert restored['last_updated']
    assert not target.with_suffix('.tmp').exists()
