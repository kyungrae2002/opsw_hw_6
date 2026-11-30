"""날짜 해석과 D-day 계산 (순수 로직, now는 항상 인자로 받는다)."""
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")


def parse_deadline(text: object, now: datetime) -> datetime | None:
    return None


def d_day_label(deadline: datetime, now: datetime) -> str:
    return ""
