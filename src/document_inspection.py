"""Local Qwen3 document review, kept separate from user-approved rewriting."""
from datetime import datetime, timezone
import hashlib
import json
import logging
import uuid

from fastapi import HTTPException
from src import document_store, local_generation as generation, workspace_api
from src.paraphrase_api import reserve_provider_requests, release_unstarted_requests

logger = logging.getLogger(__name__)


def batches(report):
    sentences = [{'sentence_id': index, 'page_number': row['page_number'],
                  'text': row['uploaded_sentence'], 'similarity_classification': row.get('classification', 'original')}
                 for index, row in enumerate(report.get('results', []))]
    if not sentences or len(sentences) > 200 or sum(len(s['text']) for s in sentences) > 60000:
        raise HTTPException(422, 'Local Qwen3 review supports up to 200 analysed Urdu sentences and 60,000 characters. Split this document for writing review; its similarity report remains available.')
    groups, current, size = [], [], 0
    for sentence in sentences:
        length = len(json.dumps(sentence, ensure_ascii=False))
        if length > 3000:
            raise HTTPException(422, 'A sentence is too long for document review. Split the document into shorter sentences.')
        if current and (len(current) >= 6 or size + length > 3000):
            groups.append(current)
            current, size = [], 0
        current.append(sentence)
        size += length
    if current:
        groups.append(current)
    if len(groups) > 60:
        raise HTTPException(422, 'This document needs too many review requests. Split it into smaller documents.')
    return groups


def cache_key(digest):
    return hashlib.sha256((digest + ':local-qwen3-v1:' + generation.MODEL_REVISION).encode()).hexdigest()


def get(report_id, db):
    row = db.execute('SELECT * FROM inspections WHERE report_id=?', (report_id,)).fetchone()
    return dict(row) if row else None


def public(row):
    if not row:
        return {'status': 'not_started', 'error': None, 'reviewed_sentences': 0}
    return {key: row[key] for key in ('status', 'error', 'reviewed_sentences')}


def queue(report_id, user_id):
    from src.document_rewrites import connection, report_for_user
    with document_store.MUTATION_LOCK:
        _row, report = report_for_user(report_id, user_id)
        if not document_store.available(workspace_api.STORE, report_id):
            raise HTTPException(409, 'Upload and analyse the PDF again to enable Local Qwen3 review.')
        _manifest, digest = document_store.load(workspace_api.STORE, report_id)
        with connection() as db:
            existing = get(report_id, db)
            if existing and existing['manifest_hash'] == cache_key(digest) and existing['status'] in {'queued', 'running', 'completed'}:
                return False
            active = db.execute("SELECT user_id FROM inspections WHERE status IN ('queued','running')").fetchall()
            if len(active) >= 4 or any(row['user_id'] == user_id for row in active):
                raise HTTPException(429, 'Wait for your current document review to finish.')
            generation.ensure_ready()
            groups = batches(report)
            request_id = uuid.uuid4().hex
            reserve_provider_requests(user_id, len(groups), request_id)
            db.execute('INSERT OR REPLACE INTO inspection_reservations VALUES(?,?,?,?,0)',
                       (report_id, request_id, user_id, len(groups)))
            db.execute('INSERT OR REPLACE INTO inspections VALUES(?,?,?,?,?,?,?,?,?)',
                       (report_id, user_id, datetime.now(timezone.utc).isoformat(), 'queued', cache_key(digest), '[]', 0, None, len(groups)))
    return True


def run(report_id):
    from src.document_rewrites import connection, report_for_user
    with workspace_api.LOCK:
        with connection() as db:
            row = get(report_id, db)
            if not row or row['status'] != 'queued':
                return
            db.execute("UPDATE inspections SET status='running' WHERE report_id=?", (report_id,))
        try:
            _source, report = report_for_user(report_id, row['user_id'])
            groups = batches(report)
            recommendations = []
            reviewed = 0
            for index, group in enumerate(groups):
                with connection() as db:
                    db.execute('UPDATE inspection_reservations SET started=? WHERE report_id=?', (index + 1, report_id))
                recommendations.extend(generation.inspect_sentences(group))
                reviewed += len(group)
                with connection() as db:
                    db.execute('UPDATE inspections SET reviewed_sentences=? WHERE report_id=?', (reviewed, report_id))
            with connection() as db:
                db.execute("UPDATE inspections SET status='completed',recommendations=?,reviewed_sentences=?,error=NULL WHERE report_id=?",
                           (json.dumps(recommendations, ensure_ascii=False), len(report['results']), report_id))
        except Exception as failure:
            message = str(failure) if isinstance(failure, generation.GenerationError) else 'Document review could not finish. Your similarity report and original file are unchanged.'
            logger.warning('Document inspection failed: %s (%s)', report_id, type(failure).__name__)
            with connection() as db:
                db.execute("UPDATE inspections SET status='failed',recommendations='[]',error=? WHERE report_id=?", (message, report_id))
        finally:
            with connection() as db:
                reservation = db.execute('SELECT * FROM inspection_reservations WHERE report_id=?', (report_id,)).fetchone()
                if reservation:
                    release_unstarted_requests(reservation['user_id'], reservation['request_id'],
                                               range(reservation['started'], reservation['units']))
                    db.execute('DELETE FROM inspection_reservations WHERE report_id=?', (report_id,))


def after_analysis(report_id):
    """Called after similarity completes; provider failure cannot fail that report."""
    from src.document_rewrites import connection
    with workspace_api.connection() as db:
        row = db.execute('SELECT user_id,status FROM reports WHERE id=?', (report_id,)).fetchone()
    if not row or row['status'] != 'completed' or not document_store.available(workspace_api.STORE, report_id):
        return
    try:
        if queue(report_id, row['user_id']):
            run(report_id)
    except (HTTPException, generation.GenerationError) as failure:
        with connection() as db:
            if get(report_id, db):
                return
            _manifest, digest = document_store.load(workspace_api.STORE, report_id)
            message = failure.detail if isinstance(failure, HTTPException) else str(failure)
            db.execute('INSERT INTO inspections VALUES(?,?,?,?,?,?,?,?,?)',
                       (report_id, row['user_id'], datetime.now(timezone.utc).isoformat(), 'failed', cache_key(digest), '[]', 0, message, 0))
