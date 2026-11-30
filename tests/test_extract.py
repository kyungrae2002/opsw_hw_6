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


# --- R11: "자정까지" (실제 LLM 실행에서 발견: "12/18 자정까지" → 12/18 00:00으로 응답) ---

MIDNIGHT_SOURCE = "[캡스톤디자인] 최종 결과물은 12/18 자정까지 깃헙에 올리세요."


def midnight_item(due):
    return {"course": "캡스톤디자인", "title": "최종 결과물", "due": due,
            "evidence": "최종 결과물은 12/18 자정까지 깃헙에 올리세요."}


def test_midnight_on_the_named_day_means_end_of_that_day():
    d, reason = validate_item(midnight_item("2026-12-18 00:00"), MIDNIGHT_SOURCE, NOW)
    assert reason is None
    assert d.due == datetime(2026, 12, 18, 23, 59, 59, tzinfo=KST)


def test_midnight_already_read_as_next_day_is_kept():
    # LLM이 이미 "다음 날 00:00"으로 해석했다면 하루를 더 밀지 않는다
    d, _ = validate_item(midnight_item("2026-12-19 00:00"), MIDNIGHT_SOURCE, NOW)
    assert d.due == datetime(2026, 12, 19, 0, 0, tzinfo=KST)


def test_explicit_00_00_without_midnight_word_is_kept():
    src = "중간발표 자료는 12/18 00:00 전에 업로드하세요."
    raw = {"course": "", "title": "중간발표 자료", "due": "12/18 00:00",
           "evidence": "중간발표 자료는 12/18 00:00 전에 업로드하세요."}
    d, _ = validate_item(raw, src, NOW)
    assert d.due == datetime(2026, 12, 18, 0, 0, tzinfo=KST)


# --- 리뷰 #2: due가 근거 문장의 날짜와 다르면 버린다 ---

def test_due_not_matching_date_in_evidence_is_discarded():
    # 근거는 12월 9일인데 LLM이 12/19라고 답함
    assert validate_item(item(due="2026-12-19 23:59"), SOURCE, NOW) == (None, "date_mismatch")


def test_due_matching_slash_date_in_evidence_is_kept():
    raw = {"course": "자료구조", "title": "기말고사", "due": "2026-12-15 10:00",
           "evidence": "기말고사는 12/15 10:00 공학관 101호에서 봅니다."}
    d, reason = validate_item(raw, SOURCE, NOW)
    assert reason is None and d.due.day == 15


def test_relative_date_evidence_without_explicit_date_is_not_checked():
    src = "[운영체제] 보고서는 이번 주 금요일 18시까지 내세요."
    raw = {"course": "운영체제", "title": "보고서", "due": "2026-12-04 18:00",
           "evidence": "보고서는 이번 주 금요일 18시까지 내세요."}
    d, reason = validate_item(raw, src, NOW)
    assert reason is None and d.due.day == 4


def test_due_far_in_the_past_is_out_of_range():
    src = "HW6는 2025년이 아니라 올해 제출입니다. 마감 2025-12-09"
    raw = {"course": "", "title": "HW6", "due": "2025-12-09",
           "evidence": "마감 2025-12-09"}
    assert validate_item(raw, src, NOW) == (None, "out_of_range")
