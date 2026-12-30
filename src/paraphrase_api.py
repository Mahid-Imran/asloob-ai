"""Authenticated, private background jobs for Urdu paraphrasing."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import sqlite3
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from src.accounts import check_csrf, require_verified_user
from src import local_generation as generation
from src import paraphraser
from src.workspace_api import LOCK

ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)


@contextmanager
def connection():
    directory = Path(os.getenv('ASLOOB_WORKSPACE', str(ROOT / 'data/workspace')))
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / 'paraphrases.sqlite3', timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS paraphrases (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL,
        status TEXT NOT NULL, request TEXT NOT NULL, result TEXT, error TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS paraphrases_owner ON paraphrases(user_id, created_at DESC)')
    db.execute('''CREATE TABLE IF NOT EXISTS paraphrase_requests (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS paraphrase_requests_owner ON paraphrase_requests(user_id, created_at)')
    try:
        with db:
            yield db
    finally:
        db.close()


class ParaphraseInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=paraphraser.MAX_CHARS)
    alternatives: int = Field(default=2, ge=1, le=3)
    protected_terms: list[str] = Field(default_factory=list, max_length=8)


def public_job(row):
    return {'id': row['id'], 'created_at': row['created_at'], 'status': row['status'],
            'input': json.loads(row['request']), 'result': json.loads(row['result']) if row['result'] else None,
            'error': row['error']}


def hourly_limit():
    try:
        return max(1, min(1000, int(os.getenv('ASLOOB_WRITING_REQUESTS_PER_HOUR', '300'))))
    except ValueError:
        return 300


def _reserve_units(db, user_id, units, request_id, now):
    db.execute('DELETE FROM paraphrase_requests WHERE created_at<?', ((now - timedelta(days=1)).isoformat(),))
    recent = db.execute('SELECT count(*) FROM paraphrase_requests WHERE user_id=? AND created_at>?',
                        (user_id, (now - timedelta(hours=1)).isoformat())).fetchone()[0]
    if recent + units > hourly_limit():
        raise HTTPException(429, f'Local writing assistance allows {hourly_limit()} review or rewrite requests per hour. Try later.')
    for index in range(units):
        db.execute('INSERT INTO paraphrase_requests VALUES (?,?,?)', (request_id + ':' + str(index), user_id, now.isoformat()))


def reserve_provider_requests(user_id, units, request_id):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        _reserve_units(db, user_id, units, request_id, datetime.now(timezone.utc))


def release_unstarted_requests(user_id, request_id, indexes):
    """Return only slots for sentence calls that were never started."""
    with connection() as db:
        db.executemany('DELETE FROM paraphrase_requests WHERE user_id=? AND id=?',
                       [(user_id, request_id + ':' + str(index)) for index in indexes])


def register_paraphrasing(app, require_exact, require_semantic):
    router = APIRouter(prefix='/api', tags=['paraphrasing'])

    def recover():
        with connection() as db:
            db.execute("UPDATE paraphrases SET status='failed',error=? WHERE status IN ('queued','running')",
                       ('The service restarted during generation. Please submit the text again.',))

    app.router.add_event_handler('startup', recover)

    def run(job_id):
        with LOCK:
            with connection() as db:
                row = db.execute('SELECT * FROM paraphrases WHERE id=?', (job_id,)).fetchone()
                if row is None:
                    return
                request = json.loads(row['request'])
                db.execute("UPDATE paraphrases SET status='running' WHERE id=?", (job_id,))
            try:
                result = paraphraser.paraphrase(**request)
                passed = any(a['status'] == 'checks_passed' for a in result['alternatives'])
                with connection() as db:
                    db.execute('UPDATE paraphrases SET status=?,result=? WHERE id=?',
                               ('completed' if passed else 'needs_review', json.dumps(result, ensure_ascii=False), job_id))
                logger.info('Paraphrase job completed: %s', job_id)
            except Exception as error:
                message = str(error) if isinstance(error, generation.GenerationError) else 'Paraphrasing could not finish. Please retry later.'
                with connection() as db:
                    db.execute("UPDATE paraphrases SET status='failed',error=? WHERE id=?", (message, job_id))
                # Never log user text, provider response bodies, or API credentials.
                logger.warning('Paraphrase job failed: %s (%s)', job_id, type(error).__name__)

    @router.get('/paraphrasing/config')
    def configuration(user=Depends(require_verified_user)):
        try:
            config = generation.ensure_ready()
            return {'configured': True, 'provider': 'Local Qwen3', 'model': config.model,
                    'max_words': paraphraser.MAX_WORDS, 'max_chars': paraphraser.MAX_CHARS,
                    'external_processing': False, 'requests_per_hour': hourly_limit()}
        except generation.GenerationError as error:
            return {'configured': False, 'provider': 'Local Qwen3', 'message': str(error),
                    'max_words': paraphraser.MAX_WORDS, 'max_chars': paraphraser.MAX_CHARS,
                    'external_processing': False, 'requests_per_hour': hourly_limit()}

    @router.post('/paraphrases', status_code=202)
    def create(payload: ParaphraseInput, request: Request, background: BackgroundTasks,
               user=Depends(require_verified_user)):
        check_csrf(request)
        try:
            text, terms = paraphraser.validate_input(payload.text, payload.protected_terms)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        try:
            generation.ensure_ready()
            paraphraser.validate_model_files()
        except (generation.GenerationError, RuntimeError, ValueError):
            raise HTTPException(503, 'Paraphrasing is not ready. Ask the administrator to check generation and meaning-verifier setup.') from None
        require_exact()
        require_semantic()
        job_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            active = db.execute("SELECT user_id FROM paraphrases WHERE status IN ('queued','running')").fetchall()
            if any(row['user_id'] == user['id'] for row in active):
                raise HTTPException(409, 'Your previous rewrite is still being processed.')
            if len(active) >= 4:
                raise HTTPException(429, 'The writing queue is full. Please try again shortly.')
            _reserve_units(db, user['id'], 1, job_id, now)
            db.execute('INSERT INTO paraphrases (id,user_id,created_at,status,request) VALUES (?,?,?,?,?)',
                       (job_id, user['id'], now.isoformat(), 'queued',
                        json.dumps({'text': text, 'alternatives': payload.alternatives, 'protected_terms': terms}, ensure_ascii=False)))
        background.add_task(run, job_id)
        return {'id': job_id, 'status': 'queued'}

    @router.get('/paraphrases')
    def history(user=Depends(require_verified_user)):
        with connection() as db:
            rows = db.execute('SELECT * FROM paraphrases WHERE user_id=? ORDER BY created_at DESC LIMIT 20',
                              (user['id'],)).fetchall()
        return {'jobs': [public_job(row) for row in rows]}

    @router.get('/paraphrases/{job_id}')
    def detail(job_id: str, user=Depends(require_verified_user)):
        with connection() as db:
            row = db.execute('SELECT * FROM paraphrases WHERE id=? AND user_id=?', (job_id, user['id'])).fetchone()
        if row is None:
            raise HTTPException(404, 'Rewrite not found.')
        return public_job(row)

    @router.delete('/paraphrases/{job_id}')
    def delete(job_id: str, request: Request, user=Depends(require_verified_user)):
        check_csrf(request)
        with connection() as db:
            row = db.execute('SELECT status FROM paraphrases WHERE id=? AND user_id=?', (job_id, user['id'])).fetchone()
            if row is None:
                raise HTTPException(404, 'Rewrite not found.')
            if row['status'] in {'queued', 'running'}:
                raise HTTPException(409, 'Wait for this rewrite to finish before deleting it.')
            db.execute('DELETE FROM paraphrases WHERE id=? AND user_id=?', (job_id, user['id']))
        return {'deleted': True}

    app.include_router(router)
