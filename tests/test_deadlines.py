from datetime import date, datetime, timedelta

from app.dates import KST
from app.deadlines import crowded_days, dedupe, sort_by_due, urgency
from app.extract import Deadline

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=KST)


def dl(title="HW6", due=None, course="오픈소스SW", evidence="근거 문장입니다 근거"):
    return Deadline(course=course, title=title, due=due or NOW + timedelta(days=5), evidence=evidence)


# --- R5: 긴급도 ---

def test_past_deadline_is_overdue():
    assert urgency(NOW - timedelta(minutes=1), NOW) == "overdue"


def test_under_24h_is_urgent():
    assert urgency(NOW + timedelta(hours=23, minutes=59), NOW) == "urgent"


def test_exactly_24h_is_soon():
    assert urgency(NOW + timedelta(hours=24), NOW) == "soon"


def test_under_72h_is_soon():
    assert urgency(NOW + timedelta(hours=71), NOW) == "soon"


def test_72h_or_more_is_normal():
    assert urgency(NOW + timedelta(hours=72), NOW) == "normal"


def test_due_exactly_now_is_urgent_not_overdue():
    assert urgency(NOW, NOW) == "urgent"


# --- R6: 중복 병합 ---

def test_same_course_title_due_is_merged():
    a = dl(title="HW6 제출")
    b = dl(title="hw6  제출!", evidence="다른 근거 문장입니다")
    assert dedupe([a, b]) == [a]


def test_different_due_is_not_merged():
    a = dl()
    b = dl(due=NOW + timedelta(days=6))
    assert dedupe([a, b]) == [a, b]


def test_different_course_is_not_merged():
    a = dl(course="오픈소스SW")
    b = dl(course="자료구조")
    assert dedupe([a, b]) == [a, b]


def test_dedupe_keeps_first_seen_order():
    a, b, c = dl(title="A"), dl(title="B"), dl(title="a")
    assert dedupe([a, b, c]) == [a, b]


# --- R7: 같은 날 3개 이상이면 몰림 ---

def test_three_on_same_kst_day_is_crowded():
    day = datetime(2026, 12, 9, 10, 0, tzinfo=KST)
    items = [dl(title=t, due=day + timedelta(hours=h)) for t, h in [("A", 0), ("B", 5), ("C", 13)]]
    assert crowded_days(items) == [date(2026, 12, 9)]


def test_two_on_same_day_is_not_crowded():
    day = datetime(2026, 12, 9, 10, 0, tzinfo=KST)
    items = [dl(title="A", due=day), dl(title="B", due=day)]
    assert crowded_days(items) == []


def test_crowding_counts_by_kst_day_not_utc():
    # 12/10 00:30 KST 는 UTC로는 12/9 이지만 KST 기준 다른 날
    items = [
        dl(title="A", due=datetime(2026, 12, 9, 10, 0, tzinfo=KST)),
        dl(title="B", due=datetime(2026, 12, 9, 20, 0, tzinfo=KST)),
        dl(title="C", due=datetime(2026, 12, 10, 0, 30, tzinfo=KST)),
    ]
    assert crowded_days(items) == []


# --- 정렬 ---

def test_sort_by_due_ascending():
    a = dl(title="A", due=NOW + timedelta(days=3))
    b = dl(title="B", due=NOW + timedelta(days=1))
    assert sort_by_due([a, b]) == [b, a]
