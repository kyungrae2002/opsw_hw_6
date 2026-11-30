"""LLM이 뽑은 마감 항목 검증 (순수 로직)."""
from dataclasses import dataclass, field
from datetime import datetime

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
