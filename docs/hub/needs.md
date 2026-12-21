---
section: needs
updated: 2026-12-21
verified_commit: f5c824d
---

| Id | What only the founder can do | Exact step | Blocks | Issue |
|---|---|---|---|---|
| N1 | Bật lại quyền "Enable Futures" cho API key Binance (2026-12-21: `enableFutures=false`, mọi lệnh trả −2015) | Binance → API Management → key của bot → Edit restrictions → tick Enable Futures (giữ IP restrict, rút tiền tắt) | bot live vào lệnh | #23 |
| N2 | Đồng ý mở lại bot tiền thật (`--clear-halt`) với trần mới | trả lời "OK mở bot" trên Discord/session | bot live chạy lại | #23 |
