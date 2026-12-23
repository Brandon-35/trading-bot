---
section: needs
updated: 2026-12-24
verified_commit: 3fea5b1
---

| Id | What only the founder can do | Exact step | Blocks | Issue |
|---|---|---|---|---|
| N1 | Bật lại quyền "Enable Futures" cho API key Binance (2026-12-21: `enableFutures=false`, mọi lệnh trả −2015) | Binance → API Management → key của bot → Edit restrictions → tick Enable Futures (giữ IP restrict, rút tiền tắt) | bot live vào lệnh | #23 |
| N2 | Đồng ý mở lại bot tiền thật (`--clear-halt`) với trần mới | trả lời "OK mở bot" trên Discord/session | bot live chạy lại | #23 |
| N3 | Nạp 200 USD khi quyết định mở lại tiền thật (Claude không nạp, không rút, không tạo key) | chỉ làm sau 2027-01-15 và khi bảng quyết định đạt ngưỡng G2 | bot live chạy lại | - |
| N4 | Nếu muốn dùng tiền thật trên Polymarket: tự đọc mục pháp lý trong `docs/research/2026-12-24-polymarket-va-chien-luoc.md` và tự quyết định; cả hai server đều bị Polymarket chặn IP | không có bước nào cho đến khi paper đạt ngưỡng | tiền thật trên Polymarket | - |
