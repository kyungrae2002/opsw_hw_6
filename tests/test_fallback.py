from datetime import datetime

from app.dates import KST
from app.fallback import extract_by_rules

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=KST)


def test_finds_deadline_line_and_carries_course_header():
    src = "[오픈소스SW] HW6 공지\nHW6는 12월 9일 23:59까지 제출하세요."
    [d] = extract_by_rules(src, NOW)
    assert d.course == "오픈소스SW"
    assert d.due == datetime(2026, 12, 9, 23, 59, tzinfo=KST)
    assert d.evidence == "HW6는 12월 9일 23:59까지 제출하세요."
    assert "HW6" in d.title


def test_inline_course_bracket_overrides_header():
    src = "[A과목] 공지\n[자료구조] 기말고사는 12/15 10:00 입니다."
    [d] = extract_by_rules(src, NOW)
    assert d.course == "자료구조"
    assert d.due == datetime(2026, 12, 15, 10, 0, tzinfo=KST)


def test_iso_date_without_time_is_end_of_day():
    [d] = extract_by_rules("보고서 2026-12-03 마감", NOW)
    assert d.due == datetime(2026, 12, 3, 23, 59, 59, tzinfo=KST)


def test_lines_without_dates_are_ignored():
    assert extract_by_rules("안녕하세요\n다음 주에 봐요", NOW) == []


def test_impossible_date_is_ignored():
    assert extract_by_rules("과제 2/30까지", NOW) == []


def test_empty_text():
    assert extract_by_rules("", NOW) == []


def test_title_is_truncated():
    [d] = extract_by_rules("가" * 200 + " 12/9", NOW)
    assert len(d.title) <= 60


# --- 리뷰 #1: 날짜 바로 뒤가 아니어도 시각을 놓치지 않는다 ---

def test_time_after_weekday_parenthesis():
    [d] = extract_by_rules("[OS] HW3 12/9(수) 18:00까지", NOW)
    assert d.due == datetime(2026, 12, 9, 18, 0, tzinfo=KST)


def test_korean_hour_notation():
    [d] = extract_by_rules("보고서는 12월 9일 18시까지", NOW)
    assert d.due == datetime(2026, 12, 9, 18, 0, tzinfo=KST)


def test_pm_hour_is_converted_to_24h():
    [d] = extract_by_rules("발표 자료 12/9 오후 6시 30분 마감", NOW)
    assert d.due == datetime(2026, 12, 9, 18, 30, tzinfo=KST)


def test_am_time_with_colon():
    [d] = extract_by_rules("퀴즈 12/9 (수) 오전 9:30 시작", NOW)
    assert d.due == datetime(2026, 12, 9, 9, 30, tzinfo=KST)
