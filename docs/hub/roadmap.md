---
section: roadmap
updated: 2026-12-25
verified_commit: 1b03757
---

| Id | Type | Date | Metric | Threshold | Status |
|---|---|---|---|---|---|
| M1 | milestone | 2026-11-27 | đường lệnh live (SL/TP, flatten, restart) | 6/6 PASS | open |
| M2 | milestone | 2026-11-30 | bot live chạy 24/7 với 100 USDT | container chạy, 0 vị thế không SL | dropped |
| G1 | gate | 2026-12-31 | profit factor sau phí + LLM, 40 lệnh | ≥ 1.2 (bot thật dừng sau 18 lệnh, thay bằng G2) | dropped |
| K1 | kill | 2026-12-31 | vốn | < 70 USDT → dừng hẳn (thay bằng sàn 8 USDT, D15) | dropped |
| G2 | gate | 2027-01-15 | mở lại tiền thật: số lệnh paper đã đóng và trung bình R của nhánh định dùng | ≥ 30 lệnh và ≥ +0,10R/lệnh; không đạt thì tiếp tục paper. Đây là mức tối thiểu: không có lợi thế vẫn qua được khoảng 35% số lần (`docs/backtest/2026-12-25-kiem-lai-loi-the.md`) | open |
| K2 | kill | 2027-01-15 | chiến lược paper Polymarket (`fair`, `cheap`) | sau 30 lệnh trung bình < 0R hoặc sụt giảm ≥ 15% → dừng nhánh đó | open |
