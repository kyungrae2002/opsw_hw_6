from datetime import datetime

from app.dates import KST, d_day_label, parse_deadline

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=KST)


def kst(*args):
    return datetime(*args, tzinfo=KST)


# --- parse_deadline: 기본 형식 ---

def test_parses_iso_date_with_time():
    assert parse_deadline("2026-12-05 18:00", NOW) == kst(2026, 12, 5, 18, 0)


def test_parses_dotted_date():
    assert parse_deadline("2026.12.05 09:30", NOW) == kst(2026, 12, 5, 9, 30)


def test_parses_korean_month_day():
    assert parse_deadline("12월 9일 23:59", NOW) == kst(2026, 12, 9, 23, 59)


# --- R3: 시간이 없으면 그날 23:59:59 KST ---

def test_date_without_time_means_end_of_day():
    assert parse_deadline("2026-12-09", NOW) == kst(2026, 12, 9, 23, 59, 59)


def test_slash_date_without_time_means_end_of_day():
    assert parse_deadline("12/9", NOW) == kst(2026, 12, 9, 23, 59, 59)


# --- R4: 연도가 없으면 기준 시각 이후 가장 가까운 날짜 ---

def test_month_day_later_this_year_stays_this_year():
    assert parse_deadline("12/3", NOW).year == 2026


def test_month_day_already_passed_rolls_to_next_year():
    assert parse_deadline("1/5", NOW) == kst(2027, 1, 5, 23, 59, 59)


def test_month_day_today_stays_today_even_if_time_passed():
    # 오늘 날짜는 다음 해로 넘기지 않는다 (오늘 마감 = 지각일 수 있음)
    assert parse_deadline("11/30 10:00", NOW) == kst(2026, 11, 30, 10, 0)


# --- R2(날짜 부분): 해석 불가 / 존재하지 않는 날짜 ---

def test_impossible_date_returns_none():
    assert parse_deadline("2/30", NOW) is None


def test_invalid_time_returns_none():
    assert parse_deadline("2026-12-05 25:00", NOW) is None


def test_garbage_returns_none():
    assert parse_deadline("다음 주쯤", NOW) is None


def test_non_string_returns_none():
    assert parse_deadline(None, NOW) is None


# --- R8: D-day는 KST 자정 기준 ---

def test_deadline_today_is_d_day():
    assert d_day_label(kst(2026, 11, 30, 23, 59, 59), NOW) == "D-DAY"


def test_deadline_tomorrow_early_morning_is_d_minus_1():
    # 9시간 뒤지만 날짜가 바뀌므로 D-1
    assert d_day_label(kst(2026, 12, 1, 0, 30), NOW) == "D-1"


def test_deadline_in_five_days():
    assert d_day_label(kst(2026, 12, 5, 9, 0), NOW) == "D-5"


def test_past_deadline_is_d_plus():
    assert d_day_label(kst(2026, 11, 28, 12, 0), NOW) == "D+2"


def test_d_day_uses_kst_even_if_now_given_in_utc():
    from datetime import timezone
    now_utc = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)  # = 12/1 01:00 KST
    assert d_day_label(kst(2026, 12, 1, 23, 0), now_utc) == "D-DAY"


# --- 리뷰 #3: 최근 지난 날짜는 내년으로 넘기지 않는다 (지난 마감 = overdue) ---

def test_recently_passed_month_day_stays_this_year():
    # 어제 마감이던 공지를 364일 뒤로 보내면 안 된다
    assert parse_deadline("11/29", NOW) == kst(2026, 11, 29, 23, 59, 59)


def test_far_passed_month_day_still_rolls_to_next_year():
    assert parse_deadline("1/5", kst(2026, 12, 30, 9, 0)) == kst(2027, 1, 5, 23, 59, 59)


# --- 리뷰 #6: LLM이 자주 쓰는 ISO 변형 ---

def test_parses_iso_with_t_separator():
    assert parse_deadline("2026-12-05T23:59", NOW) == kst(2026, 12, 5, 23, 59)


def test_parses_iso_with_seconds():
    assert parse_deadline("2026-12-05 23:59:00", NOW) == kst(2026, 12, 5, 23, 59)
