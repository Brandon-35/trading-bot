---
section: features
updated: 2026-12-25
verified_commit: 1b03757
---

| Surface | Feature | Status | Since |
|---|---|---|---|
| bot | Chu kỳ 1h: snapshot giá + ATR/RSI/EMA 15m/1h/4h + funding gửi LLM | shipped | 2026-11-27 |
| bot | Tin crypto 12h gần nhất (Cointelegraph, Decrypt, The Block) trong snapshot | shipped | 2026-11-27 |
| bot | Risk engine: 2%/lệnh, SL 0.5–3×ATR, R:R ≥ 1.5, tối đa 2 vị thế, dừng ngày 6%, dừng hẳn < 70 USDT | shipped | 2026-11-27 |
| bot | Lệnh market + SL/TP trên sàn, lỗi đặt SL thì đóng ngay, đối chiếu sàn mỗi 20 s | shipped | 2026-11-27 |
| bot | Tự chọn LLM theo key có sẵn (OpenAI, Anthropic, z.ai, Moonshot, OpenRouter) | shipped | 2026-11-27 |
| bot | Paper broker + arena nhiều model | shipped | 2026-11-27 |
| alerts | Báo động Discord webhook: thẻ màu tiếng Việt, số tiền lãi/lỗ (USDT + ≈ VND) ngay tiêu đề; bot tiền thật báo cả lệnh sàn tự đóng (SL/TP); tóm tắt 24 giờ | shipped | 2026-11-28 |
| dashboard | Trang vốn, vị thế, lệnh, quyết định LLM, chi phí (trang đăng nhập, phiên 7 ngày, nút đăng xuất) | shipped | 2026-11-27 |
| dashboard | Giao diện v2 tiếng Việt màu Binance: biểu đồ nến + điểm vào/ra của bot, đường giá trị vốn (vốn đầu + credit LLM), lời/lỗ theo ngày, vị thế realtime, lịch sử lệnh, quyết định LLM | shipped | 2026-11-27 |
| dashboard | Tab Tài khoản: lời/lỗ toàn bộ vòng đời Futures (file xuất Binance từ 2019 + API), theo tháng, theo cặp | shipped | 2026-11-27 |
| bot | Chỉ quản lý vị thế/lệnh của chính bot (clientOrderId `x-cvBPrNm9`); lệnh tay không bị đụng | shipped | 2026-11-27 |
| bot | Chạy tiền thật (service `live`): tạm dừng đến 2027-01-15 (D17) | shipped | 2026-11-27 |
| bot | Bộ backtest có phí (`python -m trader.backtest`), 4 loại tín hiệu, cổng lợi thế ≥ +0,10R | shipped | 2026-11-27 |
| bot | v2: quét 30 altcoin mỗi 15 phút, tín hiệu pullback 4h, lọc đám đông (funding + long/short); chạy paper | shipped | 2026-11-27 |
| bot | Hội đồng AI: 3 phân tích → bull/bear tranh luận → lead DeepSeek chốt, trần $0,10/ngày; chạy paper | shipped | 2026-11-27 |
| bot | Quản lý vốn v2: 1%/lệnh đến khi chứng minh lợi thế rồi 2%, tổng rủi ro ≤ 6%, thanh lý xa ≥ 2× SL, chốt nửa 2R + trailing | shipped | 2026-12-21 |
| dashboard | Tab "Thử nghiệm v2" (so sánh 2 nhánh paper) và "Hội đồng AI" (biên bản tranh luận) | shipped | 2026-11-27 |
| dashboard | Giao diện điện thoại: 6 tab (Lịch sử và Thử nghiệm có mục con), thanh tab dưới đáy + bảng thành thẻ; tab "Hệ thống" (báo cáo đầy đủ); quy đổi VND theo tỉ giá Binance P2P (`/api/fx`); số định dạng vi-VN | shipped | 2026-11-27 |
| bot | Tự vá lệnh chưa có mã khi đồng bộ; cảnh báo Discord khi hội đồng AI lỗi | shipped | 2026-12-21 |
| dashboard | Thẻ "ĐANG DỪNG HẲN" khi vốn dưới sàn | shipped | 2026-12-21 |
| paper | Engine paper không phụ thuộc sàn (`paperx.py`): khớp theo sổ lệnh thật, trần rủi ro lấy từ `risk.CAPS`, chiến lược không được đặt khối lượng | shipped | 2026-12-24 |
| paper | Polymarket chỉ đọc (`polymarket.py`): thông tin thị trường, sổ lệnh, lịch sử giá, lệnh khớp; không có key, ví hay lệnh thật; chữ từ thị trường được làm sạch trước khi lưu hoặc gửi | shipped | 2026-12-24 |
| paper | Hai chiến lược Polymarket chạy paper trên dev-brandon: `fair` (định giá coin theo mô hình) và `cheap` (mua phía giá rẻ), mỗi nhánh 200 USD ảo | shipped | 2026-12-24 |
| paper | Backtest Polymarket trên dữ liệu thật (`pm_backtest.py fair|cheap|fills`), kết quả ở `docs/backtest/2026-12-24-polymarket.md` | shipped | 2026-12-24 |
| paper | Bản tin Discord mỗi sáng 8:00 bằng tiếng Việt: lãi lỗ theo R, số lệnh, sụt giảm; không nhắc tên ai | shipped | 2026-12-24 |
| paper | Bản tin Polymarket có kết luận theo luật G2/K2, ngày dự kiến đủ 30 lệnh, lãi lỗ theo USD, trung bình theo tiền và xác suất do may rủi; `--report` in ra màn hình | shipped | 2026-12-25 |
| bot | Kiểm lại lợi thế tín hiệu (`python -m trader.edge_audit`): coin đúng từng ngày kể cả coin đã huỷ niêm yết, phí funding, trần của bot, khoảng tin cậy theo tuần | shipped | 2026-12-25 |
| dashboard | Tab Thử nghiệm: dòng kết luận cho 15/01/2027 và nhánh giá Hyperliquid; tab Hệ thống sửa đúng trạng thái và trần rủi ro (chờ deploy production) | building | - |
