"""LLM이 실패했을 때 쓰는 규칙 기반 마감 추출 (순수 로직)."""
import re
from datetime import datetime

from app.dates import parse_deadline
from app.extract import Deadline

_DATE = re.compile(
    r"(\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}월\s*\d{1,2}일|\d{1,2}/\d{1,2})(\s*\d{1,2}:\d{2})?"
)
_COURSE = re.compile(r"^\s*\[([^\]]{1,40})\]")
MAX_TITLE = 60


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
        due = parse_deadline((m.group(1) + (m.group(2) or "")).strip(), now)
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
