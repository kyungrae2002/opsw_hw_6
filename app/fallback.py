"""LLM이 실패했을 때 쓰는 규칙 기반 마감 추출 (순수 로직)."""
from datetime import datetime

from app.extract import Deadline


def extract_by_rules(source: str, now: datetime) -> list[Deadline]:
    return []
