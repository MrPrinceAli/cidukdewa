"""CidukDewa FastAPI application: JSON API + server-rendered analyst UI.

MVP note: the PRD's suggested deployment splits Next.js (UI/CRUD) and a Python
inspection worker. Per the PRD's explicit MVP simplification rule, this build
uses one FastAPI service (option B) with server-rendered pages plus a JSON API,
and keeps browser inspection behind the same safety module used by a separable
worker. The worker separation and Postgres/Supabase migration are documented in
docs/implementation-plan.md.
"""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from . import auth
from .config import get_settings
from .db import connect, init_db, rows_to_dicts
from .schemas import (
    CandidateCreate,
    ImportRequest,
    RecordResultRequest,
    ReviewRequest,
    VerifyDecisionRequest,
)
from .services import (
    ai,
    ai_settings,
    ai_triage,
    clusters,
    dashboard,
    discovery,
    discovery_engine,
    discovery_settings,
    enrich,
    evidence,
    hunt_job,
    id_probe,
    inspection,
    jobs,
    ready,
    submissions,
    trustpositif,
    verify,
)
from .services.candidates import (
    IntakeError,
    add_candidate,
    candidate_bundle,
    get_candidate,
    list_candidates,
)
from .services.assessment import ai as assessment_ai
from .services.assessment import attestation as assessment_attestation
from .services.assessment import engine as assessment_engine
from .services.assessment import findings as assessment_findings
from .services.assessment import report as assessment_report
from .services.assessment import scope as assessment_scope
from .services.review import ReviewError, record_review

APP_DIR = Path(__file__).resolve().parent
settings = get_settings()

app = FastAPI(title="CidukDewa", version="0.1.0")
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    same_site="lax",
    https_only=settings.app_env == "production",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin, "http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


@app.on_event("startup")
def _startup() -> None:
    init_db()
    discovery_engine.start_scheduler()
    trustpositif.start_refresher()


def get_db():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


# --- Page auth helpers -----------------------------------------------------


def _page_user(request: Request) -> dict:
    user = auth.session_user(request)
    if not user:
        raise auth.NotAuthenticated()
    return user


@app.exception_handler(auth.NotAuthenticated)
def _not_authenticated_handler(request: Request, exc: auth.NotAuthenticated) -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)


def render(request: Request, template: str, **ctx) -> HTMLResponse:
    ctx.setdefault("user", auth.session_user(request))
    ctx.setdefault("active", "")
    ctx.setdefault("msg", request.query_params.get("msg"))
    ctx.setdefault("err", request.query_params.get("err"))
    return templates.TemplateResponse(request, template, ctx)


# --- Auth pages ------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> RedirectResponse:
    if auth.session_user(request):
        return RedirectResponse("/dashboard", status_code=303)
    return RedirectResponse("/login", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> Response:
    if auth.session_user(request):
        return RedirectResponse("/dashboard", status_code=303)
    return render(request, "login.html")


@app.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    conn=Depends(get_db),
):
    if not auth.verify_credentials(email, password):
        return RedirectResponse("/login?err=Kredensial+salah", status_code=303)
    auth.login_session(request, conn, email)
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/logout")
def logout(request: Request) -> RedirectResponse:
    auth.logout_session(request)
    return RedirectResponse("/login", status_code=303)


# --- Dashboard -------------------------------------------------------------


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, conn=Depends(get_db)) -> Response:
    user = _page_user(request)
    summary = dashboard.dashboard_summary(conn, user["workspace_id"])
    recent = list_candidates(conn, user["workspace_id"], limit=8)
    return render(request, "dashboard.html", active="dashboard", summary=summary, recent=recent)


# --- Discovery -------------------------------------------------------------


@app.get("/discovery", response_class=HTMLResponse)
def discovery_page(request: Request, conn=Depends(get_db)) -> Response:
    user = _page_user(request)
    sources = rows_to_dicts(
        conn.execute(
            "SELECT * FROM sources WHERE workspace_id IS NULL OR workspace_id = ? ORDER BY name",
            (user["workspace_id"],),
        ).fetchall()
    )
    runs = rows_to_dicts(
        conn.execute(
            "SELECT dr.*, s.name AS source_name FROM discovery_runs dr"
            " LEFT JOIN sources s ON s.id = dr.source_id WHERE dr.workspace_id = ?"
            " ORDER BY dr.started_at DESC LIMIT 20",
            (user["workspace_id"],),
        ).fetchall()
    )
    return render(request, "discovery.html", active="discovery", sources=sources, runs=runs)


@app.post("/discovery/add")
def discovery_add(
    request: Request,
    url: str = Form(...),
    source_id: str = Form(""),
    conn=Depends(get_db),
):
    user = _page_user(request)
    try:
        cand = add_candidate(
            conn, user["workspace_id"], user["user_id"], url, source_id=source_id or None
        )
    except IntakeError as exc:
        return RedirectResponse(f"/discovery?err={_q(str(exc))}", status_code=303)
    return RedirectResponse(f"/candidates/{cand['id']}?msg=Kandidat+diterima", status_code=303)


@app.post("/discovery/import")
def discovery_import(
    request: Request,
    csv_text: str = Form(""),
    source_id: str = Form(""),
    conn=Depends(get_db),
):
    user = _page_user(request)
    result = discovery.import_urls(
        conn, user["workspace_id"], user["user_id"], [], source_id or None, csv_text or None
    )
    msg = f"Import selesai: {result['accepted']} diterima, {len(result['rejected'])} ditolak, {result['duplicates']} duplikat"
    return RedirectResponse(f"/discovery?msg={_q(msg)}", status_code=303)


# --- Candidates ------------------------------------------------------------


@app.get("/candidates", response_class=HTMLResponse)
def candidates_page(
    request: Request,
    status: str = "",
    category: str = "",
    q: str = "",
    conn=Depends(get_db),
) -> Response:
    user = _page_user(request)
    items = list_candidates(
        conn,
        user["workspace_id"],
        status=status or None,
        category=category or None,
        search=q or None,
    )
    lifecycle = [
        "DISCOVERED", "QUEUED_FOR_INSPECTION", "INSPECTED", "AI_ANALYZED", "NEEDS_REVIEW",
        "HUMAN_APPROVED", "READY_TO_SUBMIT", "SUBMITTED", "REJECTED_BY_REVIEW", "BENIGN",
        "INSUFFICIENT_EVIDENCE", "UNREACHABLE", "UNSAFE_TO_INSPECT", "INVALID_CONTEST_URL",
        "INTERNAL_DUPLICATE", "ARCHIVED",
    ]
    from .schemas import Category

    categories = [c.value for c in Category]
    return render(
        request, "candidates.html", active="candidates", items=items,
        status=status, category=category, q=q, lifecycle=lifecycle, categories=categories,
    )


@app.get("/candidates/{candidate_id}", response_class=HTMLResponse)
def candidate_detail_page(request: Request, candidate_id: str, conn=Depends(get_db)) -> Response:
    user = _page_user(request)
    bundle = candidate_bundle(conn, user["workspace_id"], candidate_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    ai_status = ai.effective_ai_status(conn, user["workspace_id"])
    ai_enabled = bool(ai_status.get("enabled") and ai_status.get("has_api_key"))
    latest_ai = None
    if bundle["classifications"]:
        try:
            latest_ai = json.loads(bundle["classifications"][0]["result"])
        except Exception:
            latest_ai = None
    return render(
        request, "candidate_detail.html", active="candidates", bundle=bundle,
        ai_enabled=ai_enabled, model=ai_status.get("model"), latest_ai=latest_ai,
    )


@app.post("/candidates/{candidate_id}/inspect")
def candidate_inspect(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = _page_user(request)
    job_id = jobs.enqueue(conn, user["workspace_id"], "inspection", {"candidate_id": candidate_id})
    jobs.mark_running(conn, job_id)
    try:
        result = inspection.inspect_candidate(conn, user["workspace_id"], candidate_id)
    except Exception as exc:  # noqa: BLE001
        jobs.mark_finished(conn, job_id, False, str(exc))
        return RedirectResponse(f"/candidates/{candidate_id}?err={_q(str(exc))}", status_code=303)
    jobs.mark_finished(conn, job_id, True)
    msg = f"Inspeksi: {result['status']}"
    if result.get("reason"):
        msg += f" - {result['reason']}"
    return RedirectResponse(f"/candidates/{candidate_id}?msg={_q(msg)}", status_code=303)


@app.post("/candidates/{candidate_id}/analyze")
def candidate_analyze(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = _page_user(request)
    job_id = jobs.enqueue(conn, user["workspace_id"], "ai_analysis", {"candidate_id": candidate_id})
    jobs.mark_running(conn, job_id)
    result = ai.analyze_candidate(conn, user["workspace_id"], candidate_id)
    ok = result.get("status") == "ok"
    jobs.mark_finished(conn, job_id, ok, None if ok else result.get("message"))
    msg = result.get("message") or f"Analisis AI: {result.get('status')}"
    return RedirectResponse(f"/candidates/{candidate_id}?msg={_q(msg)}", status_code=303)


@app.post("/candidates/{candidate_id}/review")
def candidate_review(
    request: Request,
    candidate_id: str,
    decision: str = Form(...),
    reason: str = Form(...),
    conn=Depends(get_db),
):
    user = _page_user(request)
    try:
        record_review(conn, user["workspace_id"], candidate_id, user["user_id"], decision, reason)
    except ReviewError as exc:
        return RedirectResponse(f"/candidates/{candidate_id}?err={_q(str(exc))}", status_code=303)
    return RedirectResponse(f"/candidates/{candidate_id}?msg=Review+tersimpan", status_code=303)


@app.post("/candidates/{candidate_id}/prepare")
def candidate_prepare(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = _page_user(request)
    try:
        result = submissions.prepare_submission(
            conn, user["workspace_id"], candidate_id, user["user_id"]
        )
    except submissions.SubmissionError as exc:
        return RedirectResponse(f"/candidates/{candidate_id}?err={_q(str(exc))}", status_code=303)
    if result["status"] == "internal_duplicate":
        return RedirectResponse(f"/candidates/{candidate_id}?err={_q(result['message'])}", status_code=303)
    return RedirectResponse("/submissions?msg=Ditambahkan+ke+antrean+submit", status_code=303)


# --- Review workspace ------------------------------------------------------


@app.get("/review", response_class=HTMLResponse)
def review_page(request: Request, conn=Depends(get_db)) -> Response:
    user = _page_user(request)
    items = list_candidates(conn, user["workspace_id"], status="NEEDS_REVIEW")
    return render(request, "review.html", active="review", items=items)


# --- Submissions -----------------------------------------------------------


@app.get("/submissions", response_class=HTMLResponse)
def submissions_page(request: Request, conn=Depends(get_db)) -> Response:
    user = _page_user(request)
    queue = submissions.list_queue(conn, user["workspace_id"])
    summary = dashboard.dashboard_summary(conn, user["workspace_id"])
    return render(request, "submissions.html", active="submissions", queue=queue, summary=summary)


@app.post("/submissions/{submission_id}/result")
def submission_result(
    request: Request,
    submission_id: str,
    organizer_status: str = Form(...),
    organizer_reference: str = Form(""),
    organizer_reason: str = Form(""),
    conn=Depends(get_db),
):
    user = _page_user(request)
    try:
        submissions.record_result(
            conn, user["workspace_id"], submission_id, user["user_id"],
            organizer_status, organizer_reference or None, organizer_reason or None, True,
        )
    except submissions.SubmissionError as exc:
        return RedirectResponse(f"/submissions?err={_q(str(exc))}", status_code=303)
    return RedirectResponse("/submissions?msg=Status+organizer+tersimpan", status_code=303)


# --- Settings --------------------------------------------------------------


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, conn=Depends(get_db)) -> Response:
    user = _page_user(request)
    sources = rows_to_dicts(
        conn.execute(
            "SELECT * FROM sources WHERE workspace_id IS NULL OR workspace_id = ? ORDER BY name",
            (user["workspace_id"],),
        ).fetchall()
    )
    ai_status = ai.effective_ai_status(conn, user["workspace_id"])
    return render(
        request, "settings.html", active="settings", sources=sources,
        ai_enabled=bool(ai_status.get("enabled") and ai_status.get("has_api_key")),
        model=ai_status.get("model"), provider=ai_status.get("provider"),
        app_env=settings.app_env,
    )


# --- Evidence file access (authenticated) ----------------------------------


@app.get("/evidence/{evidence_id}")
def evidence_file(request: Request, evidence_id: str, conn=Depends(get_db)):
    user = _page_user(request)
    row = conn.execute(
        """SELECT e.* FROM evidence e JOIN candidates c ON c.id = e.candidate_id
           WHERE e.id = ? AND c.workspace_id = ?""",
        (evidence_id, user["workspace_id"]),
    ).fetchone()
    if not row or not row["storage_path"]:
        raise HTTPException(status_code=404, detail="Evidence tidak ditemukan")
    path = evidence.resolve_private_path(row["storage_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Berkas evidence hilang")
    return FileResponse(str(path), media_type=row["mime_type"] or "application/octet-stream")


# ===========================================================================
# JSON API v1
# ===========================================================================

api = FastAPI(title="CidukDewa API", version="0.1.0")
# Mount the API app under /api (kept separate so it can be reused by the worker).
app.mount("/api", api)


@api.get("/v1/health")
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


# --- JSON auth (used by the Next.js frontend) ------------------------------


@api.post("/v1/auth/login")
def api_login(request: Request, payload: dict, conn=Depends(get_db)):
    email = str(payload.get("email", ""))
    password = str(payload.get("password", ""))
    if not auth.verify_credentials(email, password):
        raise HTTPException(status_code=401, detail="Kredensial salah")
    auth.login_session(request, conn, email)
    user = auth.session_user(request)
    return {"user": user}


@api.post("/v1/auth/logout")
def api_logout(request: Request):
    auth.logout_session(request)
    return {"status": "logged_out"}


@api.get("/v1/me")
def api_me(request: Request):
    user = auth.session_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Belum login")
    return {"user": user}


# --- AI provider settings (token never returned) ---------------------------


@api.get("/v1/settings/ai")
def api_get_ai_settings(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return ai_settings.masked_status(conn, user["workspace_id"])


@api.get("/v1/discovery/status")
def api_discovery_status(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    cfg = discovery_settings.masked_status(conn, user["workspace_id"])
    return {
        "settings": cfg,
        "adapters": discovery_engine.adapter_status(cfg),
        "runs": discovery_engine.list_runs(conn, user["workspace_id"], 10),
    }


@api.put("/v1/settings/discovery")
def api_put_discovery_settings(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    adapters = payload.get("adapters")
    if not isinstance(adapters, list):
        adapters = discovery_settings.DEFAULT_ADAPTERS
    discovery_settings.save_discovery_settings(
        conn,
        user["workspace_id"],
        enabled=bool(payload.get("enabled", True)),
        adapters=[str(a) for a in adapters],
        queries=str(payload.get("queries", "")),
        tlds=str(payload.get("tlds", "")),
        seed_urls=str(payload.get("seed_urls", "")),
        auto_inspect=bool(payload.get("auto_inspect", True)),
        interval_minutes=_int(payload.get("interval_minutes"), 0),
        search_provider=str(payload.get("search_provider", "serpapi")),
        search_engine_id=str(payload.get("search_engine_id", "")),
        api_key=str(payload.get("api_key")) if payload.get("api_key") else None,
        urlhaus_api_key=str(payload.get("urlhaus_api_key")) if payload.get("urlhaus_api_key") else None,
    )
    cfg = discovery_settings.masked_status(conn, user["workspace_id"])
    return {"settings": cfg, "adapters": discovery_engine.adapter_status(cfg)}


@api.post("/v1/discovery/scan")
def api_discovery_scan(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    keys = [
        "adapters", "queries", "tlds", "seed_urls", "search_provider",
        "search_engine_id", "api_key", "urlhaus_api_key", "max_items",
        "auto_inspect", "keywords",
    ]
    overrides = {k: payload.get(k) for k in keys if payload.get(k) is not None}
    return discovery_engine.run_scan(
        conn, user["workspace_id"], user["user_id"], overrides, trigger="manual"
    )


@api.get("/v1/discovery/runs")
def api_discovery_runs(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return {"runs": discovery_engine.list_runs(conn, user["workspace_id"], 25)}


@api.put("/v1/settings/ai")
def api_put_ai_settings(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    base_url = str(payload.get("base_url", "")).strip()
    model = str(payload.get("model", "")).strip()
    provider = str(payload.get("provider", "openai-compatible")).strip() or "openai-compatible"
    api_key = payload.get("api_key")
    enabled = bool(payload.get("enabled", True))
    if enabled and (not base_url or not model):
        raise HTTPException(status_code=422, detail="base_url dan model wajib diisi")
    try:
        ai_settings.save_workspace_ai_settings(
            conn,
            user["workspace_id"],
            provider=provider,
            base_url=base_url,
            model=model,
            api_key=str(api_key) if api_key else None,
            enabled=enabled,
        )
    except ai_settings.AISettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ai_settings.masked_status(conn, user["workspace_id"])


# --- Authorized assessment: scope-gated, non-destructive -------------------
#
# Every outbound request is authorized by assessment_scope against an active
# engagement (authorization reference + validity window + host allowlist). The
# check set is read-only; see services/assessment for the contract.


@api.get("/v1/assessment/checks")
def api_assessment_checks(request: Request):
    auth.require_api_user(request)
    return {
        "checks": assessment_engine.available_checks(),
        "workflows": assessment_engine.available_workflows(),
    }


@api.get("/v1/assessment/engagements")
def api_assessment_engagements(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return {"engagements": assessment_scope.list_engagements(conn, user["workspace_id"])}


@api.post("/v1/assessment/engagements")
def api_assessment_create_engagement(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    if payload.get("attestation") is not True:
        raise HTTPException(
            status_code=422,
            detail="Atestasi otorisasi wajib: konfirmasikan bahwa pengujian tercakup izin tertulis.",
        )
    try:
        engagement = assessment_scope.create_engagement(
            conn, user["workspace_id"], user["user_id"], payload
        )
    except assessment_scope.ScopeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"engagement": engagement}


@api.get("/v1/assessment/attestation")
def api_assessment_get_attestation(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return {"attestation": assessment_attestation.get(conn, user["workspace_id"])}


@api.post("/v1/assessment/attestation")
def api_assessment_save_attestation(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        record = assessment_attestation.save(
            conn,
            user["workspace_id"],
            user["user_id"],
            authorization_ref=str(payload.get("authorization_ref", "")),
            authorized_by=str(payload.get("authorized_by", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"attestation": record}


@api.post("/v1/assessment/engagements/{engagement_id}/revoke")
def api_assessment_revoke_engagement(
    request: Request, engagement_id: str, conn=Depends(get_db)
):
    user = auth.require_api_user(request)
    engagement = assessment_scope.revoke_engagement(
        conn, user["workspace_id"], engagement_id, user["user_id"]
    )
    if not engagement:
        raise HTTPException(status_code=404, detail="Engagement tidak ditemukan")
    return {"engagement": engagement}


@api.post("/v1/assessment/quick-scan")
def api_assessment_quick_scan(request: Request, payload: dict, conn=Depends(get_db)):
    """One-step flow used by the Exploit page: pick a URL, start.

    The operator records the authorization attestation once per workspace; after
    that, scans carry no authorization block. Until then, the first quick-scan
    accepts the attestation fields and stores them.
    """
    user = auth.require_api_user(request)
    target = str(payload.get("target_url", "")).strip()
    if not target:
        raise HTTPException(status_code=422, detail="Target URL wajib diisi")
    selected = payload.get("checks")
    if not isinstance(selected, list):
        selected = None
    attestation = assessment_attestation.get(conn, user["workspace_id"])
    try:
        host = assessment_scope.normalize_host(target)
        if attestation is None:
            if payload.get("attestation") is not True:
                raise HTTPException(
                    status_code=422,
                    detail="Atestasi sekali diperlukan: isi referensi otorisasi lalu konfirmasi.",
                )
            attestation = assessment_attestation.save(
                conn,
                user["workspace_id"],
                user["user_id"],
                authorization_ref=str(payload.get("authorization_ref", "")),
                authorized_by=str(payload.get("authorized_by", "")),
            )
        engagement = assessment_scope.active_engagement(conn, user["workspace_id"], host)
        if engagement is None:
            engagement = assessment_scope.create_engagement(
                conn,
                user["workspace_id"],
                user["user_id"],
                {
                    "name": str(payload.get("name") or f"Assessment {host}"),
                    "organization": "",
                    "authorization_ref": attestation["authorization_ref"],
                    "authorized_by": attestation["attested_by"],
                    "scope_note": "Auto-created by quick scan",
                    "targets": [host],
                },
            )
        scan = assessment_engine.start_scan(
            conn,
            user["workspace_id"],
            user["user_id"],
            engagement_id=engagement["id"],
            target_url=target,
            selected_checks=[str(item) for item in selected] if selected else None,
        )
    except assessment_scope.ScopeViolation as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except assessment_scope.ScopeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except assessment_engine.ScanError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"scan": scan, "engagement": engagement}


@api.post("/v1/assessment/scans")
def api_assessment_start_scan(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    selected = payload.get("checks")
    if not isinstance(selected, list):
        selected = None
    try:
        scan = assessment_engine.start_scan(
            conn,
            user["workspace_id"],
            user["user_id"],
            engagement_id=str(payload.get("engagement_id", "")),
            target_url=str(payload.get("target_url", "")),
            selected_checks=[str(item) for item in selected] if selected else None,
        )
    except assessment_scope.ScopeViolation as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except assessment_scope.ScopeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except assessment_engine.ScanError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"scan": scan}


@api.get("/v1/assessment/scans")
def api_assessment_scans(
    request: Request, engagement_id: str | None = None, conn=Depends(get_db)
):
    user = auth.require_api_user(request)
    return {"scans": assessment_engine.list_scans(conn, user["workspace_id"], engagement_id)}


@api.get("/v1/assessment/scans/{scan_id}")
def api_assessment_scan(request: Request, scan_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    detail = assessment_engine.scan_detail(conn, user["workspace_id"], scan_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Scan tidak ditemukan")
    return detail


@api.post("/v1/assessment/scans/{scan_id}/ai")
def api_assessment_ai(request: Request, scan_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    result = assessment_ai.narrative(conn, user["workspace_id"], scan_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail=result.get("message", "Scan tidak ditemukan"))
    return result


@api.get("/v1/assessment/scans/{scan_id}/report")
def api_assessment_report(request: Request, scan_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    markdown = assessment_report.build_markdown(conn, user["workspace_id"], scan_id)
    if markdown is None:
        raise HTTPException(status_code=404, detail="Scan tidak ditemukan")
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="assessment-{scan_id[:8]}.md"'
        },
    )


# --- Finding triage (Verify page) ------------------------------------------


@api.get("/v1/assessment/findings")
def api_assessment_findings(
    request: Request,
    review_status: str | None = None,
    severity: str | None = None,
    limit: int = 100,
    conn=Depends(get_db),
):
    user = auth.require_api_user(request)
    return assessment_findings.queue(
        conn, user["workspace_id"], review_status=review_status,
        severity=severity, limit=limit,
    )


@api.post("/v1/assessment/findings/{finding_id}/review")
def api_assessment_review_finding(
    request: Request, finding_id: str, payload: dict, conn=Depends(get_db)
):
    user = auth.require_api_user(request)
    try:
        finding = assessment_findings.review(
            conn,
            user["workspace_id"],
            finding_id,
            actor_id=user["user_id"],
            decision=str(payload.get("decision", "")),
            reason=str(payload.get("reason", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not finding:
        raise HTTPException(status_code=404, detail="Temuan tidak ditemukan")
    return {"finding": finding}


@api.get("/v1/dashboard/summary")
def api_dashboard(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return dashboard.dashboard_summary(conn, user["workspace_id"])


@api.get("/v1/sources")
def api_sources(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    rows = conn.execute(
        "SELECT * FROM sources WHERE workspace_id IS NULL OR workspace_id = ? ORDER BY name",
        (user["workspace_id"],),
    ).fetchall()
    return {"sources": rows_to_dicts(rows)}


@api.post("/v1/sources")
def api_create_source(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="name wajib diisi")
    from .db import new_id, utcnow

    source_id = new_id()
    conn.execute(
        """INSERT INTO sources (id, workspace_id, name, source_type, base_url, terms_url,
           coverage_description, enabled, created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            source_id, user["workspace_id"], name, payload.get("source_type"),
            payload.get("base_url"), payload.get("terms_url"),
            payload.get("coverage_description"), 1 if payload.get("enabled", True) else 0, utcnow(),
        ),
    )
    conn.commit()
    return {"id": source_id, "name": name}


@api.post("/v1/candidates")
def api_create_candidate(request: Request, body: CandidateCreate, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        cand = add_candidate(
            conn, user["workspace_id"], user["user_id"], body.url, source_id=body.source_id, note=body.note
        )
    except IntakeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"candidate": cand}


@api.get("/v1/candidates")
def api_list_candidates(
    request: Request,
    status: str | None = None,
    category: str | None = None,
    q: str | None = None,
    limit: int = 200,
    conn=Depends(get_db),
):
    user = auth.require_api_user(request)
    return {
        "candidates": list_candidates(
            conn, user["workspace_id"], status=status, category=category, search=q,
            limit=max(1, min(limit, 3000)),
        )
    }


@api.get("/v1/candidates/{candidate_id}")
def api_candidate(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    bundle = candidate_bundle(conn, user["workspace_id"], candidate_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    return bundle


@api.post("/v1/discovery/import")
def api_import(request: Request, body: ImportRequest, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return discovery.import_urls(
        conn, user["workspace_id"], user["user_id"], body.urls, body.source_id, body.csv_text
    )


@api.post("/v1/candidates/{candidate_id}/inspect")
def api_inspect(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    if not get_candidate(conn, user["workspace_id"], candidate_id):
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    job_id = jobs.enqueue(conn, user["workspace_id"], "inspection", {"candidate_id": candidate_id})
    jobs.mark_running(conn, job_id)
    try:
        result = inspection.inspect_candidate(conn, user["workspace_id"], candidate_id)
    except Exception as exc:  # noqa: BLE001
        jobs.mark_finished(conn, job_id, False, str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    jobs.mark_finished(conn, job_id, True)
    return {"job_id": job_id, **result}


@api.post("/v1/candidates/{candidate_id}/analyze")
def api_analyze(request: Request, candidate_id: str, wait: bool = False, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    if not get_candidate(conn, user["workspace_id"], candidate_id):
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    if wait:
        return ai.analyze_candidate(conn, user["workspace_id"], candidate_id)
    if ai.get_provider(conn, user["workspace_id"]) is None:
        return ai.analyze_candidate(conn, user["workspace_id"], candidate_id)  # returns "disabled"
    if not ai_triage.request_analysis(user["workspace_id"], candidate_id):
        raise HTTPException(status_code=503, detail="Antrean AI penuh, coba lagi sebentar")
    return {
        "status": "queued",
        "message": "Analisis AI berjalan di latar (±30-60 detik). Muat ulang halaman untuk melihat hasilnya.",
    }


@api.post("/v1/candidates/{candidate_id}/review")
def api_review(request: Request, candidate_id: str, body: ReviewRequest, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        return record_review(
            conn, user["workspace_id"], candidate_id, user["user_id"], body.decision, body.reason
        )
    except ReviewError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.post("/v1/candidates/{candidate_id}/prepare-submission")
def api_prepare(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        result = submissions.prepare_submission(
            conn, user["workspace_id"], candidate_id, user["user_id"]
        )
    except submissions.SubmissionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result


@api.get("/v1/submissions/queue")
def api_queue(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return {"queue": submissions.list_queue(conn, user["workspace_id"])}


@api.post("/v1/submissions/{submission_id}/record-result")
def api_record_result(
    request: Request, submission_id: str, body: RecordResultRequest, conn=Depends(get_db)
):
    user = auth.require_api_user(request)
    try:
        return submissions.record_result(
            conn, user["workspace_id"], submission_id, user["user_id"],
            body.organizer_status, body.organizer_reference, body.organizer_reason, body.submitted,
        )
    except submissions.SubmissionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.get("/v1/verify/queue")
def api_verify_queue(
    request: Request,
    include_blocked: bool = False,
    include_unreachable: bool = False,
    min_score: int = 0,
    limit: int = 100,
    conn=Depends(get_db),
):
    user = auth.require_api_user(request)
    data = verify.queue(
        conn, user["workspace_id"], include_blocked=include_blocked,
        include_unreachable=include_unreachable, min_score=max(0, min_score), limit=limit,
    )
    data["trustpositif"] = trustpositif.status()
    return data


@api.get("/v1/verify/item/{candidate_id}")
def api_verify_item(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    found = verify.item(conn, user["workspace_id"], candidate_id)
    if not found:
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    return found


@api.post("/v1/verify/{candidate_id}/decision")
def api_verify_decision(
    request: Request, candidate_id: str, body: VerifyDecisionRequest, conn=Depends(get_db)
):
    user = auth.require_api_user(request)
    try:
        return verify.decide(
            conn, user["workspace_id"], candidate_id, user["user_id"],
            verdict=body.verdict, reason=body.reason, category=body.category, prepare=body.prepare,
        )
    except (verify.VerifyError, ReviewError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.post("/v1/verify/{candidate_id}/probe-id")
def api_verify_probe_id(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        id_probe.probe_candidate(conn, user["workspace_id"], candidate_id)
    except id_probe.ProbeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return verify.item(conn, user["workspace_id"], candidate_id)


@api.get("/v1/trustpositif/status")
def api_trustpositif_status(request: Request):
    auth.require_api_user(request)
    return trustpositif.status()


@api.post("/v1/trustpositif/refresh")
def api_trustpositif_refresh(request: Request):
    auth.require_api_user(request)
    import threading

    if not trustpositif.status()["building"]:
        threading.Thread(target=trustpositif.build, daemon=True, name="trustpositif-manual").start()
    return {"started": True, **trustpositif.status()}


@api.get("/v1/export/candidates.csv")
def api_export_csv(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    items = list_candidates(conn, user["workspace_id"])
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "original_url", "hostname", "category", "lifecycle_status", "review_decision",
         "organizer_status", "first_seen_at", "last_seen_at"]
    )
    for c in items:
        writer.writerow(
            [c["id"], c["original_url"], c["hostname"], c.get("category"), c["lifecycle_status"],
             c.get("review_decision"), c.get("organizer_status"), c["first_seen_at"], c["last_seen_at"]]
        )
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=cidukdewa_candidates.csv"},
    )


@api.get("/v1/export/evidence/{candidate_id}")
def api_export_evidence(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    bundle = candidate_bundle(conn, user["workspace_id"], candidate_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    manifest = {
        "candidate": bundle["candidate"],
        "observations": bundle["observations"],
        "evidence": [
            {**e, "sha256": e["sha256"], "byte_size": e["byte_size"]}
            for e in bundle["evidence"]
        ],
        "classifications": [
            {**c, "result": _safe_json(c["result"])} for c in bundle["classifications"]
        ],
    }
    return JSONResponse(manifest)


# --- Hunt / Siap Submit ------------------------------------------------


def _bg(target, *args) -> None:
    import threading

    def run() -> None:
        conn = connect()
        try:
            target(conn, *args)
        except Exception:  # noqa: BLE001 - background work is best-effort
            pass
        finally:
            conn.close()

    threading.Thread(target=run, daemon=True).start()


@api.get("/v1/hunt/ready")
def api_hunt_ready(request: Request, include_blocked: bool = False, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return ready.overview(conn, user["workspace_id"], include_blocked)


@api.post("/v1/hunt/revalidate")
def api_hunt_revalidate(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    return {"validity_counts": ready.revalidate(conn, user["workspace_id"])}


def _reinspect(conn, workspace_id: str, ids: list[str]) -> None:
    from concurrent.futures import ThreadPoolExecutor

    probe = id_probe.enabled() and os.getenv("HUNT_RECHECK_PROBE", "1").strip().lower() not in {"0", "false", "off"}

    def one(cid: str) -> None:
        c = connect()
        try:
            inspection.inspect_candidate(c, workspace_id, cid)
            if probe and c.execute("SELECT validity FROM candidates WHERE id = ?", (cid,)).fetchone()[0] == "VALID":
                # Also visit it from Jakarta: a site that is down for Indonesian visitors drops out.
                id_probe.probe_candidate(c, workspace_id, cid)
                from .services import validity

                validity.refresh(c, cid)
                c.commit()
        except Exception:  # noqa: BLE001 - best-effort recheck
            pass
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(one, ids))


@api.post("/v1/discovery/hunt")
def api_hunt_start(request: Request, payload: dict, conn=Depends(get_db)):
    """Start a one-click hunt: scope (all/gov), categories, and how many VALID sites to find."""
    user = auth.require_api_user(request)
    try:
        return hunt_job.start(user["workspace_id"], user["user_id"], str(payload.get("scope", "all")),
                              [str(c) for c in payload.get("categories") or []], int(payload.get("target") or 20))
    except (hunt_job.HuntError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.get("/v1/discovery/hunt")
def api_hunt_status(request: Request):
    user = auth.require_api_user(request)
    return {"job": hunt_job.status(user["workspace_id"])}


@api.post("/v1/discovery/hunt/stop")
def api_hunt_stop(request: Request):
    user = auth.require_api_user(request)
    return {"job": hunt_job.stop(user["workspace_id"])}


@api.get("/v1/hunt/pulse")
def api_hunt_pulse(request: Request, conn=Depends(get_db)):
    """Cheap poll for the new-link notifier: VALID links nobody has approved or sent yet."""
    user = auth.require_api_user(request)
    row = conn.execute(
        "SELECT COUNT(*) AS n, MAX(c.validated_at) AS latest FROM candidates c WHERE c.workspace_id = ?"
        " AND c.validity = 'VALID' AND c.lifecycle_status NOT IN ('HUMAN_APPROVED','READY_TO_SUBMIT','SUBMITTED')"
        " AND NOT EXISTS (SELECT 1 FROM submissions s WHERE s.candidate_id = c.id)",
        (user["workspace_id"],),
    ).fetchone()
    return {"new_valid": row["n"], "latest": row["latest"],
            "contest_interval": discovery_engine.contest_interval()}


@api.post("/v1/hunt/recheck")
def api_hunt_recheck(request: Request, payload: dict | None = None, conn=Depends(get_db)):
    """Re-inspect the links about to be sent, so dead ones drop out before submission."""
    user = auth.require_api_user(request)
    body = payload or {}
    ids = ready.recheck_ids(conn, user["workspace_id"], bool(body.get("include_blocked", False)),
                            bool(body.get("only_stale", True)))
    _bg(_reinspect, user["workspace_id"], ids)
    return {"started": len(ids)}


@api.post("/v1/hunt/approve")
def api_hunt_approve(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        return ready.approve(conn, user["workspace_id"], user["user_id"],
                             [str(x) for x in payload.get("candidate_ids") or []], str(payload.get("reason", "")))
    except ready.ReadyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.post("/v1/hunt/mark-sent")
def api_hunt_mark_sent(request: Request, payload: dict, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    try:
        return ready.mark_sent(conn, user["workspace_id"], user["user_id"],
                               [str(x) for x in payload.get("submission_ids") or []])
    except ready.ReadyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@api.get("/v1/hunt/clusters")
def api_hunt_clusters(request: Request, limit: int = 100, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    from .services import fingerprints, scoring

    built = clusters.build(conn, user["workspace_id"])
    shown = [c for c in built if c["size"] > 1][: max(1, min(limit, 500))]
    for c in shown:
        facts_by_domain = {m["domain"]: fingerprints.load_facts(conn, m["id"]) for m in c["domains"]}
        c["scoring"] = scoring.cluster_scoring(c, facts_by_domain)
    return {"clusters": shown, "total": len(built)}


@api.get("/v1/hunt/dossier")
def api_hunt_dossier_packages(request: Request, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    from .services import dossier

    return dossier.packages(conn, user["workspace_id"])


@api.get("/v1/hunt/dossier/{candidate_id}/download")
def api_hunt_dossier_download(
    request: Request, candidate_id: str, team: str = "Tim CidukDewa",
    contact: str = "", conn=Depends(get_db),
):
    import io
    import json
    import zipfile

    user = auth.require_api_user(request)
    from .services import dossier

    try:
        pdf, doc = dossier.build_submission(
            conn, user["workspace_id"], candidate_id,
            team=(team or "Tim CidukDewa").strip()[:120], contact=(contact or "").strip()[:200],
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("dossier.pdf", pdf)
        z.writestr("claims.json", json.dumps(doc, indent=2, ensure_ascii=False))
    buf.seek(0)
    name = doc["seed_domain"].replace(".", "_")
    return StreamingResponse(
        buf, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="submission_{name}.zip"'},
    )


@api.post("/v1/hunt/candidates/{candidate_id}/enrich")
def api_hunt_enrich(request: Request, candidate_id: str, conn=Depends(get_db)):
    user = auth.require_api_user(request)
    if not conn.execute("SELECT 1 FROM candidates WHERE id = ? AND workspace_id = ?",
                        (candidate_id, user["workspace_id"])).fetchone():
        raise HTTPException(status_code=404, detail="Kandidat tidak ditemukan")
    return {"queued": enrich.enqueue(user["workspace_id"], candidate_id, force=True)}


# --- helpers ---------------------------------------------------------------


def _int(value, default: int) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Nilai angka tidak valid") from None


def _q(value: str) -> str:
    from urllib.parse import quote_plus

    return quote_plus(value)


def _safe_json(value):
    try:
        return json.loads(value)
    except Exception:
        return value


def run() -> None:  # pragma: no cover - entry point
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
