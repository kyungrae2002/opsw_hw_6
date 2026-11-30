"""LLM이 실패했을 때 쓰는 규칙 기반 마감 추출 (순수 로직)."""
import re
from datetime import datetime

from app.dates import parse_deadline
from app.extract import Deadline

_DATE = re.compile(r"\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}월\s*\d{1,2}일|\d{1,2}/\d{1,2}")
# 날짜 바로 뒤의 시각: "(수) 18:00", "오후 6시 30분", "오전 9:30"
_TIME = re.compile(
    r"^\s*(?:\([^)]{1,3}\)\s*)?(오전|오후)?\s*(?:(\d{1,2}):(\d{2})|(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?)"
)
_COURSE = re.compile(r"^\s*\[([^\]]{1,40})\]")
MAX_TITLE = 60


def _time_after(rest: str) -> str:
    """날짜 뒤 텍스트에서 시각을 찾아 ' HH:MM'으로. 없으면 ''."""
    t = _TIME.match(rest)
    if not t:
        return ""
    ampm, h1, m1, h2, m2 = t.groups()
    hour, minute = (int(h1), int(m1)) if h1 else (int(h2), int(m2 or 0))
    if ampm == "오후" and hour < 12:
        hour += 12
    elif ampm == "오전" and hour == 12:
        hour = 0
    return f" {hour:02d}:{minute:02d}"


def extract_by_rules(source: str, now: datetime) -> list[Deadline]:
    out: list[Deadline] = []
    course = ""
    for raw_line in source.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue
        m_course = _COURSE.match(line)
        line_course = m_course.group(1).strip() if m_course else None
        m = _DATE.search(line)
        if not m:
            if line_course:
                course = line_course  # 헤더 줄: 이후 줄의 과목으로 이어진다
            continue
        due = parse_deadline(m.group(0) + _time_after(line[m.end():]), now)
        if due is None:
            continue
        title = _COURSE.sub("", line).strip() or line
        out.append(
            Deadline(
                course=line_course or course,
                title=title[:MAX_TITLE],
                due=due,
                evidence=line,
            )
        )
    return out
