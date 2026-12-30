"""Opt-in local account + Mailpit integration check; creates real test accounts.

Run with the development API and Docker Mailpit already running. No credentials
or email tokens are printed. Pass --analysis to check a real PDF as well.
"""
import argparse
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", action="store_true")
    parser.add_argument("--pdf", default="test_pdfs/asloob_combined_web_test.pdf")
    parser.add_argument("--expect-verifier-engine", choices=['torch', 'onnx'])
    args = parser.parse_args()
    if args.expect_verifier_engine and not args.analysis:
        parser.error('--expect-verifier-engine requires --analysis')
    base = os.getenv("ASLOOB_URL", "http://127.0.0.1:8000").rstrip("/")
    mailbox = os.getenv("ASLOOB_MAILPIT_URL", "http://127.0.0.1:8025").rstrip("/")
    for url in (base, mailbox):
        assert urlparse(url).hostname in {"localhost", "127.0.0.1", "::1"}, "This script is only for a local development server."
    origin = {"Origin": base}
    inbox = httpx.Client(base_url=mailbox, timeout=15)

    def client():
        return httpx.Client(base_url=base, timeout=90, headers=origin)

    def csrf(c):
        response = c.get("/api/auth/csrf")
        assert response.status_code == 200
        c.headers["X-CSRF-Token"] = response.json()["csrf_token"]

    def call(c, path, data, expected=200, method="POST"):
        response = c.request(method, path, json=data)
        assert response.status_code == expected, f"{path}: expected {expected}, received {response.status_code}"
        result = response.json()
        if "csrf_token" in result:
            c.headers["X-CSRF-Token"] = result["csrf_token"]
        return result

    def email_token(address, purpose):
        subject = "Verify your Asloob email" if purpose == "verify-email" else "Reset your Asloob password"
        for _ in range(15):
            messages = inbox.get("/api/v1/messages", params={"limit": 100}).json()["messages"]
            for message in messages:
                if message["Subject"] != subject:
                    continue
                if not any(item["Address"].lower() == address for item in message.get("To", [])):
                    continue
                detail = inbox.get("/api/v1/message/" + message["ID"]).json()
                match = re.search(r"/#" + purpose + r"\?token=([A-Za-z0-9_-]+)", detail.get("Text", ""))
                if match:
                    return match.group(1)
            time.sleep(1)
        raise AssertionError("The expected development email did not arrive in Mailpit.")

    def signup(c, address, password):
        csrf(c)
        data = call(c, "/api/auth/signup", {"name": "Local integration test", "email": address, "password": password}, 201)
        assert not data["user"]["email_verified"] and data["verification_sent"]
        assert c.get("/api/reports").status_code == 403
        token = email_token(address, "verify-email")
        assert call(c, "/api/auth/verify-email", {"token": token})["verified"]
        call(c, "/api/auth/verify-email", {"token": token}, 400)
        assert c.get("/api/auth/me").json()["user"]["email_verified"]

    first, other = client(), client()
    assert first.get("/api/auth/config").json()["development"], "Refusing a production account server."
    assert first.get("/api/reports").status_code == 401
    page = first.get("/")
    assert page.status_code == 200
    assert 'id="root"' in page.text, "Expected the React application entry point."
    assets = re.findall(r'(?:src|href)="(/assets/[^" ]+\.(?:js|css))"', page.text)
    assert any(asset.endswith(".js") for asset in assets), "Expected compiled React JavaScript."
    for asset in assets:
        assert first.get(asset).status_code == 200, asset
    identifier = secrets.token_hex(6)
    address, second_address = f"asloob-qa-{identifier}@example.com", f"asloob-qa-other-{identifier}@example.com"
    password = secrets.token_urlsafe(24)
    signup(first, address, password)
    signup(other, second_address, secrets.token_urlsafe(24))
    print("PASS: signup, local SMTP delivery, one-use verification, and verified account gating.", flush=True)

    # A cookie alone cannot authorize a cross-site mutation.
    assert first.patch("/api/account/profile", json={"name": "Changed"}, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    call(first, "/api/account/profile", {"name": "Verified integration test"}, method="PATCH")
    assert first.get("/api/auth/me").json()["user"]["name"] == "Verified integration test"
    call(first, "/api/billing/checkout", {"plan_id": "pro"})
    billing = first.get("/api/billing").json()
    assert billing["plan"]["id"] == "free" and billing["pending_request"]["plan_id"] == "pro"
    assert billing["usage"]["used"] == 0 and not billing["payments_enabled"]
    print("PASS: profile update, CSRF protection, and persisted plan request without paid activation.", flush=True)

    if args.analysis:
        ready = None
        for attempt in range(120):
            response = first.get("/api/health")
            assert response.status_code == 200
            ready = response.json()
            if ready["ok"]:
                break
            if attempt % 6 == 0:
                print("Waiting for the full Qdrant collection and analysis service...", flush=True)
            time.sleep(5)
        assert ready and ready["ok"], "Analysis services are not ready."
        exact = ready["exact_database"]
        assert exact["collection"] == "asloob_exact_full" and exact["points"] >= 45_000_000
        analysis_started = time.perf_counter()
        with Path(args.pdf).open("rb") as document:
            upload = first.post("/api/analyses", files={"file": (Path(args.pdf).name, document, "application/pdf")})
        assert upload.status_code == 202, f"Analysis upload: HTTP {upload.status_code}"
        job_id = upload.json()["id"]
        assert other.get("/api/reports/" + job_id).status_code == 404
        assert other.delete("/api/reports/" + job_id).status_code == 404
        assert other.get("/api/reports").json()["reports"] == []
        for _ in range(180):
            job = first.get("/api/reports/" + job_id).json()
            if job["status"] in {"completed", "failed"}:
                break
            time.sleep(2)
        assert job["status"] == "completed", "The real PDF analysis did not complete."
        summary = job["report"]["summary"]
        analysis_seconds = round(time.perf_counter() - analysis_started, 2)
        if args.expect_verifier_engine:
            verification = summary.get('semantic_verifier', {})
            assert verification.get('engine') == args.expect_verifier_engine, 'The requested verifier engine was not used.'
            print(f"Verifier: {verification['engine']}; {verification.get('scored_candidates', 0)} unique candidates; "
                  f"{verification.get('reused_scores', 0)} reused scores; {verification.get('elapsed_seconds', 0)} seconds.", flush=True)
        assert summary["total_sentences"] > 0
        assert summary["similarity_basis"] == "exact_matches_only"
        assert summary["overall_plagiarism_percentage"] == summary["exact_plagiarism_percentage"]
        assert job["report"]["exact_database_points"] >= 45_000_000
        assert first.get("/api/billing").json()["usage"]["used"] == 1
        assert any(row["id"] == job_id for row in first.get("/api/reports").json()["reports"])
        print(f"PASS: real PDF, {exact['points']:,} Qdrant records, private saved report, quota accounting; exact {summary['exact_plagiarism_percentage']}%, separate semantic {summary['semantic_plagiarism_percentage']}%.", flush=True)
        print(f"Timing: {summary['total_words']} checked words, {analysis_seconds} seconds including submission and polling.", flush=True)

    call(first, "/api/auth/logout", {})
    assert first.get("/api/auth/me").status_code == 401
    csrf(first)
    call(first, "/api/auth/login", {"email": address, "password": password})
    another_session = client()
    csrf(another_session)
    call(another_session, "/api/auth/login", {"email": address, "password": password})
    call(first, "/api/auth/forgot-password", {"email": address})
    reset = email_token(address, "reset-password")
    new_password = secrets.token_urlsafe(24)
    call(first, "/api/auth/reset-password", {"token": reset, "password": new_password})
    assert another_session.get("/api/auth/me").status_code == 401
    csrf(first)
    call(first, "/api/auth/login", {"email": address, "password": password}, 401)
    call(first, "/api/auth/login", {"email": address, "password": new_password})
    assert first.get("/api/auth/me").json()["user"]["email_verified"]
    print("PASS: login/logout, emailed password reset, old password rejection, and session revocation.", flush=True)
    for connection in (first, other, inbox, another_session):
        connection.close()


if __name__ == "__main__":
    main()
