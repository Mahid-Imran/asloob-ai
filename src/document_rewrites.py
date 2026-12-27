"""Opt-in report-driven sentence rewriting and private, approved DOCX exports."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import logging
import sqlite3

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
import uuid

from src.accounts import check_csrf, require_verified_user
from src import document_store, workspace_api, paraphraser
from src.docx_export import export_docx
from src import local_generation as generation
from src import document_inspection
from src.paraphrase_api import reserve_provider_requests, release_unstarted_requests, hourly_limit

logger = logging.getLogger(__name__)
ACTIVE = ('queued', 'running')


@contextmanager
def connection():
    workspace_api.STORE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(workspace_api.STORE / 'document_rewrites.sqlite3', timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS rewrites (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, user_id TEXT NOT NULL,
        created_at TEXT NOT NULL, status TEXT NOT NULL, manifest_hash TEXT NOT NULL,
        items TEXT NOT NULL, error TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS rewrites_owner ON rewrites(user_id,report_id,created_at)')
    db.execute('''CREATE TABLE IF NOT EXISTS inspections (
        report_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL,
        status TEXT NOT NULL, manifest_hash TEXT NOT NULL, recommendations TEXT NOT NULL,
        reviewed_sentences INTEGER NOT NULL, error TEXT, request_count INTEGER NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS inspection_reservations (
        report_id TEXT PRIMARY KEY, request_id TEXT NOT NULL, user_id TEXT NOT NULL,
        units INTEGER NOT NULL, started INTEGER NOT NULL DEFAULT 0)''')
    try:
        with db:
            yield db
    finally:
        db.close()


def ensure_deletable(report_id, user_id):
    with connection() as db:
        row = db.execute("SELECT id FROM rewrites WHERE report_id=? AND user_id=? AND status IN ('queued','running')",
                         (report_id, user_id)).fetchone()
        inspection = db.execute("SELECT report_id FROM inspections WHERE report_id=? AND user_id=? AND status IN ('queued','running')", (report_id, user_id)).fetchone()
    if row or inspection:
        raise HTTPException(409, 'Wait for document rewriting to finish before deleting this report.')


def delete_for_report(report_id, user_id):
    with connection() as db:
        db.execute('DELETE FROM rewrites WHERE report_id=? AND user_id=?', (report_id, user_id))
        db.execute('DELETE FROM inspections WHERE report_id=? AND user_id=?', (report_id, user_id))


def report_for_user(report_id, user_id):
    with workspace_api.connection() as db:
        row = db.execute('SELECT * FROM reports WHERE id=? AND user_id=?', (report_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(404, 'Report not found.')
    if row['status'] != 'completed' or not row['report']:
        raise HTTPException(409, 'Complete the plagiarism analysis before reviewing improvements.')
    return row, json.loads(row['report'])


def suggestions(report, recommendations):
    by_id = {item['sentence_id']: item for item in recommendations}
    output = []
    for index, result in enumerate(report.get('results', [])):
        kind = result.get('classification')
        recommendation = by_id.get(index)
        if recommendation is None:
            continue
        text = result['uploaded_sentence']
        reason = recommendation['reason']
        try:
            paraphraser.validate_input(text)
            eligible, limitation = True, None
        except ValueError as failure:
            eligible, limitation = False, str(failure)
        output.append({'sentence_id': index, 'text': text, 'page_number': result['page_number'],
                       'classification': kind, 'reason': reason, 'category': recommendation['category'], 'eligible': eligible, 'limitation': limitation,
                       'sources': result.get('sources', [])})
    return output


def public_job(row):
    items = json.loads(row['items'])
    accepted = automatic_replacements(items)
    finished = row['status'] not in ACTIVE
    return {key: row[key] for key in ('id', 'report_id', 'created_at', 'status', 'error')} | {
        'items': items, 'document_summary': {
            'suggested': len(items), 'updated': len(accepted),
            'retained': len(items) - len(accepted) if finished else sum(item['status'] in {'ready', 'failed', 'skipped'} and item['sentence_id'] not in accepted for item in items),
            'processed': sum(item['status'] in {'ready', 'failed', 'skipped'} for item in items)}}


def automatic_replacements(items):
    """A single approval never silently applies an uncertain alternative."""
    return {item['sentence_id']: candidate
            for item in items if item['status'] == 'ready' and item.get('result')
            for candidate in [next((value for value in item['result']['alternatives']
                                    if value['status'] == 'checks_passed' and not value.get('warnings')), None)]
            if candidate is not None}


def document_preview(manifest, recommendations, replacements=None):
    """Group adjacent recommended spans into passages, preserving all other source text."""
    by_id = {item['sentence_id']: item for item in recommendations}
    pages, parts = [], []
    replacements = replacements or {}
    for page in manifest['pages']:
        text = page['text']
        groups = []
        for span in sorted((s for s in manifest['sentences'] if s['page_number'] == page['page_number'] and s['sentence_id'] in by_id), key=lambda s: s['start']):
            if groups and not text[groups[-1][-1]['end']:span['start']].strip() and '\n\n' not in text[groups[-1][-1]['end']:span['start']]:
                groups[-1].append(span)
            else:
                groups.append([span])
        segments, cursor = [], 0
        for group in groups:
            start, end = group[0]['start'], group[-1]['end']
            segments.append({'text': text[cursor:start], 'highlighted': False})
            passage, position = '', start
            for span in group:
                passage += text[position:span['start']] + replacements.get(span['sentence_id'], text[span['start']:span['end']])
                position = span['end']
            passage += text[position:end]
            part_id = len(parts) + 1
            reasons = list(dict.fromkeys(by_id[s['sentence_id']]['reason'] for s in group))
            parts.append({'id': part_id, 'page_number': page['page_number'], 'reasons': reasons})
            segments.append({'text': passage, 'highlighted': True, 'part_id': part_id})
            cursor = end
        segments.append({'text': text[cursor:], 'highlighted': False})
        pages.append({'page_number': page['page_number'], 'segments': segments})
    return {'pages': pages, 'parts': parts}


class RewriteInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sentence_ids: list[int] = Field(default_factory=list, max_length=5)
    whole_document: bool = False


class ApprovedReplacement(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sentence_id: int = Field(ge=0)
    alternative_id: int = Field(ge=1, le=3)


class ExportInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    approved: bool = False
    replacements: list[ApprovedReplacement] = Field(min_length=1, max_length=200)


def register_document_rewrites(app, require_exact, require_semantic):
    router = APIRouter(prefix='/api/reports', tags=['document improvements'])

    def recover():
        with connection() as db:
            interrupted = db.execute("SELECT id,user_id,items FROM rewrites WHERE status IN ('queued','running')").fetchall()
            for job in interrupted:
                indexes = [index for index, item in enumerate(json.loads(job['items'])) if item['status'] == 'queued']
                release_unstarted_requests(job['user_id'], job['id'], indexes)
            db.execute("UPDATE rewrites SET status='interrupted',error=? WHERE status IN ('queued','running')",
                       ('Generation was interrupted. Completed suggestions remain available; unfinished sentences were not changed.',))
            db.execute("UPDATE inspections SET status='interrupted',error='Document review was interrupted. Start the review again; your original file is unchanged.' WHERE status IN ('queued','running')")
            for reservation in db.execute('SELECT * FROM inspection_reservations').fetchall():
                release_unstarted_requests(reservation['user_id'], reservation['request_id'],
                                           range(reservation['started'], reservation['units']))
            db.execute('DELETE FROM inspection_reservations')
            # Reconcile earlier failed runs too. Never release slots for calls
            # marked running/failed/ready, whose provider usage may be real.
            for job in db.execute("SELECT id,user_id,items FROM rewrites WHERE status NOT IN ('queued','running')").fetchall():
                indexes = [index for index, item in enumerate(json.loads(job['items'])) if item['status'] in {'queued', 'skipped'}]
                release_unstarted_requests(job['user_id'], job['id'], indexes)
    app.router.add_event_handler('startup', recover)

    def run(job_id):
        with workspace_api.LOCK:
            with connection() as db:
                row = db.execute('SELECT * FROM rewrites WHERE id=?', (job_id,)).fetchone()
                if row is None:
                    return
                items = json.loads(row['items'])
                db.execute("UPDATE rewrites SET status='running' WHERE id=?", (job_id,))
            failed = False
            for item in items:
                item['status'] = 'running'
                with connection() as db:
                    db.execute('UPDATE rewrites SET items=? WHERE id=?', (json.dumps(items, ensure_ascii=False), job_id))
                try:
                    item['result'] = paraphraser.paraphrase(item['text'], alternatives=2)
                    item['status'] = 'ready'
                except Exception as error:
                    item['status'] = 'failed'
                    item['error'] = str(error) if isinstance(error, generation.GenerationError) else 'This sentence could not be rewritten. It remains unchanged.'
                    logger.warning('Document rewrite failed: %s (%s)', job_id, type(error).__name__)
                    failed = True
                with connection() as db:
                    db.execute('UPDATE rewrites SET items=? WHERE id=?', (json.dumps(items, ensure_ascii=False), job_id))
                if failed:
                    break  # No automatic provider retries or further calls after failure.
            ready = any(item['status'] == 'ready' for item in items)
            unstarted = [index for index, item in enumerate(items) if item['status'] == 'queued']
            release_unstarted_requests(row['user_id'], job_id, unstarted)
            for item in items:
                if item['status'] == 'queued':
                    item['status'] = 'skipped'
                    item['error'] = 'Not attempted because an earlier sentence failed. The original text is unchanged.'
            status = ('partial' if ready else 'failed') if failed else 'completed'
            message = None
            if failed:
                message = ('Some sentences were not rewritten. You may use completed suggestions and keep the rest unchanged.' if ready else
                           'No replacements were generated. Your document is unchanged. Select the sentences again to start a new run when the service is available.')
            with connection() as db:
                db.execute('UPDATE rewrites SET status=?,items=?,error=? WHERE id=?',
                           (status, json.dumps(items, ensure_ascii=False), message, job_id))

    @router.get('/{report_id}/improvements')
    def review(report_id: str, user=Depends(require_verified_user)):
        with document_store.MUTATION_LOCK:
            row, report = report_for_user(report_id, user['id'])
            available = document_store.available(workspace_api.STORE, report_id)
            manifest, digest = document_store.load(workspace_api.STORE, report_id) if available else (None, None)
            with connection() as db:
                jobs = db.execute('SELECT * FROM rewrites WHERE report_id=? AND user_id=? ORDER BY created_at DESC LIMIT 10',
                                  (report_id, user['id'])).fetchall()
                inspection = document_inspection.get(report_id, db)
                if inspection and (digest is None or inspection['manifest_hash'] != document_inspection.cache_key(digest)):
                    inspection = None
                generated_ids = sorted({item['sentence_id']
                    for saved in db.execute('SELECT items FROM rewrites WHERE report_id=? AND user_id=?', (report_id, user['id']))
                    for item in json.loads(saved['items']) if item['status'] == 'ready'})
        try:
            generation.ensure_ready()
            configured = True
        except generation.GenerationError:
            configured = False
        recommendations = json.loads(inspection['recommendations']) if inspection and inspection['status'] == 'completed' else []
        return {'report_id': report_id, 'file_name': row['file_name'], 'document_available': available,
                'document': document_preview(manifest, recommendations) if manifest else None,
                'generation_configured': configured, 'requests_per_hour': hourly_limit(),
                'inspection': document_inspection.public(inspection),
                'generated_sentence_ids': generated_ids,
                'suggestions': suggestions(report, json.loads(inspection['recommendations'])) if inspection and inspection['status'] == 'completed' else [],
                'jobs': [public_job(job) for job in jobs],
                'notice': 'Suggestions are optional. Review quotations, citations and meaning before changing wording.',
                'export_notice': 'DOCX preserves extracted text with only approved replacements. PDF layout, images and non-text elements are not preserved.'}

    @router.post('/{report_id}/inspection', status_code=202)
    def inspect(report_id: str, request: Request, background: BackgroundTasks, user=Depends(require_verified_user)):
        check_csrf(request)
        report_for_user(report_id, user['id'])
        try:
            created = document_inspection.queue(report_id, user['id'])
        except generation.GenerationError as failure:
            raise HTTPException(503, str(failure)) from None
        if created:
            background.add_task(document_inspection.run, report_id)
        return {'report_id': report_id, 'queued': created}

    @router.post('/{report_id}/rewrites', status_code=202)
    def create(report_id: str, payload: RewriteInput, request: Request, background: BackgroundTasks,
               user=Depends(require_verified_user)):
        check_csrf(request)
        report_for_user(report_id, user['id'])
        if (payload.whole_document and payload.sentence_ids) or (not payload.whole_document and not payload.sentence_ids):
            raise HTTPException(422, 'Approve all recommended parts or provide a selection, not both.')
        if len(set(payload.sentence_ids)) != len(payload.sentence_ids):
            raise HTTPException(422, 'Select each sentence only once.')
        try:
            generation.ensure_ready()
            paraphraser.validate_model_files()
        except (generation.GenerationError, RuntimeError, ValueError):
            raise HTTPException(503, 'Generation is not ready. Ask the administrator to check Local Qwen3 and the meaning verifier.') from None
        require_exact()
        require_semantic()
        with document_store.MUTATION_LOCK:
            _row, report = report_for_user(report_id, user['id'])
            if not document_store.available(workspace_api.STORE, report_id):
                raise HTTPException(409, 'Upload and analyze this PDF again to enable an updated DOCX download.')
            _manifest, digest = document_store.load(workspace_api.STORE, report_id)
            with connection() as db:
                inspection = document_inspection.get(report_id, db)
            if not inspection or inspection['status'] != 'completed' or inspection['manifest_hash'] != document_inspection.cache_key(digest):
                raise HTTPException(409, 'Complete the Local Qwen3 document review before choosing sentences to rewrite.')
            choices = {item['sentence_id']: item for item in suggestions(report, json.loads(inspection['recommendations'])) if item['eligible']}
            selected_ids = sorted(choices) if payload.whole_document else payload.sentence_ids
            if not selected_ids:
                raise HTTPException(422, 'No recommended parts are eligible for rewriting. Your document is unchanged.')
            if any(index not in choices for index in selected_ids):
                raise HTTPException(422, 'One or more sentences are not eligible for this rewrite preview.')
            items = [{'sentence_id': index, 'text': choices[index]['text'], 'page_number': choices[index]['page_number'],
                      'status': 'queued', 'result': None, 'error': None} for index in selected_ids]
            job_id = uuid.uuid4().hex
            with connection() as db:
                db.execute('BEGIN IMMEDIATE')
                active = db.execute("SELECT user_id FROM rewrites WHERE status IN ('queued','running')").fetchall()
                if len(active) >= 4 or any(row['user_id'] == user['id'] for row in active):
                    raise HTTPException(429, 'Wait for the current document rewrite to finish before starting another.')
                reserve_provider_requests(user['id'], len(items), job_id)
                db.execute('INSERT INTO rewrites VALUES (?,?,?,?,?,?,?,?)',
                           (job_id, report_id, user['id'], datetime.now(timezone.utc).isoformat(), 'queued', digest,
                            json.dumps(items, ensure_ascii=False), None))
            background.add_task(run, job_id)
        return {'id': job_id, 'report_id': report_id, 'status': 'queued'}

    def owned_job(report_id, job_id, user_id):
        report_for_user(report_id, user_id)
        with connection() as db:
            row = db.execute('SELECT * FROM rewrites WHERE id=? AND report_id=? AND user_id=?',
                             (job_id, report_id, user_id)).fetchone()
        if row is None:
            raise HTTPException(404, 'Document rewrite not found.')
        return row

    @router.get('/{report_id}/rewrites/{job_id}')
    def detail(report_id: str, job_id: str, user=Depends(require_verified_user)):
        row = owned_job(report_id, job_id, user['id'])
        output = public_job(row)
        with document_store.MUTATION_LOCK:
            if document_store.available(workspace_api.STORE, report_id):
                manifest, digest = document_store.load(workspace_api.STORE, report_id)
                if digest == row['manifest_hash']:
                    items = json.loads(row['items'])
                    accepted = automatic_replacements(items)
                    recommendations = [{'sentence_id': item['sentence_id'], 'reason': 'Updated part'} for item in items if item['sentence_id'] in accepted]
                    output['document'] = document_preview(manifest, recommendations,
                        {key: value['text'] for key, value in accepted.items()})
        return output

    @router.post('/{report_id}/rewrites/{job_id}/document')
    def download_document(report_id: str, job_id: str, request: Request,
                          user=Depends(require_verified_user)):
        check_csrf(request)
        row = owned_job(report_id, job_id, user['id'])
        if row['status'] in ACTIVE:
            raise HTTPException(409, 'Wait for document rewriting to finish.')
        chosen = automatic_replacements(json.loads(row['items']))
        if not chosen:
            raise HTTPException(422, 'No replacements passed the automated checks. Your original document is unchanged.')
        payload = ExportInput(approved=True, replacements=[ApprovedReplacement(sentence_id=key, alternative_id=value['id']) for key, value in chosen.items()])
        return export(report_id, job_id, payload, request, user)

    @router.post('/{report_id}/rewrites/{job_id}/export')
    def export(report_id: str, job_id: str, payload: ExportInput, request: Request,
               user=Depends(require_verified_user)):
        check_csrf(request)
        if not payload.approved:
            raise HTTPException(422, 'Approve the selected replacements before downloading.')
        with document_store.MUTATION_LOCK:
            row = owned_job(report_id, job_id, user['id'])
            if row['status'] in ACTIVE:
                raise HTTPException(409, 'Wait for generation to finish before downloading.')
            if not document_store.available(workspace_api.STORE, report_id):
                raise HTTPException(409, 'The original source is unavailable. Upload and analyze the PDF again.')
            manifest, digest = document_store.load(workspace_api.STORE, report_id)
            if digest != row['manifest_hash']:
                raise HTTPException(409, 'The source changed after analysis. Upload and analyze it again.')
            items = {item['sentence_id']: item for item in json.loads(row['items']) if item['status'] == 'ready'}
            replacements = {}
            for selected in payload.replacements:
                item = items.get(selected.sentence_id)
                candidate = next((a for a in item['result']['alternatives'] if a['id'] == selected.alternative_id), None) if item else None
                if candidate is None or selected.sentence_id in replacements:
                    raise HTTPException(422, 'Choose one generated alternative for each selected sentence.')
                replacements[selected.sentence_id] = candidate['text']
            try:
                pages = document_store.apply_replacements(manifest, replacements)
                content = export_docx(pages)
            except ValueError:
                raise HTTPException(409, 'The source mapping could not be verified. Upload and analyze the PDF again.') from None
        return Response(content, media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        headers={'Content-Disposition': 'attachment; filename="asloob-updated.docx"', 'Cache-Control': 'no-store'})

    app.include_router(router)
