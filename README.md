# 🧠 Ôn Thi (on-thi)

Ứng dụng web **ôn tập lặp lại ngắt quãng** (spaced repetition) — học đúng thứ cần học vào đúng ngày cần ôn, thay vì học vẹt. Dữ liệu trong một file SQLite. Không AI, không tài khoản, không mạng.

> Thuật toán **SM-2** (SuperMemo 2, Woźniak 1990) — nền tảng mà [Anki](https://github.com/ankitects/anki) dùng trong nhiều năm. Công thức được cài đặt lại từ mô tả công khai và có test cho từng bước.

## Tính năng

- 🎴 **Ôn theo lịch SM-2**: nút Quên / Khó / Được / Dễ như Anki
- 🗂️ Nhiều bộ thẻ, **nhập nhanh** hàng loạt (`câu hỏi | câu trả lời`)
- 📈 Thống kê: lượt ôn hôm nay / 7 ngày, **tỉ lệ nhớ**, dự báo 14 ngày tới
- 🗄️ Ghi **review log** từng lần trả lời — nền tảng để sau này nâng cấp lên FSRS từ chính dữ liệu của bạn
- 🧮 Logic thuật toán tách riêng (`sm2.py`), hàm thuần, test độc lập không cần server

## Cài & chạy

```bash
pip install -r requirements.txt
uvicorn on_thi.main:app --reload --port 8100
```

Mở http://localhost:8100 — API docs ở http://localhost:8100/docs

Chạy test (gồm test công thức SM-2 + test API):

```bash
pip install -r requirements-dev.txt
pytest -q
```

## Cách SM-2 hoạt động

```
EF ban đầu = 2.5, sàn 1.3
I(1) = 1 ngày · I(2) = 6 ngày · I(n) = I(n-1) × EF
EF' = EF + (0.1 − (5−q) × (0.08 + (5−q) × 0.02))
q < 3 (quên) → ôn lại sau 1 ngày, học lại từ I(1), EF không đổi bởi bước reset
```

| Nút | q | Ý nghĩa |
|---|---|---|
| Quên | 0 | quên hẳn → mai ôn lại |
| Khó | 3 | nhớ chật vật → EF giảm |
| Được | 4 | nhớ bình thường → EF giữ nguyên |
| Dễ | 5 | quá dễ → EF tăng, giãn nhanh hơn |

Ví dụ dải khoảng cách với nút "Được": **1 → 6 → 15 → 37 → 93 → …** ngày.

## Database

```sql
decks(id, name UNIQUE, created_at)
cards(id, deck_id FK, front, back, ef, reps, interval, due, lapses, created_at)
reviews(id, card_id FK, reviewed_at, day, grade, q,
        old_interval, new_interval, new_ef)   -- nhật ký từng lần ôn
```

## Cấu trúc

```
on_thi/
  sm2.py       # thuật toán SM-2 (hàm thuần)
  db.py        # schema + truy vấn
  main.py      # API FastAPI + phục vụ UI
  static/      # giao diện ôn tập
tests/
  test_sm2_api.py
```

## Gợi ý mở rộng

- Thêm chế độ gõ đáp án để tự chấm trước khi bấm nút
- Xuất/nhập bộ thẻ CSV để chia sẻ với bạn cùng lớp
- Nâng cấp scheduler lên **FSRS** dùng chính bảng `reviews`
- PWA để ôn offline trên điện thoại

## Giấy phép

MIT
