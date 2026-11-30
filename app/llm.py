"""ChatKHU(OpenAI 호환) 클라이언트와 마감 추출 계약."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from app.extract import Deadline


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


class LLMClient:
    def __init__(self, api_key: str, base_url: str, model: str, post: Callable, timeout: float = 20.0):
        pass

    @classmethod
    def from_env(cls, post: Callable | None = None) -> "LLMClient":
        raise NotImplementedError

    @property
    def enabled(self) -> bool:
        return False


def extract_deadlines(source: str, now: datetime, client: LLMClient | None, stats: LLMStats) -> ExtractionResult:
    return ExtractionResult()
