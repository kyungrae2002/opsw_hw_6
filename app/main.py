"""FastAPI 앱. 현재 시각은 now_fn으로 주입받는다 (테스트에서 고정)."""
import os
from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.dates import KST, d_day_label
from app.deadlines import crowded_days, urgency
from app.llm import LLMClient, LLMStats, extract_deadlines
from app.storage import Storage

MAX_TEXT_CHARS = 20_000
MIN_PASSWORD = 8
MAX_USERNAME = 30
COOKIE = "session"

URGENCY_LABEL = {"overdue": "지남", "urgent": "24시간 이내", "soon": "3일 이내", "normal": "여유"}
REASON_LABEL = {
    "no_evidence": "원문에 없는 근거",
    "invalid_date": "잘못된 날짜",
    "bad_title": "제목 없음",
    "not_object": "형식 오류",
    "not_list": "형식 오류",
}

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def create_app(storage: Storage, llm: LLMClient | None, now_fn: Callable[[], datetime], version: str) -> FastAPI:
    app = FastAPI(title="Deadline Inbox")
    secure_cookie = os.environ.get("COOKIE_SECURE", "") == "1"

    def current_user(request: Request) -> int | None:
        return storage.user_for_session(request.cookies.get(COOKIE, ""))

    def login_response(user_id: int) -> RedirectResponse:
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(COOKIE, storage.create_session(user_id), httponly=True, samesite="lax",
                        secure=secure_cookie, max_age=60 * 60 * 24 * 30)
        return resp

    def login_page(request: Request, error: str, status: int = 400) -> HTMLResponse:
        return templates.TemplateResponse(request, "login.html", {"error": error}, status_code=status)

    def view_items(user_id: int, now: datetime) -> list[dict]:
        return [
            {
                "id": did,
                "course": d.course,
                "title": d.title,
                "due": d.due.isoformat(),
                "due_text": d.due.astimezone(KST).strftime("%m/%d (%a) %H:%M"),
                "d_day": d_day_label(d.due, now),
                "urgency": urgency(d.due, now),
                "urgency_label": URGENCY_LABEL[urgency(d.due, now)],
                "evidence": d.evidence,
            }
            for did, d in storage.list_deadlines(user_id)
        ]

    # --- 페이지 ---

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        uid = current_user(request)
        if uid is None:
            return RedirectResponse("/login", status_code=303)
        now = now_fn()
        deadlines = [d for _, d in storage.list_deadlines(uid)]
        upcoming = [d for d in deadlines if d.due >= now]
        return templates.TemplateResponse(request, "dashboard.html", {
            "username": storage.username(uid),
            "items": view_items(uid, now),
            "crowded": [day.strftime("%m/%d") for day in crowded_days(upcoming)],
            "llm_enabled": bool(llm and llm.enabled),
            "max_chars": MAX_TEXT_CHARS,
        })

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request):
        return templates.TemplateResponse(request, "login.html", {"error": None})

    @app.post("/signup")
    def signup(request: Request, username: str = Form(""), password: str = Form("")):
        username = username.strip()
        if not username or len(username) > MAX_USERNAME:
            return login_page(request, f"아이디는 1~{MAX_USERNAME}자여야 합니다.")
        if len(password) < MIN_PASSWORD:
            return login_page(request, f"비밀번호는 {MIN_PASSWORD}자 이상이어야 합니다.")
        try:
            uid = storage.create_user(username, password)
        except ValueError:
            return login_page(request, "이미 있는 아이디입니다.")
        return login_response(uid)

    @app.post("/login")
    def login(request: Request, username: str = Form(""), password: str = Form("")):
        uid = storage.authenticate(username.strip(), password)
        if uid is None:
            return login_page(request, "아이디 또는 비밀번호가 틀렸습니다.")
        return login_response(uid)

    @app.post("/logout")
    def logout(request: Request):
        storage.delete_session(request.cookies.get(COOKIE, ""))
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(COOKIE)
        return resp

    @app.post("/extract", response_class=HTMLResponse)
    def extract(request: Request, text: str = Form("")):
        uid = current_user(request)
        if uid is None:
            return RedirectResponse("/login", status_code=303)
        if len(text) > MAX_TEXT_CHARS:
            return HTMLResponse(f"텍스트는 {MAX_TEXT_CHARS}자까지 붙여넣을 수 있습니다.", status_code=413)
        now = now_fn()
        stats = LLMStats()
        result = extract_deadlines(text, now, llm, stats)
        storage.add_stats(stats)
        added = storage.add_deadlines(uid, result.deadlines)
        return templates.TemplateResponse(request, "result.html", {
            "found": len(result.deadlines),
            "added": added,
            "used_fallback": result.used_fallback,
            "discarded_total": sum(result.discarded.values()),
            "discarded": [(REASON_LABEL.get(k, k), v) for k, v in result.discarded.items()],
            "deadlines": [
                {"course": d.course, "title": d.title, "d_day": d_day_label(d.due, now),
                 "due_text": d.due.astimezone(KST).strftime("%m/%d %H:%M"), "evidence": d.evidence}
                for d in result.deadlines
            ],
        })

    @app.post("/deadlines/{deadline_id}/delete")
    def delete(request: Request, deadline_id: int):
        uid = current_user(request)
        if uid is not None:
            storage.delete_deadline(uid, deadline_id)
        return RedirectResponse("/", status_code=303)

    @app.get("/stats", response_class=HTMLResponse)
    def stats_page(request: Request):
        return templates.TemplateResponse(request, "stats.html", {
            "stats": storage.get_stats(),
            "llm": "enabled" if llm and llm.enabled else "disabled",
            "model": llm.model if llm and llm.enabled else "-",
            "version": version,
        })

    # --- API ---

    @app.get("/api/deadlines")
    def api_deadlines(request: Request):
        uid = current_user(request)
        if uid is None:
            return JSONResponse({"error": "login required"}, status_code=401)
        items = view_items(uid, now_fn())
        for it in items:
            it.pop("due_text"), it.pop("urgency_label")
        return items

    @app.get("/api/stats")
    def api_stats():
        s = storage.get_stats()
        return {"calls": s.calls, "failures": s.failures, "discarded": s.discarded, "fallbacks": s.fallbacks}

    @app.get("/health")
    def health():
        db_ok = storage.ping()
        body = {
            "status": "ok" if db_ok else "degraded",
            "db": "ok" if db_ok else "error",
            "llm": "enabled" if llm and llm.enabled else "disabled",
            "schema": storage.schema_version() if db_ok else 0,
            "version": version,
        }
        return JSONResponse(body, status_code=200 if db_ok else 503)

    return app


def build_app() -> FastAPI:
    """uvicorn --factory 진입점. 설정은 환경 변수에서만 읽는다."""
    return create_app(
        storage=Storage(os.environ.get("DB_PATH", "data/app.db")),
        llm=LLMClient.from_env(),
        now_fn=lambda: datetime.now(KST),
        version=os.environ.get("APP_VERSION", "dev"),
    )
