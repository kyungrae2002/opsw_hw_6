from datetime import datetime

from app.dates import KST
from app.extract import Deadline, validate_item, validate_items

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=KST)

SOURCE = """[오픈소스SW] HW6 공지
HW6는 12월 9일 23:59까지 e-campus에 제출하세요.
[자료구조] 기말고사는 12/15 10:00 공학관 101호에서 봅니다."""


def item(**overrides):
    raw = {
        "course": "오픈소스SW",
        "title": "HW6 제출",
        "due": "12월 9일 23:59",
        "evidence": "HW6는 12월 9일 23:59까지 e-campus에 제출하세요.",
    }
    raw.update(overrides)
    return raw


# --- 정상 항목 ---

def test_valid_item_is_accepted():
    d, reason = validate_item(item(), SOURCE, NOW)
    assert reason is None
    assert d == Deadline(
        course="오픈소스SW",
        title="HW6 제출",
        due=datetime(2026, 12, 9, 23, 59, tzinfo=KST),
        evidence="HW6는 12월 9일 23:59까지 e-campus에 제출하세요.",
    )


def test_evidence_matches_ignoring_whitespace_differences():
    d, reason = validate_item(item(evidence="HW6는  12월 9일\n23:59까지"), SOURCE, NOW)
    assert reason is None and d is not None


def test_missing_course_becomes_empty_string():
    raw = item()
    del raw["course"]
    d, reason = validate_item(raw, SOURCE, NOW)
    assert reason is None and d.course == ""


# --- R1: 근거가 없거나 원문에 없으면 no_evidence ---

def test_missing_evidence_is_discarded():
    raw = item()
    del raw["evidence"]
    assert validate_item(raw, SOURCE, NOW) == (None, "no_evidence")


def test_evidence_not_in_source_is_discarded():
    raw = item(evidence="HW6는 12월 10일까지 제출하세요.")
    assert validate_item(raw, SOURCE, NOW) == (None, "no_evidence")


def test_too_short_evidence_is_discarded():
    # "12" 같은 짧은 인용은 어디에나 있으므로 근거가 아니다
    assert validate_item(item(evidence="12"), SOURCE, NOW) == (None, "no_evidence")


def test_null_evidence_is_discarded_not_stringified():
    assert validate_item(item(evidence=None), SOURCE, NOW) == (None, "no_evidence")


# --- R2: 날짜 해석 불가 / 존재하지 않는 날짜 ---

def test_impossible_date_is_discarded():
    assert validate_item(item(due="2/30"), SOURCE, NOW) == (None, "invalid_date")


def test_missing_due_is_discarded():
    raw = item()
    del raw["due"]
    assert validate_item(raw, SOURCE, NOW) == (None, "invalid_date")


# --- 형식 오류 ---

def test_null_title_is_discarded_not_stringified():
    assert validate_item(item(title=None), SOURCE, NOW) == (None, "bad_title")


def test_blank_title_is_discarded():
    assert validate_item(item(title="   "), SOURCE, NOW) == (None, "bad_title")


def test_non_object_is_discarded():
    assert validate_item("HW6 12/9", SOURCE, NOW) == (None, "not_object")


# --- 여러 항목: 통과한 것만, 버린 이유는 개수로 ---

def test_validate_items_keeps_valid_and_counts_discarded():
    raws = [
        item(),
        item(evidence="원문에 없는 문장입니다"),
        item(due="2/30"),
        item(title=None),
        {
            "course": "자료구조",
            "title": "기말고사",
            "due": "12/15 10:00",
            "evidence": "기말고사는 12/15 10:00 공학관 101호에서 봅니다.",
        },
    ]
    result = validate_items(raws, SOURCE, NOW)
    assert [d.title for d in result.deadlines] == ["HW6 제출", "기말고사"]
    assert result.discarded == {"no_evidence": 1, "invalid_date": 1, "bad_title": 1}
    assert result.discarded_total == 3


def test_validate_items_rejects_non_list():
    result = validate_items({"title": "x"}, SOURCE, NOW)
    assert result.deadlines == []
    assert result.discarded == {"not_list": 1}
