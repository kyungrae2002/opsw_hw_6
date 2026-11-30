"""마감 목록 규칙: 긴급도, 중복 병합, 몰림 감지 (순수 로직)."""
from datetime import date, datetime

from app.extract import Deadline


def urgency(due: datetime, now: datetime) -> str:
    return ""


def dedupe(items: list[Deadline]) -> list[Deadline]:
    return []


def crowded_days(items: list[Deadline], threshold: int = 3) -> list[date]:
    return [date.min]


def sort_by_due(items: list[Deadline]) -> list[Deadline]:
    return []
