---
section: project
updated: 2026-12-25
verified_commit: 767fa19
---

## One-liner
Bot giao dịch Binance USDⓈ-M Futures có AI duyệt lệnh, hiện chỉ chạy bằng tiền ảo để đo xem có lợi thế thật hay không.

## Short
Mỗi 15 phút code quét 30 altcoin tìm tín hiệu; hội đồng AI chỉ được duyệt hoặc bỏ; code tính khối lượng và chặn rủi ro (1%/lệnh, tổng 6%, dừng ngày 6%, tối đa 5x). Bot tiền thật tạm dừng đến 2027-01-15 sau 18 lệnh lỗ 7,39 USDT; các nhánh paper chạy 24/7 để thu bằng chứng. Dashboard riêng hiện vốn, lệnh và lý do của AI.

## Long
Dự án cá nhân của owner: thử xem một LLM rẻ có thể giao dịch futures có lời với 100 USDT hay không, mà không để rủi ro vượt kiểm soát. LLM chỉ đề xuất; toàn bộ khối lượng, đòn bẩy (5x isolated) và giới hạn lỗ do code quyết định.

Không bán, không có khách hàng. Chi phí vận hành: LLM qua OpenRouter (~0.15 USD/tháng với model rẻ nhất) và một phần server dùng chung.

Repo còn chứa hai app cũ: `apps/p2p-dashboard` (Next.js) và `apps/chart-sync`.

## Market
- Không thương mại hoá; công cụ cá nhân.

## Links
| Name | URL |
|---|---|
| Dashboard | trade.brandondev.online (đăng nhập tại /login) |
| Health | https://trade.brandondev.online/health |
| Repo | https://github.com/Brandon-35/trading-bot |
