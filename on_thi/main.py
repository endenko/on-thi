"""on_thi.main — API FastAPI + giao diện ôn tập (SM-2, không AI).

Chạy:  uvicorn on_thi.main:app --reload --port 8100
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, sm2

app = FastAPI(title="Ôn Thi — lặp lại ngắt quãng", version="1.0.0")
BASE_DIR = Path(__file__).resolve().parent


class DeckIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class CardIn(BaseModel):
    deck_id: int
    front: str = Field(min_length=1)
    back: str = Field(min_length=1)


class ImportIn(BaseModel):
    deck_name: str = Field(min_length=1)
    text: str = Field(min_length=1, description="Mỗi dòng: câu hỏi | câu trả lời")


class ReviewIn(BaseModel):
    card_id: int
    grade: str = Field(pattern="^(lai|kho|duoc|de)$")


@app.on_event("startup")
def _startup():
    db.connect().close()


# ----------------------------- decks -----------------------------
@app.get("/api/decks")
def decks():
    conn = db.connect()
    try:
        return [dict(r) for r in db.list_decks(conn)]
    finally:
        conn.close()


@app.post("/api/decks", status_code=201)
def create_deck(body: DeckIn):
    conn = db.connect()
    try:
        try:
            did = db.add_deck(conn, body.name)
        except Exception:
            raise HTTPException(409, "Bộ thẻ đã tồn tại")
        return {"id": did}
    finally:
        conn.close()


# ----------------------------- cards -----------------------------
@app.post("/api/cards", status_code=201)
def create_card(body: CardIn):
    conn = db.connect()
    try:
        if not conn.execute("SELECT 1 FROM decks WHERE id=?", (body.deck_id,)).fetchone():
            raise HTTPException(404, "Bộ thẻ không tồn tại")
        return {"id": db.add_card(conn, body.deck_id, body.front, body.back)}
    finally:
        conn.close()


@app.get("/api/decks/{deck_id}/cards")
def deck_cards(deck_id: int):
    conn = db.connect()
    try:
        return [dict(r) for r in db.all_cards(conn, deck_id)]
    finally:
        conn.close()


@app.delete("/api/cards/{card_id}")
def delete_card(card_id: int):
    conn = db.connect()
    try:
        cur = conn.execute("DELETE FROM cards WHERE id=?", (card_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Không tìm thấy thẻ")
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/import", status_code=201)
def import_cards(body: ImportIn):
    """Nhập nhanh nhiều thẻ, định dạng mỗi dòng: câu hỏi | câu trả lời."""
    lines = [ln for ln in body.text.splitlines() if ln.strip()]
    conn = db.connect()
    try:
        deck_id = db.get_or_create_deck(conn, body.deck_name)
        added = skipped = 0
        for ln in lines:
            if "|" not in ln:
                skipped += 1
                continue
            front, back = ln.split("|", 1)
            if not front.strip() or not back.strip():
                skipped += 1
                continue
            db.add_card(conn, deck_id, front, back)
            added += 1
        return {"deck_id": deck_id, "added": added, "skipped": skipped}
    finally:
        conn.close()


# ----------------------------- ôn tập -----------------------------
@app.get("/api/study")
def study(deck_id: int | None = None, limit: int = 20, today: str | None = None):
    """Trả về các thẻ đến hạn, xếp thẻ quá hạn lâu nhất lên đầu."""
    try:
        d = date.fromisoformat(today) if today else date.today()
    except ValueError:
        raise HTTPException(422, "Ngày không hợp lệ")
    conn = db.connect()
    try:
        return [dict(r) for r in db.due_cards(conn, deck_id, limit, d)]
    finally:
        conn.close()


@app.post("/api/review")
def review(body: ReviewIn):
    conn = db.connect()
    try:
        card = conn.execute("SELECT * FROM cards WHERE id=?", (body.card_id,)).fetchone()
        if not card:
            raise HTTPException(404, "Không tìm thấy thẻ")

        state = sm2.CardState(
            ef=card["ef"], reps=card["reps"], interval=card["interval"],
            due=date.fromisoformat(card["due"]), lapses=card["lapses"],
        )
        q = sm2.GRADE_MAP[body.grade]
        new = sm2.review(state, q, date.today())

        with conn:  # 1 transaction: cập nhật thẻ + ghi log
            db.update_card_schedule(
                conn, card["id"], new.ef, new.reps, new.interval, new.due, new.lapses)
            db.log_review(
                conn, card["id"], body.grade, q, card["interval"], new.interval, new.ef)

        return {
            "next_due": new.due.isoformat(),
            "interval": new.interval,
            "ef": new.ef,
            "reps": new.reps,
            "lapses": new.lapses,
        }
    finally:
        conn.close()


# ----------------------------- thống kê -----------------------------
@app.get("/api/stats")
def stats():
    conn = db.connect()
    try:
        s = db.review_stats(conn)
        s["forecast"] = db.forecast(conn, 14)
        return s
    finally:
        conn.close()


# ----------------------------- UI -----------------------------
@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/static/index.html")


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
