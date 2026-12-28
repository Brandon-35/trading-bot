---
section: changelog
updated: 2026-12-29
verified_commit: 27d47c2
---

## 0.1.0 — 2026-11-27
- 2026-12-29: deploy dashboard lên production lúc 02:33 ICT (`6d6a490` → `27d47c2`), gồm các thay đổi dashboard ngày 25/12. Đã kiểm: `/health` 200, đăng nhập được, trang tổng quan và bảng so sánh bot hiển thị đúng ở 390 và 1280 px, 0 lỗi console. Bot tiền thật vẫn dừng; ba nhánh paper Binance không khởi động lại, vẫn chạy image cũ.
- 2026-12-25: kiểm lại tín hiệu `pullback` với danh sách coin đúng từng ngày: 6.643 lệnh, −0,009R, lợi thế cũ là do thiên lệch chọn coin; khuyến nghị không mở lại tiền thật ngày 15/01/2027. Bản tin paper có kết luận rõ và xác suất do may rủi. Dashboard thêm dòng quyết định, nhánh Hyperliquid, sửa trang Hệ thống đang ghi sai là bot tiền thật LIVE.
- 2026-12-24: thêm mảng paper Polymarket (chỉ đọc, không có lệnh thật): engine paper không phụ thuộc sàn, hai chiến lược `fair` và `cheap` có backtest trên dữ liệu thật, chạy paper trên dev-brandon với trần rủi ro của bot thật, bản tin Discord mỗi sáng. Bot tiền thật tạm dừng đến 2027-01-15 (D17–D20); ba nhánh paper Binance chạy lại để thu dữ liệu. Bảng quyết định: `docs/backtest/2026-12-24-polymarket.md`.
- 2026-12-21 (#23): bot tiền thật chạy v2 (tín hiệu + hội đồng AI duyệt). Trần cứng 1%/lệnh (2% khi biến động), 5x, dừng ngày 6% tính cả lệnh sắp vào, sàn 8 USDT. Cảnh báo Discord: bot ngừng chạy >2 giờ, chạy lại, ví <15 USDT, credit AI <$0,50, nhắc dừng mỗi 6 giờ. Báo cáo ngày có số lệnh đóng và tỷ lệ thắng. Hội đồng AI đọc thêm Polymarket, perp Hyperliquid/Bybit/OKX, Deribit DVOL, tin Binance (chỉ đọc). Thêm nhánh tiền ảo `paper-hyperliquid`. Giới hạn RAM cho mọi container. Backtest 720 ngày (`docs/backtest/2026-12-21-volatility.md`): chế độ biến động không tăng lợi thế (+0,083R so với +0,105R), chỉ tăng cả lãi (+102% lên +133%) lẫn sụt giảm (30,7% lên 40,8%); giữ 2% theo yêu cầu owner. Ngoại lệ D16 đến 23:59 ICT 21/12.
- 2026-12-19 (#23, deploy 2026-12-21 12:40 ICT): sửa lỗi bot nhận nhầm lệnh của chính nó là lệnh tay (BNB 02/12, −1,85 USDT); hội đồng AI bị cắt JSON do token suy nghĩ (95% lần chạy hỏng); tính khối lượng theo giá mới thay vì giá trước khi gọi AI; lý do đóng SL/TP ghi đúng; báo cáo 8:00 và dashboard hiện trạng thái dừng hẳn cùng vốn thật.
- 2026-11-28: bot tiền thật chế độ mạnh (owner yêu cầu): rủi ro 10%/lệnh, 10x isolated, dừng ngày 20%, 10 cặp. Thêm chặn stop quá gần giá thanh lý.
- 2026-11-28: bot tiền thật build lại bản mới (owner đồng ý). Thông báo đưa số tiền lãi/lỗ (USDT ≈ VND) lên tiêu đề; bot tiền thật báo khi sàn tự đóng lệnh SL/TP; tóm tắt 8:00 ghi lãi/lỗ 24 giờ.
- 2026-11-28: mọi AI chuyển sang `deepseek/deepseek-v4.1-flash-1017` (owner chốt). Thông báo Discord thành thẻ màu tiếng Việt; AI viết lý do bằng tiếng Việt.
- Dashboard trên điện thoại: thanh tab dưới đáy, sheet "Thêm", bảng thành thẻ, nút ≥ 44px. Tab "Hệ thống" nhúng báo cáo hệ thống (nguồn `bot/trader/static/report.html`). Nút USDT | VND, tỉ giá trung vị P2P mua/bán của Binance, cache 10 phút. Số định dạng vi-VN.
- Bot LLM Binance USDⓈ-M: risk engine, broker Binance + paper, tin tức RSS, Discord, tự chọn LLM, OpenRouter.
- Dashboard đọc-only có Basic auth.
- Dashboard: trang đăng nhập thay Basic auth (cookie HttpOnly, SameSite=Strict, Secure, 7 ngày; sai mật khẩu chờ 1 s; chặn POST khác origin). Cảnh báo Discord vào kênh #trading-bot của BrandonTa Lab.
- Sau deploy: hội đồng AI giờ nhận dữ liệu phái sinh + Fear & Greed; bỏ qua setup không đủ vốn tối thiểu (5 USDT) trước khi gọi AI. Lưu ý: với 18,7 USDT, coin biến động mạnh (ATR 4h ~10%) không vào được lệnh.
- Chiến lược v2 chạy paper 2 nhánh (chỉ tín hiệu / hội đồng AI) trên 30 altcoin; bot tiền thật vẫn chạy v1. Backtest 720 ngày: pullback 4h +0,127R/lệnh sau phí (30 cặp), breakout 4h 10 cặp 1 năm −0,037R. Dashboard thêm tab Thử nghiệm v2 và Hội đồng AI.
- Dashboard v2: giao diện tiếng Việt màu Binance, logo + tên "Bot Giao Dịch", biểu đồ nến, vốn tính từ 2026-11-27 13:25 ICT (18.7392 USDT + 2 USD credit LLM), tab Tài khoản toàn vòng đời. Bot đồng bộ fills/income/vị thế vào SQLite; dashboard không giữ key Binance.
- Bot chỉ đụng vị thế và lệnh trigger có prefix của nó; không mở lệnh trên cặp đang có lệnh tay.
- Kiểm tra key live: khoá IP, rút tiền tắt, Futures bật.
