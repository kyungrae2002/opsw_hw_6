"""마감 목록 규칙: 긴급도, 중복 병합, 몰림 감지 (순수 로직)."""
import re
from collections import Counter
from datetime import date, datetime, timedelta

from app.dates import KST
from app.extract import Deadline

URGENT = timedelta(hours=24)
SOON = timedelta(hours=72)


def urgency(due: datetime, now: datetime) -> str:
    left = due - now
    if left < timedelta(0):
        return "overdue"
    if left < URGENT:
        return "urgent"
    if left < SOON:
        return "soon"
    return "normal"


def title_key(title: str) -> str:
    """중복 판단용 제목 정규화: 대소문자·공백·기호 무시."""
    return re.sub(r"[\W_]+", "", title.casefold())


def dedupe(items: list[Deadline]) -> list[Deadline]:
    seen: set[tuple] = set()
    out: list[Deadline] = []
    for d in items:
        key = (d.course.strip(), title_key(d.title), d.due)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def crowded_days(items: list[Deadline], threshold: int = 3) -> list[date]:
    counts = Counter(d.due.astimezone(KST).date() for d in items)
    return sorted(day for day, n in counts.items() if n >= threshold)


def sort_by_due(items: list[Deadline]) -> list[Deadline]:
    return sorted(items, key=lambda d: d.due)
