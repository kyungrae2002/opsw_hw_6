"""ChatKHU(OpenAI 호환) 클라이언트와 마감 추출 계약.

- 네트워크 함수 `post`를 주입받는다 (테스트는 가짜를 넣는다).
- JSON이 아니거나 호출이 실패하면 정확히 1회 재시도한다.
- 2회 실패 / 키 없음이면 규칙 기반 fallback으로 계속 동작한다.
- 응답 항목은 app.extract 검증을 통과한 것만 쓴다.
"""
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from app.deadlines import dedupe
from app.extract import Deadline, validate_items
from app.fallback import extract_by_rules

MAX_ATTEMPTS = 2
DEFAULT_MODEL = "gpt-5.4-nano"  # FactChat gateway 모델 목록에 있는 모델

SYSTEM_PROMPT = (
    "너는 대학 공지에서 마감 일정을 뽑는 도우미다. 반드시 JSON만 출력한다. "
    '형식: {"deadlines": [{"course": 과목명 또는 "", "title": 짧은 제목, '
    '"due": "YYYY-MM-DD HH:MM" 또는 "YYYY-MM-DD", '
    '"evidence": 원문에서 그대로 복사한 마감이 적힌 문장}]}. '
    "evidence는 원문 문장을 한 글자도 바꾸지 말고 복사한다. 마감이 없으면 빈 배열."
)


@dataclass
class LLMStats:
    calls: int = 0
    failures: int = 0
    discarded: int = 0
    fallbacks: int = 0


@dataclass
class ExtractionResult:
    deadlines: list[Deadline] = field(default_factory=list)
    discarded: dict[str, int] = field(default_factory=dict)
    used_fallback: bool = False


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, api_key: str, base_url: str, model: str, post: Callable, timeout: float = 20.0):
        self._api_key = api_key or ""
        self.base_url = (base_url or "").rstrip("/")
        self.model = model
        self._post = post
        self.timeout = timeout

    def __repr__(self) -> str:  # 키를 절대 노출하지 않는다
        return f"LLMClient(base_url={self.base_url!r}, model={self.model!r}, enabled={self.enabled})"

    @classmethod
    def from_env(cls, post: Callable | None = None) -> "LLMClient":
        if post is None:
            import httpx

            post = httpx.post
        return cls(
            api_key=os.environ.get("FACTCHAT_API_KEY", ""),
            base_url=os.environ.get("FACTCHAT_BASE_URL", ""),
            model=os.environ.get("FACTCHAT_MODEL") or DEFAULT_MODEL,
            post=post,
        )

    @property
    def enabled(self) -> bool:
        return bool(self._api_key and self.base_url)

    def complete(self, system: str, user: str) -> str:
        resp = self._post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
            },
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise LLMError(f"HTTP {resp.status_code}")
        try:
            content = resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise LLMError("unexpected response shape") from e
        if not isinstance(content, str):
            raise LLMError("content is not a string")
        return content


_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _parse_items(content: str) -> list:
    m = _FENCE.match(content)
    if m:
        content = m.group(1)
    data = json.loads(content)  # ValueError → 재시도 대상
    if not isinstance(data, dict) or not isinstance(data.get("deadlines"), list):
        raise ValueError("missing deadlines list")
    return data["deadlines"]


def _fallback(source: str, now: datetime, stats: LLMStats) -> ExtractionResult:
    stats.fallbacks += 1
    return ExtractionResult(deadlines=dedupe(extract_by_rules(source, now)), used_fallback=True)


def extract_deadlines(source: str, now: datetime, client: LLMClient | None, stats: LLMStats) -> ExtractionResult:
    if client is None or not client.enabled:
        return _fallback(source, now, stats)

    user = f"기준 시각: {now.isoformat()}\n\n원문:\n{source}"
    for _ in range(MAX_ATTEMPTS):
        stats.calls += 1
        try:
            items = _parse_items(client.complete(SYSTEM_PROMPT, user))
        except Exception:  # 타임아웃, HTTP 오류, JSON 아님 — 내용은 로그에 남기지 않는다
            stats.failures += 1
            continue
        result = validate_items(items, source, now)
        stats.discarded += result.discarded_total
        return ExtractionResult(deadlines=dedupe(result.deadlines), discarded=result.discarded)

    return _fallback(source, now, stats)
