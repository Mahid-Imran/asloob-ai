"""Local workspace: durable reports and background document analysis."""
import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from src.report_scoring import exact_only_similarity

ROOT = Path(__file__).resolve().parents[1]
STORE = Path(os.getenv("ASLOOB_WORKSPACE", str(ROOT / "data" / "workspace")))
LOCK = threading.Lock()


@contextmanager
def connection():
    STORE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(STORE / "reports.sqlite3", timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, file_name TEXT, created_at TEXT, status TEXT, error TEXT, report TEXT)")
    try:
        with db:
            yield db
    finally:
        db.close()


def register_workspace(app, validate_pdf, save_pdf, delete_pdf, require_exact, require_semantic, checker):
    router = APIRouter(prefix="/api")
    # A stopped process cannot resume an in-memory background task.
    with connection() as db:
        db.execute("UPDATE reports SET status='failed', error='The server restarted during analysis. Please upload this document again.' WHERE status IN ('queued','running')")

    def analyze(job_id, path, coverage):
        with LOCK:
            try:
                with connection() as db:
                    db.execute("UPDATE reports SET status='running' WHERE id=?", (job_id,))
                report = exact_only_similarity(checker(str(path)))
                if not report.get("summary", {}).get("total_sentences"):
                    raise ValueError("No usable Urdu sentences were found. Upload a text-based Urdu PDF; scanned pages need OCR first.")
                with connection() as db:
                    name = db.execute("SELECT file_name FROM reports WHERE id=?", (job_id,)).fetchone()[0]
                    report.update(file_name=name, mode="exact_plus_semantic", id=job_id)
                    report.update(
                        exact_database_collection=coverage.get("collection"),
                        exact_database_points=coverage.get("points", 0),
                        semantic_database_vectors=report.get("semantic_database_vectors", report["summary"].get("semantic_database_vectors", 100000)),
                    )
                    db.execute("UPDATE reports SET status='completed', report=? WHERE id=?", (json.dumps(report, ensure_ascii=False), job_id))
            except Exception as error:
                with connection() as db:
                    db.execute("UPDATE reports SET status='failed', error=? WHERE id=?", (str(error), job_id))
            finally:
                delete_pdf(path)

    @router.get("/reports")
    def reports():
        with connection() as db:
            rows = db.execute("SELECT * FROM reports ORDER BY created_at DESC LIMIT 200").fetchall()
        return {"reports": [{"id": r["id"], "file_name": r["file_name"], "created_at": r["created_at"], "status": r["status"], "error": r["error"], "summary": exact_only_similarity(json.loads(r["report"]))["summary"] if r["report"] else None} for r in rows]}

    @router.get("/reports/{report_id}")
    def get_report(report_id: str):
        with connection() as db:
            row = db.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Report not found.")
        return {"id": row["id"], "file_name": row["file_name"], "created_at": row["created_at"], "status": row["status"], "error": row["error"], "report": exact_only_similarity(json.loads(row["report"])) if row["report"] else None}

    @router.post("/analyses", status_code=202)
    async def create_analysis(background: BackgroundTasks, file: UploadFile = File(...)):
        validate_pdf(file)
        coverage = await run_in_threadpool(require_exact)
        await run_in_threadpool(require_semantic)
        with connection() as db:
            count = db.execute("SELECT count(*) FROM reports WHERE status IN ('queued','running')").fetchone()[0]
        if count >= 5:
            raise HTTPException(429, "The analysis queue is full. Wait for a report to finish, then try again.")
        path = await run_in_threadpool(save_pdf, file)
        job_id = uuid.uuid4().hex
        try:
            with connection() as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT count(*) FROM reports WHERE status IN ('queued','running')").fetchone()[0] >= 5:
                    raise HTTPException(429, "The analysis queue is full. Wait for a report to finish, then try again.")
                db.execute("INSERT INTO reports VALUES (?,?,?,?,?,?)", (job_id, file.filename, datetime.now(timezone.utc).isoformat(), "queued", None, None))
        except Exception:
            delete_pdf(path)
            raise
        background.add_task(analyze, job_id, path, coverage)
        return JSONResponse({"id": job_id, "status": "queued"}, status_code=202)

    app.include_router(router)
