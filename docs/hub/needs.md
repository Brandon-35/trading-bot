---
section: needs
updated: 2026-12-24
verified_commit: 9680674
---

| Id | What only the founder can do | Exact step | Blocks | Issue |
|---|---|---|---|---|
| N1 | Bật lại quyền "Enable Futures" cho API key Binance (2026-12-21: `enableFutures=false`, mọi lệnh trả −2015) | Binance → API Management → key của bot → Edit restrictions → tick Enable Futures (giữ IP restrict, rút tiền tắt) | bot live vào lệnh | #23 |
| N2 | Đồng ý mở lại bot tiền thật (`--clear-halt`) với trần mới | trả lời "OK mở bot" trên Discord/session | bot live chạy lại | #23 |
| N3 | Nạp 200 USD khi quyết định mở lại tiền thật (Claude không nạp, không rút, không tạo key) | chỉ làm sau 2027-01-15 và khi bảng quyết định đạt ngưỡng G2 | bot live chạy lại | - |
| N4 | Không có việc gì cần làm với Polymarket: không nạp tiền, không mở tài khoản. Nghiên cứu kết luận nên coi Polymarket từ Việt Nam là bị cấm; paper chỉ để đo chiến lược | đọc mục 4 của `docs/research/2026-12-24-polymarket-va-chien-luoc.md`; chỉ xét lại nếu pháp luật thay đổi | tiền thật trên Polymarket (đang đóng) | - |
| N5 | Theo dõi ngày Bộ Tài chính cấp phép sàn tài sản mã hóa đầu tiên: 6 tháng sau ngày đó, giao dịch trên sàn nước ngoài (kể cả bot Binance) có thể bị phạt hành chính 15–25 triệu đồng với cá nhân (Nghị định 284/2026, theo tài liệu nghiên cứu mục 4b; chưa đối chiếu công báo) | khi có tin cấp phép, báo cho phiên Claude để tính lại mốc | quyết định mở lại bot Binance | - |
