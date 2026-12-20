"""Local workspace: durable reports and background document analysis."""
import json
import logging
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from src.report_scoring import exact_only_similarity
from src.accounts import check_csrf, finish_usage, reconcile_usage, require_verified_user, reserve_usage
from src import document_store

ROOT = Path(__file__).resolve().parents[1]
STORE = Path(os.getenv("ASLOOB_WORKSPACE", str(ROOT / "data" / "workspace")))
LOCK = threading.Lock()


@contextmanager
def connection():
    STORE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(STORE / "reports.sqlite3", timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, file_name TEXT, created_at TEXT, status TEXT, error TEXT, report TEXT)")
    if "user_id" not in {column[1] for column in db.execute("PRAGMA table_info(reports)")}:
        db.execute("ALTER TABLE reports ADD COLUMN user_id TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS reports_user_created ON reports(user_id, created_at DESC)")
    try:
        with db:
            yield db
    finally:
        db.close()


def register_workspace(app, validate_pdf, save_pdf, delete_pdf, require_exact, require_semantic, checker):
    router = APIRouter(prefix="/api")
    def recover_interrupted():
        # Run only at server startup, never merely because a test imports the app.
        with connection() as db:
            interrupted = db.execute("SELECT id FROM reports WHERE status IN ('queued','running')").fetchall()
            db.execute("UPDATE reports SET status='failed', error='The server restarted during analysis. Please upload this document again.' WHERE status IN ('queued','running')")
            completed_ids = [row["id"] for row in db.execute("SELECT id FROM reports WHERE status='completed'")]
        for row in interrupted:
            finish_usage(row["id"], succeeded=False)
        reconcile_usage(completed_ids)

    app.router.add_event_handler("startup", recover_interrupted)

    def analyze(job_id, path, coverage, semantic_coverage):
        with LOCK:
            try:
                with connection() as db:
                    db.execute("UPDATE reports SET status='running' WHERE id=?", (job_id,))
                report = exact_only_similarity(checker(str(path)))
                if not report.get("summary", {}).get("total_sentences"):
                    raise ValueError("No usable Urdu sentences were found. Upload a text-based Urdu PDF; scanned pages need OCR first.")
                try:
                    with document_store.MUTATION_LOCK:
                        document_store.persist(STORE, job_id, path, report)
                except Exception as failure:
                    logging.getLogger(__name__).warning('Document rewrite preparation failed: %s (%s)', job_id, type(failure).__name__)
                with connection() as db:
                    name = db.execute("SELECT file_name FROM reports WHERE id=?", (job_id,)).fetchone()[0]
                    report.update(file_name=name, mode="exact_plus_semantic", id=job_id)
                    report.update(
                        exact_database_collection=coverage.get("collection"),
                        exact_database_points=coverage.get("points", 0),
                        semantic_database_vectors=report.get("semantic_database_vectors", report["summary"].get("semantic_database_vectors", semantic_coverage.get("vector_count"))),
                        semantic_database_backend=report.get("semantic_database_backend", semantic_coverage.get("backend")),
                        semantic_database_collection=report.get("semantic_database_collection", semantic_coverage.get("collection")),
                        semantic_source_collection=report.get("semantic_source_collection", semantic_coverage.get("source_collection")),
                    )
                    db.execute("UPDATE reports SET status='completed', report=? WHERE id=?", (json.dumps(report, ensure_ascii=False), job_id))
                finish_usage(job_id, succeeded=True)
            except Exception as error:
                with connection() as db:
                    db.execute("UPDATE reports SET status='failed', error=? WHERE id=?", (str(error), job_id))
                finish_usage(job_id, succeeded=False)
            finally:
                delete_pdf(path)

    @router.get("/reports")
    def reports(user=Depends(require_verified_user)):
        with connection() as db:
            rows = db.execute("SELECT * FROM reports WHERE user_id=? ORDER BY created_at DESC LIMIT 200", (user["id"],)).fetchall()
        return {"reports": [{"id": r["id"], "file_name": r["file_name"], "created_at": r["created_at"], "status": r["status"], "error": r["error"], "summary": exact_only_similarity(json.loads(r["report"]))["summary"] if r["report"] else None} for r in rows]}

    @router.get("/reports/{report_id}")
    def get_report(report_id: str, user=Depends(require_verified_user)):
        with connection() as db:
            row = db.execute("SELECT * FROM reports WHERE id=? AND user_id=?", (report_id, user["id"])).fetchone()
        if row is None:
            raise HTTPException(404, "Report not found.")
        return {"id": row["id"], "file_name": row["file_name"], "created_at": row["created_at"], "status": row["status"], "error": row["error"], "report": exact_only_similarity(json.loads(row["report"])) if row["report"] else None,
                "document_available": document_store.available(STORE, row['id'])}

    @router.delete("/reports/{report_id}")
    def delete_report(report_id: str, request: Request, user=Depends(require_verified_user)):
        check_csrf(request)
        with document_store.MUTATION_LOCK:
            with connection() as db:
                row = db.execute("SELECT status FROM reports WHERE id=? AND user_id=?", (report_id, user["id"])).fetchone()
                if row is None:
                    raise HTTPException(404, "Report not found.")
                if row["status"] in ("queued", "running"):
                    raise HTTPException(409, "Wait for this analysis to finish before deleting it.")
                from src.document_rewrites import ensure_deletable, delete_for_report
                ensure_deletable(report_id, user['id'])
                db.execute("DELETE FROM reports WHERE id=? AND user_id=?", (report_id, user["id"]))
            delete_for_report(report_id, user['id'])
            document_store.remove(STORE, report_id)
        return {"deleted": True}

    @router.post("/analyses", status_code=202)
    async def create_analysis(request: Request, background: BackgroundTasks, file: UploadFile = File(...), user=Depends(require_verified_user)):
        check_csrf(request)
        validate_pdf(file)
        coverage = await run_in_threadpool(require_exact)
        semantic_coverage = await run_in_threadpool(require_semantic) or {}
        with connection() as db:
            count = db.execute("SELECT count(*) FROM reports WHERE status IN ('queued','running')").fetchone()[0]
            user_count = db.execute("SELECT count(*) FROM reports WHERE status IN ('queued','running') AND user_id=?", (user["id"],)).fetchone()[0]
        if count >= 5 or user_count >= 3:
            raise HTTPException(429, "The analysis queue is full. Wait for a report to finish, then try again.")
        path = await run_in_threadpool(save_pdf, file)
        job_id = uuid.uuid4().hex
        try:
            reserve_usage(user["id"], job_id, path.stat().st_size)
            with connection() as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT count(*) FROM reports WHERE status IN ('queued','running')").fetchone()[0] >= 5:
                    raise HTTPException(429, "The analysis queue is full. Wait for a report to finish, then try again.")
                if db.execute("SELECT count(*) FROM reports WHERE status IN ('queued','running') AND user_id=?", (user["id"],)).fetchone()[0] >= 3:
                    raise HTTPException(429, "You already have three documents in progress. Wait for one to finish.")
                db.execute("INSERT INTO reports (id,file_name,created_at,status,error,report,user_id) VALUES (?,?,?,?,?,?,?)", (job_id, file.filename, datetime.now(timezone.utc).isoformat(), "queued", None, None, user["id"]))
        except Exception:
            finish_usage(job_id, succeeded=False)
            delete_pdf(path)
            raise
        background.add_task(analyze, job_id, path, coverage, semantic_coverage)
        from src.document_inspection import after_analysis
        background.add_task(after_analysis, job_id)
        return JSONResponse({"id": job_id, "status": "queued"}, status_code=202)

    app.include_router(router)
