"""on_thi.sm2 — thuật toán lặp lại ngắt quãng SM-2 (SuperMemo 2 / nền tảng Anki).

Công thức gốc (P. Woźniak, 1990) — cài đặt lại từ mô tả công khai:
    EF(0) = 2.5
    I(1)  = 1 ngày,  I(2) = 6 ngày,  I(n) = I(n-1) * EF
    EF'   = EF + (0.1 - (5-q) * (0.08 + (5-q) * 0.02)),  q ∈ [0..5]
    EF'   ≥ 1.3
    q < 3 -> học lại từ đầu (I(1)=1, I(2)=6), giữ nguyên EF.

Hàm thuần, không I/O — dễ test và tái dùng cho bất kỳ giao diện nào.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

MIN_EF = 1.3
DEFAULT_EF = 2.5


@dataclass
class CardState:
    """Trạng thái lịch ôn của một thẻ."""
    ef: float = DEFAULT_EF          # ease factor
    reps: int = 0                   # số lần trả lời đúng liên tiếp (>=3)
    interval: int = 0               # khoảng cách hiện tại (ngày)
    due: date | None = None         # ngày đến hạn
    lapses: int = 0                 # số lần quên (q<3)


def update_ef(ef: float, q: int) -> float:
    """Cập nhật ease factor theo chất lượng trả lời q (0..5). Sàn MIN_EF."""
    new = ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    return max(MIN_EF, round(new, 4))


def next_interval(reps: int, interval: int, ef: float, q: int) -> int:
    """Khoảng cách (ngày) tới lần ôn kế tiếp theo SM-2."""
    if q < 3:
        return 1                      # quên -> ôn lại vào ngày mai
    if reps == 0:
        return 1                      # I(1)
    if reps == 1:
        return 6                      # I(2)
    return max(1, round(interval * ef))


def review(state: CardState, q: int, today: date | None = None) -> CardState:
    """Áp dụng một lần trả lời q (0..5), trả về trạng thái mới."""
    today = today or date.today()
    q = max(0, min(5, q))
    new_ef = update_ef(state.ef, q)

    if q < 3:
        new = CardState(
            ef=new_ef,
            reps=0,
            interval=1,
            due=today + timedelta(days=1),
            lapses=state.lapses + 1,
        )
    else:
        reps = state.reps + 1
        interval = next_interval(state.reps, state.interval, state.ef, q)
        new = CardState(
            ef=new_ef,
            reps=reps,
            interval=interval,
            due=today + timedelta(days=interval),
            lapses=state.lapses,
        )
    return new


# Nút bấm kiểu Anki -> q cho SM-2:
GRADE_MAP = {
    "lai": 0,   # Again / quên hẳn
    "kho": 3,   # Hard
    "duoc": 4,  # Good
    "de": 5,    # Easy
}
