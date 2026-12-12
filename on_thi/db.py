"""on_thi.db — schema + thao tác SQLite.

Có bảng `reviews` ghi lại TỪNG lần trả lời (review log) như Anki/Firefly —
nhờ đó về sau có thể huấn luyện các lịch thông minh hơn (FSRS) từ chính dữ
liệu của bạn, hoặc đơn giản là xem lại lịch sử học.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS decks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL UNIQUE,
    created_at TEXT    NOT NULL DEFAULT (date('now','localtime'))
);

CREATE TABLE IF NOT EXISTS cards (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id    INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    front      TEXT    NOT NULL,
    back       TEXT    NOT NULL,
    ef         REAL    NOT NULL DEFAULT 2.5,
    reps       INTEGER NOT NULL DEFAULT 0,
    interval   INTEGER NOT NULL DEFAULT 0,
    due        TEXT    NOT NULL DEFAULT (date('now','localtime')),
    lapses     INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL DEFAULT (date('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_cards_due ON cards(deck_id, due);

CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id     INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    reviewed_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    day         TEXT    NOT NULL DEFAULT (date('now','localtime')),
    grade       TEXT    NOT NULL,              -- lai | kho | duoc | de
    q           INTEGER NOT NULL,              -- 0..5 sau khi map
    old_interval INTEGER NOT NULL,
    new_interval INTEGER NOT NULL,
    new_ef      REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reviews_day ON reviews(day);
"""


def db_path() -> Path:
    return Path(os.environ.get("ONTHI_DB", "data/onthi.db"))


def connect() -> sqlite3.Connection:
    path = db_path()
    if path.parent and str(path.parent) != ".":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


# ----------------------------- decks -----------------------------
def add_deck(conn, name: str) -> int:
    cur = conn.execute("INSERT INTO decks(name) VALUES (?)", (name.strip(),))
    conn.commit()
    return cur.lastrowid


def get_or_create_deck(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM decks WHERE name = ?", (name.strip(),)).fetchone()
    if row:
        return row["id"]
    return add_deck(conn, name)


def list_decks(conn) -> list[sqlite3.Row]:
    return list(conn.execute(
        """SELECT d.*,
                  COUNT(c.id) AS total,
                  SUM(CASE WHEN c.due <= date('now','localtime') THEN 1 ELSE 0 END) AS due_now
             FROM decks d LEFT JOIN cards c ON c.deck_id = d.id
            GROUP BY d.id ORDER BY d.id"""))


# ----------------------------- cards -----------------------------
def add_card(conn, deck_id: int, front: str, back: str) -> int:
    cur = conn.execute(
        "INSERT INTO cards(deck_id, front, back) VALUES (?,?,?)",
        (deck_id, front.strip(), back.strip()),
    )
    conn.commit()
    return cur.lastrowid


def due_cards(conn, deck_id: int | None = None, limit: int = 50, today: date | None = None):
    today = (today or date.today()).isoformat()
    sql = """SELECT c.*, d.name AS deck FROM cards c JOIN decks d ON d.id = c.deck_id
              WHERE c.due <= ?"""
    args: list = [today]
    if deck_id:
        sql += " AND c.deck_id = ?"
        args.append(deck_id)
    sql += " ORDER BY c.due, c.id LIMIT ?"
    args.append(limit)
    return list(conn.execute(sql, args))


def all_cards(conn, deck_id: int | None = None):
    if deck_id:
        return list(conn.execute(
            "SELECT c.*, d.name AS deck FROM cards c JOIN decks d ON d.id=c.deck_id WHERE c.deck_id=? ORDER BY c.id",
            (deck_id,)))
    return list(conn.execute(
        "SELECT c.*, d.name AS deck FROM cards c JOIN decks d ON d.id=c.deck_id ORDER BY c.id"))


def update_card_schedule(conn, card_id: int, ef: float, reps: int, interval: int,
                         due: date, lapses: int) -> None:
    conn.execute(
        "UPDATE cards SET ef=?, reps=?, interval=?, due=?, lapses=? WHERE id=?",
        (ef, reps, interval, due.isoformat(), lapses, card_id),
    )


def log_review(conn, card_id: int, grade: str, q: int, old_interval: int,
               new_interval: int, new_ef: float) -> None:
    conn.execute(
        """INSERT INTO reviews(card_id, grade, q, old_interval, new_interval, new_ef)
           VALUES (?,?,?,?,?,?)""",
        (card_id, grade, q, old_interval, new_interval, new_ef),
    )


# ----------------------------- thống kê -----------------------------
def forecast(conn, days: int = 14) -> list[tuple[str, int]]:
    """Số thẻ đến hạn mỗi ngày trong `days` ngày tới."""
    out = []
    today = date.today()
    for i in range(days):
        d = (today + timedelta(days=i)).isoformat()
        n = conn.execute(
            "SELECT COUNT(*) FROM cards WHERE due = ?", (d,)
        ).fetchone()[0]
        out.append((d, n))
    return out


def review_stats(conn) -> dict:
    today = date.today().isoformat()
    week_ago = (date.today() - timedelta(days=6)).isoformat()
    total = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    today_n = conn.execute("SELECT COUNT(*) FROM reviews WHERE day=?", (today,)).fetchone()[0]
    week_n = conn.execute(
        "SELECT COUNT(*) FROM reviews WHERE day>=?", (week_ago,)).fetchone()[0]
    correct = conn.execute("SELECT COUNT(*) FROM reviews WHERE q>=3").fetchone()[0]
    by_day = list(conn.execute(
        """SELECT day, COUNT(*) AS n, SUM(CASE WHEN q>=3 THEN 1 ELSE 0 END) AS ok
             FROM reviews WHERE day >= ? GROUP BY day ORDER BY day""",
        ((date.today() - timedelta(days=20)).isoformat(),)))
    return {
        "total": total,
        "today": today_n,
        "week": week_n,
        "accuracy": round(correct * 100.0 / total, 1) if total else 0.0,
        "by_day": by_day,
    }
