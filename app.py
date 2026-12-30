import uuid
import os
import numpy as np
from contextlib import contextmanager
from urllib.parse import urlparse
from fastapi.staticfiles import StaticFiles

from pathlib import Path

from fastapi import (
    FastAPI,
    Depends,
    File,
    Request,
    UploadFile,
    HTTPException
)

from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    FileResponse
)

from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from src.public_gateway import PCRelayMiddleware

from starlette.concurrency import run_in_threadpool

from src.database import check_qdrant_connection

from src.exact_checker import check_pdf_exact_plagiarism

from src.combined_checker import check_pdf_combined_plagiarism
from src.semantic_model import EMBEDDING_SIZE, MODEL_NAME, semantic_model_cached
from src.semantic_qdrant import get_semantic_status, read_expansion_progress, semantic_backend
from src.accounts import check_csrf, finish_usage, register_accounts, require_verified_user, reserve_usage


# =========================================================
# PATHS
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

UPLOAD_DIR = BASE_DIR / "uploads"

FRONTEND_DIR = BASE_DIR / "frontend" / "dist"
FRONTEND_ASSETS = FRONTEND_DIR / "assets"
COMBINED_HTML_FILE = FRONTEND_DIR / "index.html"
FRONTEND_BUILD_MESSAGE = (
    "The React frontend has not been built. Run npm.cmd --prefix frontend ci "
    "then npm.cmd --prefix frontend run build, and restart the API. "
    "On Linux/macOS use npm instead of npm.cmd."
)


SEMANTIC_DIR = BASE_DIR / "data" / "semantic"

SEMANTIC_VECTOR_FILE = (
    SEMANTIC_DIR
    / "semantic_vectors_100k.npy"
)

SEMANTIC_METADATA_FILE = (
    SEMANTIC_DIR
    / "semantic_sample_100k.jsonl"
)

SEMANTIC_THRESHOLD_FILE = (
    SEMANTIC_DIR
    / "semantic_threshold.json"
)


UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# SETTINGS
# =========================================================

UI_VERSION = "8.0-react"

MAX_FILE_SIZE = (4 if os.getenv('ASLOOB_PC_RELAY_KEY_FILE') else 25) * 1024 * 1024


# =========================================================
# APP
# =========================================================

app = FastAPI(
    title="Asloob",
    description=(
        "AI-based Urdu Exact and Semantic "
        "Plagiarism Detection System"
    ),
    version="5.0.0"
)
app.mount("/assets", StaticFiles(directory=str(FRONTEND_ASSETS), check_dir=False), name="assets")
register_accounts(app)


@app.middleware("http")
async def website_headers(request: Request, call_next):
    if request.url.path.startswith("/assets/") and not FRONTEND_ASSETS.is_dir():
        response = JSONResponse({"detail": FRONTEND_BUILD_MESSAGE}, status_code=503)
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


public_host = urlparse(os.getenv("ASLOOB_PUBLIC_URL", "http://127.0.0.1:8000")).hostname or "127.0.0.1"
allowed_hosts = [public_host] if os.getenv("ASLOOB_ENV", "development") == "production" else [public_host, "127.0.0.1", "localhost", "testserver"]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


@app.get("/api/live")
def live():
    return {"ok": True, "service": "asloob", "ui_version": UI_VERSION}


# =========================================================
# CORS
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8000",
        "http://localhost:8000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)
app.add_middleware(PCRelayMiddleware)


# =========================================================
# NO CACHE
# =========================================================

NO_CACHE_HEADERS = {
    "Cache-Control":
        "no-store, no-cache, must-revalidate, max-age=0",

    "Pragma":
        "no-cache",

    "Expires":
        "0",

    "X-Asloob-UI-Version":
        UI_VERSION
}


# =========================================================
# HTML LOADER
# =========================================================

def load_html(path: Path):

    if not path.exists():

        raise HTTPException(
            status_code=503,
            detail=FRONTEND_BUILD_MESSAGE
        )

    return path.read_text(
        encoding="utf-8"
    )


# =========================================================
# FINAL MAIN PAGE
# =========================================================
#
# IMPORTANT:
# http://127.0.0.1:8000
# serves the compiled React application
#
# =========================================================

@app.get(
    "/",
    response_class=HTMLResponse
)
def home():

    return HTMLResponse(
        content=load_html(
            COMBINED_HTML_FILE
        ),
        headers=NO_CACHE_HEADERS
    )


@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    icon = FRONTEND_DIR / "favicon.svg"
    if not icon.is_file():
        raise HTTPException(404, "Website icon not found.")
    return FileResponse(icon, media_type="image/svg+xml", headers=NO_CACHE_HEADERS)


# =========================================================
# SAME FINAL COMBINED PAGE
# =========================================================

@app.get(
    "/combined",
    response_class=HTMLResponse
)
def combined():

    return HTMLResponse(
        content=load_html(
            COMBINED_HTML_FILE
        ),
        headers=NO_CACHE_HEADERS
    )


# =========================================================
# OLD MODULE 1 PAGE
# =========================================================
#
# Only for testing old exact-only module:
#
# http://127.0.0.1:8000/legacy-exact
#
# =========================================================

@app.get(
    "/legacy-exact",
    response_class=HTMLResponse
)
def legacy_exact():
    return RedirectResponse("/#checker", status_code=307)


# =========================================================
# UI VERSION
# =========================================================

@app.get("/api/ui-version")
def ui_version():

    return JSONResponse(
        content={
            "ui_version":
                UI_VERSION,

            "mode":
                "exact_plus_semantic",

            "main_page":
                "/",

            "combined_endpoint":
                "/api/check-plagiarism"
        },
        headers=NO_CACHE_HEADERS
    )


# =========================================================
# HEALTH CHECK
# =========================================================

def semantic_database_status():
    """Describe the selected backend without loading all vectors or the model."""
    model_ready = semantic_model_cached()
    threshold_ready = SEMANTIC_THRESHOLD_FILE.exists()
    try:
        from src.semantic_verifier import verifier_status
        verification = verifier_status()
        backend = semantic_backend()
        if backend == "qdrant":
            result = dict(get_semantic_status())
            result.update(model_ready=model_ready, threshold_ready=threshold_ready, verification=verification)
            result["vectors_ready"] = result.get("vector_count", 0) > 0
            result["ok"] = bool(result.get("ok") and model_ready and threshold_ready)
            if not model_ready:
                result["message"] = "The multilingual E5 model is not cached. Run scripts/cache_model.py."
            elif not threshold_ready:
                result["message"] = "The semantic threshold configuration is missing."
            return result
        count = 0
        dimension = None
        message = "The local semantic index is ready."
        if SEMANTIC_VECTOR_FILE.exists():
            try:
                vectors = np.load(SEMANTIC_VECTOR_FILE, mmap_mode="r", allow_pickle=False)
                if vectors.ndim != 2 or vectors.shape[1] != EMBEDDING_SIZE:
                    raise ValueError("Semantic vector dimensions do not match the embedding model.")
                count, dimension = int(vectors.shape[0]), int(vectors.shape[1])
                del vectors
            except (OSError, ValueError) as failure:
                message = str(failure)
        else:
            message = "The local semantic vector file is missing."
        metadata_ready = SEMANTIC_METADATA_FILE.exists()
        ready = count > 0 and metadata_ready and threshold_ready and model_ready
        if not ready and count > 0:
            message = "The local semantic metadata, threshold, or model cache is unavailable."
        return {"ok": ready, "backend": "numpy", "collection": None,
                "source_collection": None, "model": MODEL_NAME, "dimension": dimension,
                "model_ready": model_ready, "vectors_ready": count > 0,
                "metadata_ready": metadata_ready, "threshold_ready": threshold_ready,
                "vector_count": count, "indexed_vectors": count,
                "expansion": read_expansion_progress(), "message": message, "verification": verification}
    except Exception as failure:
        return {"ok": False, "backend": os.getenv("ASLOOB_SEMANTIC_BACKEND", "numpy"),
                "model_ready": model_ready, "threshold_ready": threshold_ready,
                "vectors_ready": False, "metadata_ready": False, "vector_count": 0,
                "message": str(failure)}


@app.get("/api/health")
def health(user=Depends(require_verified_user)):
    try:
        qdrant = check_qdrant_connection()
    except Exception as error:
        qdrant = {"ok": False, "points": 0, "message": str(error)}
    semantic = semantic_database_status()
    overall_ready = bool(qdrant.get("ok") and semantic.get("ok"))
    response = {
        "ok": overall_ready, "mode": "exact_plus_semantic", "ui_version": UI_VERSION,
        "exact_database": {"ok": bool(qdrant.get("ok")), "collection": qdrant.get("collection"),
                           "points": qdrant.get("points", 0), "message": qdrant.get("message")},
        "semantic_database": semantic,
    }
    if not overall_ready:
        response["detail"] = "Analysis services are not ready. Review the service details below."
    return JSONResponse(content=response, status_code=200 if overall_ready else 503,
                        headers=NO_CACHE_HEADERS)


# =========================================================
# VALIDATE PDF
# =========================================================

def validate_pdf_file(
    file: UploadFile
):

    if not file.filename:

        raise HTTPException(
            status_code=400,
            detail="No PDF was selected."
        )


    if not file.filename.lower().endswith(
        ".pdf"
    ):

        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )


# =========================================================
# SAVE PDF
# =========================================================

def save_uploaded_pdf(
    file: UploadFile
):

    file_name = (
        f"{uuid.uuid4().hex}.pdf"
    )

    upload_path = (
        UPLOAD_DIR
        /
        file_name
    )


    try:
        size = 0
        with upload_path.open("wb") as buffer:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_FILE_SIZE:
                    raise HTTPException(400, f"PDF is too large. Maximum size is {MAX_FILE_SIZE // (1024 * 1024)} MB.")
                buffer.write(chunk)
    except Exception:
        upload_path.unlink(missing_ok=True)
        raise

    with upload_path.open("rb") as pdf_stream:
        valid_signature = pdf_stream.read(5) == b"%PDF-"
    if not valid_signature:
        upload_path.unlink(missing_ok=True)
        raise HTTPException(400, "The uploaded file is not a valid PDF.")
    return upload_path


# =========================================================
# DELETE TEMP FILE
# =========================================================

def delete_uploaded_pdf(
    upload_path
):

    try:

        if (
            upload_path
            and
            upload_path.exists()
        ):

            upload_path.unlink()

    except Exception:
        pass


# =========================================================
# REQUIRE QDRANT
# =========================================================

def require_exact_database():

    result = (
        check_qdrant_connection()
    )


    if not result.get(
        "ok",
        False
    ):

        raise HTTPException(
            status_code=503,
            detail=(
                "Exact plagiarism database "
                "is not ready. "
                +
                str(
                    result.get(
                        "message",
                        ""
                    )
                )
            )
        )


    return result


# =========================================================
# REQUIRE SEMANTIC FILES
# =========================================================

def require_semantic_database():
    status = semantic_database_status()
    if not status.get("ok"):
        raise HTTPException(503, "Semantic system is not ready: " + status.get("message", "Review System status."))
    return status


# =========================================================
# EXACT-ONLY API
# =========================================================
#
# Kept only for old Module 1 testing.
#
# combined.html NEVER calls this.
#
# =========================================================

@app.post("/api/check-exact")
async def check_exact(
    request: Request,
    file: UploadFile = File(...),
    user=Depends(require_verified_user),
):
    check_csrf(request)
    validate_pdf_file(file)

    qdrant = (
        require_exact_database()
    )

    upload_path = None


    try:

        upload_path = (
            save_uploaded_pdf(file)
        )


        with metered_legacy_analysis(user, upload_path):
            report = await run_in_threadpool(
                check_pdf_exact_plagiarism,
                str(upload_path)
            )
            if not report.get("summary", {}).get("total_sentences"):
                raise HTTPException(400, "No usable Urdu sentences were found. Upload a text-based Urdu PDF; scanned pages need OCR first.")


        report["file_name"] = (
            file.filename
        )

        report["database_points"] = (
            qdrant.get(
                "points",
                0
            )
        )

        report["mode"] = (
            "exact_only"
        )


        return JSONResponse(
            content=report,
            headers=NO_CACHE_HEADERS
        )


    except HTTPException:
        raise


    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=(
                "Exact checker error: "
                +
                str(error)
            )
        )


    finally:

        delete_uploaded_pdf(
            upload_path
        )


# =========================================================
# FINAL COMBINED API
# =========================================================

@app.post("/api/check-plagiarism")
async def check_plagiarism(
    request: Request,
    file: UploadFile = File(...),
    user=Depends(require_verified_user),
):
    check_csrf(request)
    validate_pdf_file(file)


    # Exact DB
    qdrant = (
        require_exact_database()
    )


    # Snapshot available coverage; completed reports preserve their own search count.
    semantic_coverage = require_semantic_database() or {}


    upload_path = None


    try:

        upload_path = (
            save_uploaded_pdf(file)
        )


        print()
        print("=" * 70)
        print(
            "WEB: EXACT + SEMANTIC CHECK"
        )
        print(
            "FILE:",
            file.filename
        )
        print("=" * 70)


        with metered_legacy_analysis(user, upload_path):
            report = await run_in_threadpool(
                check_pdf_combined_plagiarism,
                str(upload_path)
            )
            if not report.get("summary", {}).get("total_sentences"):
                raise HTTPException(400, "No usable Urdu sentences were found. Upload a text-based Urdu PDF; scanned pages need OCR first.")


        report["file_name"] = (
            file.filename
        )

        report["mode"] = (
            "exact_plus_semantic"
        )

        report["api_endpoint"] = (
            "/api/check-plagiarism"
        )

        report["ui_version"] = (
            UI_VERSION
        )

        report[
            "exact_database_points"
        ] = qdrant.get(
            "points",
            0
        )

        report.setdefault("semantic_database_vectors", report.get("summary", {}).get(
            "semantic_database_vectors", semantic_coverage.get("vector_count")))
        report.setdefault("semantic_database_backend", semantic_coverage.get("backend"))
        report.setdefault("semantic_database_collection", semantic_coverage.get("collection"))
        report.setdefault("semantic_source_collection", semantic_coverage.get("source_collection"))


        summary = report.get(
            "summary",
            {}
        )


        print()
        print("=" * 70)
        print("FINAL COMBINED RESULT")
        print("=" * 70)

        print(
            "Exact:",
            summary.get(
                "exact_plagiarism_percentage",
                0
            ),
            "%"
        )

        print(
            "Semantic:",
            summary.get(
                "semantic_plagiarism_percentage",
                0
            ),
            "%"
        )

        print(
            "Overall:",
            summary.get(
                "overall_plagiarism_percentage",
                0
            ),
            "%"
        )

        print(
            "Original:",
            summary.get(
                "original_percentage",
                0
            ),
            "%"
        )

        print("=" * 70)


        return JSONResponse(
            content=report,
            headers=NO_CACHE_HEADERS
        )


    except HTTPException:
        raise


    except Exception as error:

        print(
            "COMBINED ERROR:",
            str(error)
        )


        raise HTTPException(
            status_code=500,
            detail=(
                "Exact + Semantic checker error: "
                +
                str(error)
            )
        )


    finally:

        delete_uploaded_pdf(
            upload_path
        )


from src.workspace_api import register_workspace


@contextmanager
def metered_legacy_analysis(user, path):
    job_id = uuid.uuid4().hex
    reserve_usage(user["id"], job_id, path.stat().st_size)
    try:
        yield
    except Exception:
        finish_usage(job_id, succeeded=False)
        raise
    else:
        finish_usage(job_id, succeeded=True)

register_workspace(app, validate_pdf_file, save_uploaded_pdf, delete_uploaded_pdf, require_exact_database, require_semantic_database, check_pdf_combined_plagiarism)

from src.paraphrase_api import register_paraphrasing

register_paraphrasing(app, require_exact_database, require_semantic_database)

from src.document_rewrites import register_document_rewrites

register_document_rewrites(app, require_exact_database, require_semantic_database)
