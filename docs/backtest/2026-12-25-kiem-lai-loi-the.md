# Kiểm lại lợi thế của bot Binance và độ tin cậy của ngưỡng 30 lệnh

Ngày chạy: 2026-12-25. Dữ liệu công khai, không có lệnh thật. Phục vụ quyết định ngày 15/01/2027.

## Kết luận

- **Không mở lại tiền thật ngày 15/01/2027, và không nạp 200 USD.** Tín hiệu `pullback` mà bot Binance dùng không có lợi thế khi tính đúng: 6.643 tín hiệu trong 5 năm, trung bình **−0,009R** mỗi lệnh (khoảng tin cậy 95%: −0,070 đến +0,057). Mức cần có +0,10R nằm ngoài khoảng này.
- Con số +0,127R trước đây sai lệch vì cách chọn coin: backtest cũ lấy 30 coin đang giao dịch nhiều nhất **hôm nay** rồi tính ngược về quá khứ, tức là đã biết trước coin nào sống và lớn lên. Bot thật không biết điều đó.
- Ngưỡng "30 lệnh, trung bình từ +0,10R" quá dễ: một chiến lược không có lợi thế vẫn qua được khoảng **35%** số lần nhờ may rủi. Qua ngưỡng này không có nghĩa là nên dùng tiền thật.

## Đã đo như thế nào

Lệnh: `cd bot && uv run python -m trader.edge_audit` (lần đầu tải dữ liệu khoảng 15 phút, các lần sau vài phút).

- Nguồn: kho công khai `data.binance.vision`, nến 4 giờ và phí funding từ 10/2021 đến 24/12/2026. 690 coin, gồm 164 coin đã ngừng giao dịch. Tải được từ dev-brandon, nơi API Binance trả lỗi 451.
- Mỗi ngày chỉ được chọn trong 30 coin có khối lượng lớn nhất của **ngày hôm trước**, giống bot thật.
- Trừ phí sàn và phí funding thật. Lối ra giống backtest cũ: cắt lỗ 2 ATR, chốt nửa ở 2R, phần còn lại dời stop theo giá.
- Khoảng tin cậy tính theo tuần, vì altcoin thường lên xuống cùng nhau nên nhiều lệnh trong một tuần không phải bằng chứng độc lập.
- Dữ liệu trước 07/12/2024 chưa từng dùng để chọn tín hiệu, nên là phép thử độc lập.

## Kết quả

| Cách tính | Số lệnh | Thắng | Trung bình | Khoảng tin cậy 95% |
|---|---|---|---|---|
| Danh sách coin hôm nay áp ngược về quá khứ, 07/12/2024–26/11/2026 (cách cũ, chỉ trừ phí sàn) | 1.866 | 35,9% | +0,104R | −0,027 đến +0,242 |
| Danh sách đúng từng ngày, cùng giai đoạn | 2.686 | 33,8% | +0,020R | −0,073 đến +0,116 |
| Danh sách đúng từng ngày, trước 07/12/2024 | 3.860 | 32,6% | −0,031R | −0,119 đến +0,054 |
| **Danh sách đúng từng ngày, toàn bộ** | **6.643** | **33,1%** | **−0,009R** | **−0,070 đến +0,057** |
| Một tài khoản, đúng trần của bot (3 vị thế, 2 cùng chiều) | 671 | 32,2% | −0,033R | −0,146 đến +0,084 |
| Như trên, thêm trượt giá 0,05% mỗi chiều | 671 | 32,2% | −0,045R | −0,159 đến +0,071 |

Dòng đầu là phép đối chiếu: công cụ mới với danh sách coin kiểu cũ ra gần đúng số cũ (1.883 lệnh, +0,127R). Vì vậy khác biệt nằm ở cách chọn coin, không phải ở công cụ.

Theo năm, một tài khoản: 2022 +0,073R, 2023 +0,010R, 2024 −0,126R, 2025 +0,010R, 2026 −0,070R. Không có năm nào nổi bật.

### Vốn 18,74 USDT và 200 USD không chạy cùng một chiến lược

Lệnh tối thiểu trên sàn là 5 USDT. Với 18,74 USDT và rủi ro 1%, bot chỉ vào được khi mức cắt lỗ hẹp hơn khoảng 3,7% giá.

| Mẫu | Số lệnh | Trung bình | Khoảng tin cậy 95% |
|---|---|---|---|
| Mô phỏng tài khoản 18,74 USDT, đúng trần của bot, bỏ lệnh dưới mức tối thiểu | 554 | +0,135R | −0,004 đến +0,281 |
| Lọc các lệnh có mức cắt lỗ từ 3,75% trở xuống trong mẫu 6.643 lệnh | 498 | +0,153R | −0,010 đến +0,322 |

Hai mẫu khác nhau vì ở dòng đầu, lệnh rộng bị bỏ qua không giữ chỗ của coin, nên bot vào được thêm một số lệnh hẹp sau đó.

Tài khoản nhỏ vì vậy cho kết quả tốt hơn hẳn tín hiệu nói chung, và trung bình trên mức +0,10R. Đây chưa phải bằng chứng đủ để dùng tiền thật: khoảng tin cậy vẫn chứa 0, và chênh lệch này chỉ được chú ý sau khi đã xem kết quả, chưa thử trên dữ liệu mới. Nạp 200 USD sẽ mở thêm các lệnh có mức cắt lỗ rộng, phần kéo trung bình chung xuống khoảng 0. Vì vậy kết quả paper với 18,74 USDT **không** dự báo được bot chạy với 200 USD.

## Ngưỡng 30 lệnh đáng tin đến đâu

Xác suất trung bình đạt từ +0,10R, lấy mẫu lại từ chính các lệnh ở trên:

| Lợi thế thật | 30 lệnh | 100 lệnh | 300 lệnh | 600 lệnh |
|---|---|---|---|---|
| 0 (không có lợi thế) | 35% | 25% | 12% | 5% |
| +0,10R | 49% | 49% | 50% | 49% |
| +0,20R | 63% | 75% | 88% | 95% |

Với hợp đồng Polymarket giá rẻ, tính trực tiếp từ giá mua (giả sử không có lợi thế):

| Giá vốn một cổ phần | Qua ngưỡng nhờ may, 30 lệnh | 100 lệnh | Số lệnh thắng cần trong 30 lệnh để may rủi dưới 5% |
|---|---|---|---|
| 0,05 | 45% | 38% | 5 |
| 0,10 | 35% | 42% | 7 |
| 0,20 | 39% | 35% | 11 |
| 0,30 | 41% | 29% | 14 |

## Đề xuất ngưỡng chặt hơn (cần owner chốt, chưa thay D18)

Giữ "30 lệnh, trung bình từ +0,10R" làm điều kiện **tối thiểu để xem xét**. Chỉ dùng tiền thật khi có thêm cả hai điều sau:

1. Kiểm lại bằng `edge_audit` (danh sách coin đúng từng ngày) cho cận dưới của khoảng tin cậy trên 0. Hiện tại `pullback` không đạt.
2. Kết quả paper có xác suất do may rủi dưới 5%. Bản tin Discord mỗi sáng đã ghi con số này cho hai nhánh Polymarket khi có từ 10 lệnh.

Bot vào khoảng 11 lệnh mỗi tháng khi đủ vốn, nên riêng paper cần nhiều năm mới phân biệt được lợi thế +0,10R với may rủi. Backtest làm đúng cách cho câu trả lời nhanh hơn nhiều.

## Giới hạn

- Hội đồng AI không backtest được (AI có thể đã biết giá quá khứ). Nó chỉ được bỏ bớt lệnh, nên muốn có lãi nó phải chọn đúng từ một tập lệnh trung bình bằng 0. Chưa có bằng chứng là nó làm được: 1 lệnh paper đóng, −1,02R (số ngày 24/12).
- Bộ lọc đám đông (funding cùng tỉ lệ long/short) không mô phỏng được vì không có lịch sử tỉ lệ này.
- Giá vào là giá đóng nến; bot thật vào muộn hơn vài phút.
- Kho dữ liệu không ghi loại tài sản, nên cổ phiếu và hàng hoá token hoá được loại theo dấu hiệu khối lượng cuối tuần tụt mạnh; có thể sót hoặc loại nhầm vài mã.
- Coin ngừng giao dịch được tính thoát ở giá khớp cuối cùng, thực tế có thể tệ hơn.
