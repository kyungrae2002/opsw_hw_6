"""LLM이 뽑은 마감 항목 검증 (순수 로직)."""
from dataclasses import dataclass, field
from datetime import datetime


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


def validate_item(raw: object, source: str, now: datetime) -> tuple[Deadline | None, str | None]:
    return None, None


def validate_items(raws: object, source: str, now: datetime) -> ValidationResult:
    return ValidationResult()
