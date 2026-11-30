from datetime import datetime

import pytest

from app.dates import KST
from app.extract import Deadline
from app.llm import LLMStats
from app.storage import Storage


def dl(title="HW6", day=9):
    return Deadline(course="오픈소스SW", title=title, due=datetime(2026, 12, day, 23, 59, tzinfo=KST), evidence="근거 문장입니다 근거")


@pytest.fixture
def db(tmp_path):
    return Storage(str(tmp_path / "app.db"))


def test_signup_and_authenticate(db):
    uid = db.create_user("kim", "pw123456")
    assert db.authenticate("kim", "pw123456") == uid
    assert db.authenticate("kim", "wrong") is None
    assert db.authenticate("nobody", "pw123456") is None


def test_duplicate_username_rejected(db):
    db.create_user("kim", "pw123456")
    with pytest.raises(ValueError):
        db.create_user("kim", "other123")


def test_password_is_not_stored_in_plain_text(db, tmp_path):
    db.create_user("kim", "pw-plain-secret")
    assert b"pw-plain-secret" not in (tmp_path / "app.db").read_bytes()


def test_session_roundtrip_and_logout(db):
    uid = db.create_user("kim", "pw123456")
    token = db.create_session(uid)
    assert db.user_for_session(token) == uid
    db.delete_session(token)
    assert db.user_for_session(token) is None
    assert db.user_for_session("forged") is None


def test_add_and_list_deadlines_sorted_by_due(db):
    uid = db.create_user("kim", "pw123456")
    db.add_deadlines(uid, [dl("B", 12), dl("A", 5)])
    assert [d.title for _, d in db.list_deadlines(uid)] == ["A", "B"]


def test_add_skips_deadlines_already_saved(db):
    uid = db.create_user("kim", "pw123456")
    assert db.add_deadlines(uid, [dl("HW6")]) == 1
    assert db.add_deadlines(uid, [dl("hw6"), dl("HW7")]) == 1
    assert len(db.list_deadlines(uid)) == 2


def test_users_see_only_their_own_deadlines(db):
    a = db.create_user("a", "pw123456")
    b = db.create_user("b", "pw123456")
    db.add_deadlines(a, [dl("A only")])
    assert db.list_deadlines(b) == []


def test_delete_only_own_deadline(db):
    a = db.create_user("a", "pw123456")
    b = db.create_user("b", "pw123456")
    db.add_deadlines(a, [dl()])
    [(did, _)] = db.list_deadlines(a)
    assert db.delete_deadline(b, did) is False
    assert len(db.list_deadlines(a)) == 1
    assert db.delete_deadline(a, did) is True
    assert db.list_deadlines(a) == []


def test_data_survives_reopen(tmp_path):
    path = str(tmp_path / "app.db")
    s1 = Storage(path)
    uid = s1.create_user("kim", "pw123456")
    s1.add_deadlines(uid, [dl()])
    s2 = Storage(path)  # 재배포 = 같은 볼륨에서 새로 연다
    assert s2.authenticate("kim", "pw123456") == uid
    assert len(s2.list_deadlines(uid)) == 1


def test_stats_accumulate(db):
    db.add_stats(LLMStats(calls=2, failures=1, discarded=3, fallbacks=0))
    db.add_stats(LLMStats(calls=1, failures=0, discarded=0, fallbacks=1))
    assert db.get_stats() == LLMStats(calls=3, failures=1, discarded=3, fallbacks=1)


def test_ping(db):
    assert db.ping() is True
    assert db.schema_version() >= 1
