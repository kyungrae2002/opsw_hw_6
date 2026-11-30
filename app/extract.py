"""LLM이 뽑은 마감 항목 검증 (순수 로직)."""
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.dates import parse_deadline


@dataclass(frozen=True)
class Deadline:
    course: str
    title: str
    due: datetime
    evidence: str


@dataclass
class ValidationResult:
    deadlines: list[Deadline] = field(default_factory=list)
    discarded: dict[str, int] = field(default_factory=dict)

    @property
    def discarded_total(self) -> int:
        return sum(self.discarded.values())


MIN_EVIDENCE_CHARS = 8
MAX_TITLE_CHARS = 100


def _norm(text: str) -> str:
    return " ".join(text.split())


def _clean_str(value: object) -> str:
    """문자열만 받는다. None·숫자 등은 빈 문자열 (str(None) == 'None' 방지)."""
    return _norm(value) if isinstance(value, str) else ""


# 근거 문장 안의 명시적 날짜 (월, 일)
_EVIDENCE_DATES = re.compile(
    r"\d{4}[-./](\d{1,2})[-./](\d{1,2})"
    r"|(\d{1,2})\s*월\s*(\d{1,2})\s*일"
    r"|(?<![\d/])(\d{1,2})\s*/\s*(\d{1,2})(?![\d/])"
)
MAX_PAST = timedelta(days=30)
MAX_FUTURE = timedelta(days=400)


def _dates_in(evidence: str) -> set[tuple[int, int]]:
    found = set()
    for g in _EVIDENCE_DATES.findall(evidence):
        nums = [int(x) for x in g if x]
        found.add((nums[0], nums[1]))
    return found


def _is_midnight(due: datetime, evidence: str) -> bool:
    return "자정" in evidence and (due.hour, due.minute, due.second) == (0, 0, 0)


def _matches_evidence(due: datetime, named: set[tuple[int, int]], evidence: str) -> bool:
    """리뷰 #2: 근거에 날짜가 적혀 있으면 due는 그 날짜여야 한다 (상대 날짜만 있으면 검사하지 않음)."""
    if not named or (due.month, due.day) in named:
        return True
    prev = due - timedelta(days=1)  # "12/18 자정" = 12/19 00:00 으로 읽은 경우
    return _is_midnight(due, evidence) and (prev.month, prev.day) in named


def _midnight_means_end_of_day(due: datetime, named: set[tuple[int, int]], evidence: str) -> datetime:
    """R11: '12/18 자정까지'를 LLM이 12/18 00:00으로 주면 12/18 23:59:59로 본다."""
    if _is_midnight(due, evidence) and (due.month, due.day) in named:
        return due.replace(hour=23, minute=59, second=59)
    return due


def validate_item(raw: object, source: str, now: datetime) -> tuple[Deadline | None, str | None]:
    if not isinstance(raw, dict):
        return None, "not_object"
    title = _clean_str(raw.get("title"))
    if not title or len(title) > MAX_TITLE_CHARS:
        return None, "bad_title"
    evidence = _clean_str(raw.get("evidence"))
    if len(evidence) < MIN_EVIDENCE_CHARS or evidence not in _norm(source):
        return None, "no_evidence"
    due = parse_deadline(raw.get("due"), now)
    if due is None:
        return None, "invalid_date"
    named = _dates_in(evidence)
    if not _matches_evidence(due, named, evidence):
        return None, "date_mismatch"
    if not (now - MAX_PAST <= due <= now + MAX_FUTURE):
        return None, "out_of_range"
    due = _midnight_means_end_of_day(due, named, evidence)
    return Deadline(course=_clean_str(raw.get("course")), title=title, due=due, evidence=evidence), None


def validate_items(raws: object, source: str, now: datetime) -> ValidationResult:
    result = ValidationResult()
    if not isinstance(raws, list):
        result.discarded["not_list"] = 1
        return result
    for raw in raws:
        deadline, reason = validate_item(raw, source, now)
        if deadline is not None:
            result.deadlines.append(deadline)
        else:
            result.discarded[reason] = result.discarded.get(reason, 0) + 1
    return result
