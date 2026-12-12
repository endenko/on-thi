"""Test SM-2 + API on-thi."""

import os
import tempfile

os.environ["ONTHI_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from on_thi import sm2
from on_thi.main import app


# ----------------------------- SM-2 thuần -----------------------------
def test_ef_update_formula():
    # q=5: EF tăng 0.1
    assert sm2.update_ef(2.5, 5) == pytest.approx(2.6)
    # q=4: EF giữ nguyên
    assert sm2.update_ef(2.5, 4) == pytest.approx(2.5)
    # q=3: EF giảm 0.14
    assert sm2.update_ef(2.5, 3) == pytest.approx(2.36)
    # sàn 1.3 dù q=0
    assert sm2.update_ef(1.4, 0) == 1.3


def test_first_intervals_1_and_6():
    today = date(2026, 12, 13)
    s = sm2.CardState(ef=2.5, reps=0, interval=0, due=today)
    s = sm2.review(s, 4, today)          # lần đúng đầu tiên
    assert s.interval == 1 and s.reps == 1
    s = sm2.review(s, 4, s.due)          # lần đúng thứ hai
    assert s.interval == 6 and s.reps == 2
    s = sm2.review(s, 4, s.due)          # lần thứ ba: 6 * 2.5 = 15
    assert s.interval == 15


def test_forgot_resets_and_counts_lapse():
    today = date(2026, 12, 13)
    s = sm2.CardState(ef=2.5, reps=0, interval=0, due=today)
    s = sm2.review(s, 4, today)
    s = sm2.review(s, 4, s.due)
    assert s.interval == 6
    s = sm2.review(s, 1, s.due)          # quên
    assert s.interval == 1 and s.reps == 0 and s.lapses == 1
    s = sm2.review(s, 4, s.due)          # học lại từ I(1)
    assert s.interval == 1


def test_easy_button_longer_interval_than_good():
    today = date(2026, 12, 13)
    base = sm2.CardState(ef=2.5, reps=3, interval=15, due=today)
    good = sm2.review(base, sm2.GRADE_MAP["duoc"], today)
    easy = sm2.review(base, sm2.GRADE_MAP["de"], today)
    assert easy.interval >= good.interval
    assert easy.ef > good.ef


# ----------------------------- API -----------------------------
@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_import_and_study_flow(client):
    r = client.post("/api/import", json={
        "deck_name": "Vật lý 12",
        "text": "Đạo hàm của sin x | cos x\nĐịnh luật Ohm | U = I.R\ndòng lỗi không có ống dẫn",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["added"] == 2 and body["skipped"] == 1
    deck_id = body["deck_id"]

    cards = client.get(f"/api/decks/{deck_id}/cards").json()
    assert len(cards) == 2

    due = client.get(f"/api/study?deck_id={deck_id}").json()
    assert len(due) == 2  # thẻ mới đến hạn ngay

    card = due[0]
    rv = client.post("/api/review", json={"card_id": card["id"], "grade": "duoc"}).json()
    assert rv["interval"] == 1
    assert rv["next_due"] == (date.today() + timedelta(days=1)).isoformat()

    # sau khi ôn 'duoc', thẻ không còn đến hạn hôm nay
    due2 = client.get(f"/api/study?deck_id={deck_id}").json()
    assert len(due2) == 1


def test_review_forgot_due_tomorrow(client):
    decks = client.get("/api/decks").json()
    deck_id = decks[0]["id"]
    due = client.get(f"/api/study?deck_id={deck_id}").json()
    card = due[0]
    rv = client.post("/api/review", json={"card_id": card["id"], "grade": "lai"}).json()
    assert rv["interval"] == 1 and rv["lapses"] == 1


def test_stats(client):
    s = client.get("/api/stats").json()
    assert s["total"] >= 2
    assert 0 <= s["accuracy"] <= 100
    assert len(s["forecast"]) == 14


def test_invalid_grade_rejected(client):
    r = client.post("/api/review", json={"card_id": 1, "grade": "tuyetvoi"})
    assert r.status_code == 422
