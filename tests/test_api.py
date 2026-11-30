import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.dates import KST
from app.llm import LLMClient
from app.main import create_app
from app.storage import Storage

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=KST)
NOTICE = "[오픈소스SW] 공지\nHW6는 12월 9일 23:59까지 e-campus에 제출하세요."


class FakeResponse:
    status_code = 200

    def __init__(self, content):
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


def fake_llm(*contents):
    replies = list(contents)

    def post(url, headers=None, json=None, timeout=None):
        return FakeResponse(replies.pop(0))

    return LLMClient(api_key="k", base_url="https://llm.example/v1", model="m", post=post)


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "app.db")


def make(db_path, llm=None, version="abc123"):
    app = create_app(storage=Storage(db_path), llm=llm, now_fn=lambda: NOW, version=version)
    return TestClient(app)


def signup(c, name="kim", pw="pw123456"):
    return c.post("/signup", data={"username": name, "password": pw}, follow_redirects=False)


# --- /health ---

def test_health_reports_status_db_llm_version(db_path):
    r = make(db_path).get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["llm"] == "disabled"
    assert body["version"] == "abc123"
    assert body["schema"] >= 1


def test_health_reports_llm_enabled(db_path):
    assert make(db_path, llm=fake_llm()).get("/health").json()["llm"] == "enabled"


# --- 인증 ---

def test_dashboard_requires_login(db_path):
    r = make(db_path).get("/", follow_redirects=False)
    assert r.status_code in (302, 303)
    assert r.headers["location"] == "/login"


def test_signup_logs_in_and_shows_dashboard(db_path):
    c = make(db_path)
    assert signup(c).status_code == 303
    r = c.get("/")
    assert r.status_code == 200 and "kim" in r.text


def test_login_with_wrong_password_fails(db_path):
    c = make(db_path)
    signup(c)
    c.post("/logout")
    r = c.post("/login", data={"username": "kim", "password": "nope"}, follow_redirects=False)
    assert r.status_code == 400


def test_short_password_rejected(db_path):
    r = signup(make(db_path), pw="123")
    assert r.status_code == 400


def test_api_requires_login(db_path):
    assert make(db_path).get("/api/deadlines").status_code == 401


# --- 추출 → 저장 → 목록 ---

def test_extract_without_llm_uses_fallback_and_saves(db_path):
    c = make(db_path)
    signup(c)
    r = c.post("/extract", data={"text": NOTICE})
    assert r.status_code == 200
    assert "규칙 기반" in r.text  # fallback 사용 사실을 화면에 보여준다
    items = c.get("/api/deadlines").json()
    assert len(items) == 1
    assert items[0]["due"] == "2026-12-09T23:59:00+09:00"
    assert items[0]["d_day"] == "D-9"
    assert items[0]["urgency"] == "normal"


def test_extract_with_llm_reports_discarded_count(db_path):
    good = {"course": "오픈소스SW", "title": "HW6", "due": "2026-12-09 23:59",
            "evidence": "HW6는 12월 9일 23:59까지 e-campus에 제출하세요."}
    bad = dict(good, evidence="지어낸 근거 문장입니다 하하")
    llm = fake_llm(json.dumps({"deadlines": [good, bad]}, ensure_ascii=False))
    c = make(db_path, llm=llm)
    signup(c)
    r = c.post("/extract", data={"text": NOTICE})
    assert "버린 항목 1" in r.text
    stats = c.get("/api/stats").json()
    assert stats == {"calls": 1, "failures": 0, "discarded": 1, "fallbacks": 0}


def test_too_long_text_rejected(db_path):
    c = make(db_path)
    signup(c)
    r = c.post("/extract", data={"text": "가" * 20001})
    assert r.status_code == 413


def test_user_cannot_see_or_delete_others_deadlines(db_path):
    c1 = make(db_path)
    signup(c1, "a")
    c1.post("/extract", data={"text": NOTICE})
    [item] = c1.get("/api/deadlines").json()

    c2 = make(db_path)
    signup(c2, "b")
    assert c2.get("/api/deadlines").json() == []
    c2.post(f"/deadlines/{item['id']}/delete")
    assert len(c1.get("/api/deadlines").json()) == 1


def test_delete_own_deadline(db_path):
    c = make(db_path)
    signup(c)
    c.post("/extract", data={"text": NOTICE})
    [item] = c.get("/api/deadlines").json()
    c.post(f"/deadlines/{item['id']}/delete")
    assert c.get("/api/deadlines").json() == []


def test_crowded_day_warning_on_dashboard(db_path):
    c = make(db_path)
    signup(c)
    text = "과제A 12/9 10:00\n과제B 12/9 12:00\n과제C 12/9 18:00"
    c.post("/extract", data={"text": text})
    assert "마감이 몰린 날" in c.get("/").text


def test_account_and_data_survive_redeploy(db_path):
    c1 = make(db_path, version="v1")
    signup(c1)
    c1.post("/extract", data={"text": NOTICE})

    c2 = make(db_path, version="v2")  # 같은 DB 파일로 새 앱 = 재배포
    c2.post("/login", data={"username": "kim", "password": "pw123456"})
    assert len(c2.get("/api/deadlines").json()) == 1
    assert c2.get("/health").json()["version"] == "v2"


def test_stats_page_is_public_summary(db_path):
    r = make(db_path).get("/stats")
    assert r.status_code == 200 and "LLM 호출" in r.text
