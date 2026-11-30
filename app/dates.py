"""날짜 해석과 D-day 계산 (순수 로직, now는 항상 인자로 받는다)."""
import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")

# 연도 없는 날짜가 이보다 더 지났을 때만 내년으로 본다. 그보다 가까우면 지난 마감(overdue).
ROLLOVER_DAYS = 60

# 연도 있는 날짜: 2026-12-05, 2026.12.05, 2026/12/05, 2026-12-05T23:59(:00)
_FULL = re.compile(r"^\s*(\d{4})[-./](\d{1,2})[-./](\d{1,2})(?:[\sT]*(\d{1,2}):(\d{2})(?::\d{2})?)?\s*$")
# 연도 없는 날짜: 12/5, 12.5, 12월 5일
_SHORT = re.compile(r"^\s*(\d{1,2})(?:[/.]|월\s*)(\d{1,2})일?\s*(?:(\d{1,2}):(\d{2}))?\s*$")


def _build(year: int, month: int, day: int, hh: str | None, mm: str | None) -> datetime | None:
    try:
        if hh is None:
            return datetime(year, month, day, 23, 59, 59, tzinfo=KST)
        return datetime(year, month, day, int(hh), int(mm), tzinfo=KST)
    except ValueError:
        return None


def parse_deadline(text: object, now: datetime) -> datetime | None:
    """마감 문자열을 KST datetime으로. 해석할 수 없으면 None."""
    if not isinstance(text, str):
        return None
    m = _FULL.match(text)
    if m:
        y, mo, d, hh, mm = m.groups()
        return _build(int(y), int(mo), int(d), hh, mm)
    m = _SHORT.match(text)
    if m:
        mo, d, hh, mm = m.groups()
        today = now.astimezone(KST).date()
        result = _build(today.year, int(mo), int(d), hh, mm)
        if result is None:
            # 올해에 없는 날짜(예: 2/29)는 내년에도 시도해 본다
            return _build(today.year + 1, int(mo), int(d), hh, mm)
        if (today - result.date()).days > ROLLOVER_DAYS:
            return _build(today.year + 1, int(mo), int(d), hh, mm)
        return result
    return None


def d_day_label(deadline: datetime, now: datetime) -> str:
    """KST 자정 기준 D-day 표시."""
    days = (deadline.astimezone(KST).date() - now.astimezone(KST).date()).days
    if days == 0:
        return "D-DAY"
    if days > 0:
        return f"D-{days}"
    return f"D+{-days}"
