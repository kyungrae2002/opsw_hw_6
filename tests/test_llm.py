import json
from datetime import datetime

import pytest

from app.dates import KST
from app.llm import DEFAULT_MODEL, LLMClient, LLMStats, extract_deadlines

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=KST)
SOURCE = "[오픈소스SW] 공지\nHW6는 12월 9일 23:59까지 e-campus에 제출하세요."
GOOD_ITEM = {
    "course": "오픈소스SW",
    "title": "HW6 제출",
    "due": "12월 9일 23:59",
    "evidence": "HW6는 12월 9일 23:59까지 e-campus에 제출하세요.",
}


class FakeResponse:
    def __init__(self, content=None, status_code=200):
        self.status_code = status_code
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


class FakePost:
    """네트워크 대신 준비된 응답을 돌려준다. Exception 인스턴스면 raise."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, FakeResponse):
            return r
        return FakeResponse(r)


def client(*replies, api_key="test-key"):
    post = FakePost(*replies)
    return LLMClient(api_key=api_key, base_url="https://llm.example/v1", model="test-model", post=post), post


def payload(*items):
    return json.dumps({"deadlines": list(items)}, ensure_ascii=False)


# --- 정상 경로 ---

def test_valid_reply_is_used_without_fallback():
    llm, post = client(payload(GOOD_ITEM))
    stats = LLMStats()
    result = extract_deadlines(SOURCE, NOW, llm, stats)
    assert len(post.calls) == 1
    assert result.used_fallback is False
    assert [d.title for d in result.deadlines] == ["HW6 제출"]
    assert (stats.calls, stats.failures, stats.fallbacks) == (1, 0, 0)


def test_request_contains_source_model_and_bearer_key():
    llm, post = client(payload(GOOD_ITEM))
    extract_deadlines(SOURCE, NOW, llm, LLMStats())
    call = post.calls[0]
    assert call["url"] == "https://llm.example/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer test-key"
    assert call["json"]["model"] == "test-model"
    assert SOURCE in call["json"]["messages"][-1]["content"]
    assert call["timeout"] is not None


def test_json_inside_code_fence_is_accepted():
    llm, _ = client("```json\n" + payload(GOOD_ITEM) + "\n```")
    result = extract_deadlines(SOURCE, NOW, llm, LLMStats())
    assert result.used_fallback is False and len(result.deadlines) == 1


# --- 재시도: JSON이 아니면 정확히 1회 ---

def test_non_json_is_retried_once_then_succeeds():
    llm, post = client("마감은 12월 9일입니다!", payload(GOOD_ITEM))
    stats = LLMStats()
    result = extract_deadlines(SOURCE, NOW, llm, stats)
    assert len(post.calls) == 2
    assert result.used_fallback is False
    assert (stats.calls, stats.failures) == (2, 1)


def test_falls_back_to_rules_after_two_bad_replies():
    llm, post = client("not JSON", "still not JSON")
    stats = LLMStats()
    result = extract_deadlines(SOURCE, NOW, llm, stats)
    assert len(post.calls) == 2  # 재시도는 딱 한 번
    assert result.used_fallback is True
    assert [d.due for d in result.deadlines] == [datetime(2026, 12, 9, 23, 59, tzinfo=KST)]
    assert (stats.calls, stats.failures, stats.fallbacks) == (2, 2, 1)


def test_json_without_deadlines_list_counts_as_bad_reply():
    llm, post = client('{"answer": 42}', '{"answer": 43}')
    result = extract_deadlines(SOURCE, NOW, llm, LLMStats())
    assert len(post.calls) == 2 and result.used_fallback is True


# --- 실패: 타임아웃 / HTTP 오류 / 키 없음 ---

def test_timeouts_fall_back():
    llm, post = client(TimeoutError("slow"), TimeoutError("slow"))
    stats = LLMStats()
    result = extract_deadlines(SOURCE, NOW, llm, stats)
    assert len(post.calls) == 2
    assert result.used_fallback is True and len(result.deadlines) == 1
    assert stats.failures == 2


def test_http_error_is_a_failure():
    llm, _ = client(FakeResponse(status_code=500), FakeResponse(status_code=401))
    result = extract_deadlines(SOURCE, NOW, llm, LLMStats())
    assert result.used_fallback is True


def test_no_api_key_uses_fallback_without_calling_network():
    llm, post = client(api_key="")
    stats = LLMStats()
    result = extract_deadlines(SOURCE, NOW, llm, stats)
    assert post.calls == []
    assert result.used_fallback is True and len(result.deadlines) == 1
    assert (stats.calls, stats.fallbacks) == (0, 1)


def test_no_client_uses_fallback():
    result = extract_deadlines(SOURCE, NOW, None, LLMStats())
    assert result.used_fallback is True


# --- 검증: 버린 항목은 개수로 기록 ---

def test_invalid_items_are_discarded_and_counted():
    bad = dict(GOOD_ITEM, evidence="원문에 없는 문장입니다 정말로")
    worse = dict(GOOD_ITEM, due="2/30")
    llm, _ = client(payload(GOOD_ITEM, bad, worse))
    stats = LLMStats()
    result = extract_deadlines(SOURCE, NOW, llm, stats)
    assert len(result.deadlines) == 1
    assert result.discarded == {"no_evidence": 1, "invalid_date": 1}
    assert stats.discarded == 2


def test_duplicate_items_from_llm_are_merged():
    llm, _ = client(payload(GOOD_ITEM, dict(GOOD_ITEM, title="hw6 제출")))
    result = extract_deadlines(SOURCE, NOW, llm, LLMStats())
    assert len(result.deadlines) == 1


# --- 키 노출 금지 ---

def test_api_key_not_in_repr():
    llm, _ = client(api_key="sk-very-secret")
    assert "sk-very-secret" not in repr(llm)


def test_client_from_env_reads_only_env(monkeypatch):
    monkeypatch.setenv("FACTCHAT_API_KEY", "env-key")
    monkeypatch.setenv("FACTCHAT_BASE_URL", "https://env.example/v1")
    monkeypatch.setenv("FACTCHAT_MODEL", "env-model")
    llm = LLMClient.from_env(post=FakePost())
    assert llm.enabled is True
    assert llm.model == "env-model"


def test_client_from_env_without_base_url_is_disabled(monkeypatch):
    monkeypatch.setenv("FACTCHAT_API_KEY", "env-key")
    monkeypatch.delenv("FACTCHAT_BASE_URL", raising=False)
    assert LLMClient.from_env(post=FakePost()).enabled is False


def test_blank_model_env_uses_default(monkeypatch):
    # 리뷰 #4: compose는 값이 없어도 FACTCHAT_MODEL="" 을 넘긴다 → model:"" 로 4xx가 나면 안 된다
    monkeypatch.setenv("FACTCHAT_MODEL", "")
    assert LLMClient.from_env(post=FakePost()).model == DEFAULT_MODEL
