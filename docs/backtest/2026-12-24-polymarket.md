# Polymarket: backtest hai chiến lược và bảng quyết định cho 15/01/2027

Ngày chạy: 2026-12-24. Tất cả là dữ liệu công khai, tiền ảo. Không có lệnh thật nào được đặt.
Nghiên cứu nền (phí, thanh khoản, pháp lý, các hướng khác): `docs/research/2026-12-24-polymarket-va-chien-luoc.md`.

## Tóm tắt

- Chưa có chiến lược nào đủ bằng chứng để dùng tiền thật. Hai chiến lược Polymarket cho kết quả backtest dương nhưng mẫu nhỏ, nên chỉ đủ điều kiện chạy paper.
- Mua "cửa trên" (giá 0,60–0,97) để ăn chắc: bị loại. Trên 7.284 lệnh mô phỏng, trung bình lỗ −0,07 đến −0,12R mỗi lệnh sau phí.
- Với 200 USD và trần rủi ro 1% (2 USD/lệnh), lệnh tối thiểu 5 cổ phần nên chỉ mua được phía có giá từ 0,40 trở xuống. Vì vậy cả hai chiến lược chỉ mua phía giá rẻ.
- Paper đang chạy trên dev-brandon từ 2026-12-24, mỗi chiến lược 200 USD ảo, tổng kết lên Discord mỗi sáng.

## Định nghĩa

- 1R = số tiền mất nếu lệnh thua hoàn toàn. Hợp đồng nhị phân không có cắt lỗ chắc chắn, nên 1R = toàn bộ tiền mua cộng phí. Thắng thì được (1 − giá vốn) / giá vốn R.
- Phí taker = số cổ phần × rate × giá × (1 − giá), rate lấy từ `feeSchedule` của từng thị trường (thể thao 0,05; crypto thường 0,01; địa chính trị 0). Người đặt lệnh chờ (maker) không mất phí.
- Trượt giá giả định: cộng 0,01 vào giá ghi nhận (bảng "slip 0,01"), và thử lại với 0,02.
- t: trị số thống kê của trung bình R. Dưới 2 nghĩa là chưa phân biệt được với may rủi.

## Chiến lược 1: định giá coin theo mô hình (`fair`)

Thị trường: "Will the price of Bitcoin/Ethereum/Solana/XRP be above $K on <ngày>?" (hết hạn 12:00 trưa giờ New York mỗi ngày, nguồn kết quả là Binance).
Cách làm: tính xác suất giá trên K bằng phân phối lognormal không xu hướng, dùng giá spot hiện tại và độ biến động thực tế 7 ngày. Trong 24 giờ cuối, nếu một phía đang rẻ hơn xác suất mô hình ít nhất 5 điểm sau phí và giá không quá 0,40 thì mua, giữ đến khi có kết quả. Mỗi sự kiện tối đa một lệnh.

Dữ liệu: 1.980 thị trường đã có kết quả trong 45 ngày (nến 5 phút của Polymarket chỉ lưu khoảng 45 ngày), giá spot nến 5 phút của OKX.
Lệnh: `cd bot && uv run python -m trader.pm_backtest fair --days 45`

| Ngưỡng lợi thế | Trượt giá | Số lệnh | Tỉ lệ thắng | Trung bình | t | Sụt giảm lớn nhất | Nửa đầu | Nửa sau |
|---|---|---|---|---|---|---|---|---|
| 0,03 | 0,01 | 96 | 26,0% | +0,379R | 1,32 | 18,5R | +0,649R | +0,109R |
| 0,03 | 0,02 | 85 | 23,5% | +0,074R | 0,31 | 20,0R | +0,319R | −0,165R |
| 0,05 (đang dùng) | 0,01 | 69 | 26,1% | +0,316R | 1,04 | 16,4R | +0,440R | +0,196R |
| 0,05 (đang dùng) | 0,02 | 61 | 24,6% | +0,219R | 0,76 | 18,0R | +0,493R | −0,046R |
| 0,08 | 0,01 | 39 | 17,9% | +0,065R | 0,16 | 13,0R | +0,070R | +0,061R |
| 0,12 | 0,01 | 15 | 33,3% | +0,702R | 0,95 | 5,0R | +1,779R | −0,239R |

Nhận xét: trung bình dương nhưng t chỉ khoảng 1, nửa sau yếu hơn nửa đầu, và chỉ cần trượt giá 0,02 là gần hoà. Sụt giảm 16–20R nghĩa là với 1%/lệnh có thể mất 16–20% vốn trước khi hồi. Kết luận: chưa chứng minh được lợi thế, đáng chạy paper vì sổ lệnh thật sẽ trả lời câu hỏi trượt giá.

## Chiến lược 2: mua phía giá rẻ (`cheap`)

Cách làm: trong 72 giờ trước ngày kết thúc, nếu giá một phía nằm trong dải cố định của nhóm thị trường thì mua, giữ đến khi có kết quả. Mỗi sự kiện một lệnh. Thị trường phải có khối lượng từ 10.000 USD.

Dữ liệu: 12.016 thị trường đã có kết quả trong 80 ngày, lấy mẫu theo quy tắc cố định (id chia hết cho 3, không chọn tay), nến 30 phút. 60% đầu theo thời gian dùng để chọn dải (train), 40% sau để kiểm tra (test).
Lệnh: `uv run python -m trader.pm_backtest cheap --days 80 --every 3`

Mỗi sự kiện chỉ tính một lệnh (một trận đấu có nhiều thị trường con liên quan nhau; paper cũng chỉ giữ một lệnh mỗi sự kiện). Tất cả nhóm, trượt giá 0,01:

| Dải giá | Train: lệnh | Train: trung bình | Train: t | Test: lệnh | Test: trung bình | Test: t |
|---|---|---|---|---|---|---|
| 0,03–0,10 | 950 | +0,378R | 2,96 | 955 | +0,337R | 2,61 |
| 0,10–0,20 | 1.285 | +0,319R | 4,58 | 1.079 | +0,192R | 2,60 |
| 0,20–0,30 | 1.905 | +0,249R | 6,18 | 1.374 | +0,129R | 2,76 |
| 0,30–0,40 | 1.857 | +0,095R | 3,03 | 1.227 | +0,046R | 1,22 |
| 0,40–0,60 | 4.559 | −0,044R | −3,02 | 1.816 | −0,041R | −1,79 |
| 0,60–0,80 | 2.518 | −0,124R | −9,06 | 1.822 | −0,081R | −5,19 |
| 0,80–0,97 | 1.531 | −0,087R | −7,46 | 1.413 | −0,071R | −6,28 |

Riêng hai nhóm đang chạy paper, trượt giá 0,01 (trong ngoặc: trượt giá 0,02):

| Nhóm, dải | Train: lệnh | Train: trung bình | Test: lệnh | Test: trung bình | Test: t |
|---|---|---|---|---|---|
| Thể thao 0,03–0,10 | 530 | +0,305R (+0,153R) | 393 | +0,878R (+0,655R) | 3,79 |
| Thể thao 0,10–0,20 | 787 | +0,219R (+0,148R) | 626 | +0,220R (+0,148R) | 2,26 |
| Phí 0 (địa chính trị) 0,20–0,30 | 82 | +0,753R | 139 | +0,304R | 1,99 |

Con số này quá đẹp nên đã kiểm tra lại. Giá lịch sử là giá ghi nhận của thị trường, không phải giá chắc chắn mua được. Lệnh `uv run python -m trader.pm_backtest fills --sample 300` lấy lệnh MUA khớp thật đầu tiên trong cùng khung thời gian và cùng dải giá, mỗi sự kiện một thị trường:

| Nhóm, dải | Thị trường | Có lệnh khớp thật | Trung bình trên lệnh khớp thật | t | Trung bình theo giá ghi nhận |
|---|---|---|---|---|---|
| Thể thao 0,03–0,10 | 300 | 186 | +1,810R | 3,73 | +1,133R |
| Thể thao 0,10–0,20 | 300 | 181 | +0,422R | 2,15 | +0,346R |
| Phí 0 (địa chính trị) 0,20–0,30 | 221 | 153 | +0,325R | 2,17 | +0,521R |
| Crypto 0,20–0,30 | 300 | 121 | +0,061R | 0,37 | +0,546R |

Nhận xét: khoảng một phần ba số lệnh mô phỏng không có lệnh khớp thật ở dải giá đó, tức giá ghi nhận có phần ảo. Nhóm crypto mất gần hết lợi thế khi tính bằng lệnh khớp thật nên bị loại. Thể thao và nhóm phí 0 vẫn dương với t từ 2,2 đến 3,7. Con số +1,81R của thể thao 0,03–0,10 dựa trên 186 lệnh với tỉ lệ thắng 18%, tức vài chục lệnh thắng lớn quyết định kết quả; không nên tin con số này cho đến khi paper lặp lại được. Dải đang chạy paper: thể thao 0,03–0,20 và phí 0 ở 0,20–0,30 (`CHEAP_RULES`).

Bị loại ngay từ bảng trên: mua cửa trên (0,60–0,97) lỗ đều ở mọi nhóm, t từ −5 đến −9. Ngoài ra với 200 USD thì 5 cổ phần giá 0,95 là 4,75 USD, vượt trần 2 USD/lệnh.

## Giới hạn của backtest

- Nghiên cứu bên ngoài không thống nhất với kết quả `cheap`: một nghiên cứu trên 588 triệu giao dịch thấy người mua dưới 10 cent lỗ 19,3 cent mỗi USD khi gộp mọi lệnh, nhưng lãi 4,1 cent khi gộp theo sự kiện, và không thấy thiên lệch này ở thể thao (tài liệu nghiên cứu, mục 5e). Vì vậy kết quả dương ở đây phải coi là giả thuyết cần paper kiểm chứng.
- Phần lớn thị trường thể thao có sổ lệnh gần như trống (trung vị chênh lệch mua bán 26 cent trên toàn bộ 60.428 thị trường). Paper chỉ vào lệnh ở thị trường có khối lượng từ 10.000 USD và chỉ khi giá chào bán thật nằm trong dải.

- Mẫu ngắn (45 và 80 ngày) vì Polymarket không lưu nến nhỏ lâu hơn. Không có giai đoạn thị trường khác để so.
- Chiến lược `cheap`: dải giá được chọn sau khi nhìn dữ liệu. Phần test và phần lệnh khớp thật giảm rủi ro này nhưng không xoá được.
- Không mô phỏng giới hạn số lệnh mở cùng lúc; R tính trên từng lệnh độc lập.
- Ngưỡng khối lượng 10.000 USD trong backtest tính trên khối lượng cuối cùng của thị trường; paper tính tại lúc vào lệnh, nên backtest có lẫn thị trường mà paper sẽ gặp quá sớm.
- Thị trường bị huỷ hoặc chia 50/50 không nằm trong mẫu.
- Chưa kiểm tra: độ sâu sổ lệnh trong quá khứ (API không có), phí rút/nạp, và rủi ro tranh chấp kết quả.

## Trần rủi ro của paper (giống bot thật)

Rủi ro 1% vốn mỗi lệnh, tổng rủi ro mở tối đa 6%, dừng trong ngày khi lỗ 6% tính cả lệnh sắp vào, tối đa 6 lệnh mới mỗi ngày, đòn bẩy 1x, dừng hẳn khi vốn còn 85 USD (cùng tỉ lệ 8/18,74 của bot thật). Chiến lược chỉ nêu "mua gì, giá tệ nhất chấp nhận"; khối lượng do engine tính và không bao giờ làm tròn lên mức tối thiểu.

## Bảng quyết định cho 2027-01-15

Cập nhật 2026-12-25: backtest của v2 trong bảng này đã được kiểm lại và **không còn đứng vững** (−0,009R trên 6.643 tín hiệu), xem `docs/backtest/2026-12-25-kiem-lai-loi-the.md`. Kết luận cho 15/01/2027: không mở lại tiền thật.

Mặc định (D18): không mở lại tiền thật nếu chưa có ít nhất 30 lệnh paper đã đóng với trung bình từ +0,10R mỗi lệnh.

Riêng Polymarket: câu trả lời cho tiền thật là KHÔNG, dù paper ra số nào, chừng nào vị trí pháp lý chưa đổi. Tài liệu nghiên cứu kết luận nên coi Polymarket từ Việt Nam là bị cấm (độ tin cậy trung bình đến cao; chưa tìm được văn bản nhà nước nêu đích danh). Paper Polymarket chỉ để biết chiến lược có lợi thế hay không.

| Chiến lược | Nơi chạy | Backtest | Paper (Binance: đến 24/12, Polymarket: đến 25/12) | Điều kiện để dùng tiền thật | Điều kiện loại bỏ |
|---|---|---|---|---|---|
| v2 hội đồng AI (Binance futures, bot thật hiện tại) | server production, `paper-committee` | cũ: +0,098R; kiểm lại: tín hiệu nền −0,009R | 1 lệnh đóng, −1,02R, từ 27/11 | từ 30 lệnh paper, trung bình từ +0,10R; key Binance bật lại Futures (N1) | sau 30 lệnh trung bình dưới 0; đề xuất thêm: đến 15/02/2027 vẫn chưa đủ 30 lệnh |
| v2 chỉ tín hiệu (Binance futures) | server production, `paper-signal` | cũ: +0,127R; kiểm lại: −0,009R (−0,070 đến +0,057) | 5 lệnh đóng, trung bình +1,25R (4 thắng), từ 27/11 | như trên; ứng viên thay nhánh hội đồng nếu nhánh hội đồng không vào đủ lệnh | sau 30 lệnh trung bình dưới 0 |
| v2 chỉ tín hiệu, giá Hyperliquid | server production, `paper-hyperliquid` | dùng chung tín hiệu | 0 lệnh, chạy từ 21/12 | chỉ để so sàn, không tự nó quyết định tiền thật | không khác biệt so với Binance sau 30 lệnh |
| Polymarket `fair` | dev-brandon, `paperx` | 69 lệnh/45 ngày, +0,316R, t 1,04 | 3 lệnh đóng (2 thắng), +10,45 USD, 1 lệnh mở; hai lệnh thắng cùng một ngày nên gần như một bằng chứng | không dùng tiền thật khi pháp lý chưa đổi. Về mặt chiến lược: từ 30 lệnh, trung bình từ +0,10R, sụt giảm dưới 15% | sau 30 lệnh trung bình dưới 0; hoặc sụt giảm từ 15% |
| Polymarket `cheap` | dev-brandon, `paperx` | lệnh khớp thật, mỗi sự kiện một lệnh: thể thao +0,42 đến +1,81R (t 2,2–3,7), phí 0: +0,33R (t 2,2) | 5 lệnh đóng (0 thắng), −9,48 USD, 5 lệnh mở | như `fair` | như `fair` |
| Mua cửa trên Polymarket (0,60–0,97) | không chạy | 7.284 lệnh, −0,07 đến −0,12R, t −5 đến −9 | không chạy | không có | đã loại |
| Funding / cash-and-carry (mua spot, bán perp) | chưa làm | funding 365 ngày: lãi ròng 0,40–0,70 USD mỗi tháng trên 200 USD (2,4–4,2%/năm) | chưa có | đúng dấu nhưng quá nhỏ; chỉ đáng xét khi vốn từ vài nghìn USD | lãi ròng sau phí dưới lãi gửi tiết kiệm |
| Chênh giá giữa hai sàn | không chạy | chênh lớn nhất đo được 2,51 bp so với 20 bp phí hai chiều | không chạy | không có | đã loại |
| Tạo lập thị trường trên Polymarket | không chạy | thưởng trung vị 3 USD/ngày cho cả thị trường; hoàn phí cần 200.000 USD khối lượng | không chạy | không có | đã loại |
| AI đọc tin rồi cược | chưa làm | nghiên cứu công bố: 5 trong 7 mô hình lỗ; tiền thật trên Kalshi −16% đến −31% | chưa có | chưa có cơ sở; chỉ nên đo dự báo trên giấy | AI không dự báo tốt hơn giá thị trường trên vài trăm thị trường |

NEEDS: chưa xây paper cho cash-and-carry và chưa xây phép đo dự báo của AI so với giá thị trường (tài liệu nghiên cứu xếp cả hai vào loại "chỉ thử trên giấy"). Lý do: lãi kỳ vọng 0,40–0,70 USD/tháng và 5/7 mô hình lỗ nên xếp sau hai chiến lược đã làm.

Dự báo thẳng: với tốc độ hiện tại (hội đồng AI 1 lệnh trong 27 ngày), nhánh bot thật gần như chắc chắn không đủ 30 lệnh trước 15/01/2027. Theo D18 thì ngày đó không mở lại tiền thật. Hai nhánh Polymarket có thể đạt 30 lệnh (`cheap` vào 6 lệnh ngay ngày đầu), nhưng điều đó không mở đường cho tiền thật trên Polymarket.

Lưu ý khi đọc bản tin: vốn ảo của `cheap` giảm còn 193,58 USD ngay sau khi vào 6 lệnh dù chưa lệnh nào thua. Lý do là vị thế được định giá theo giá có thể bán ngay, mà phía giá rẻ có rất ít người chờ mua. Con số "sụt giảm" trong bản tin vì thế phản ánh cả chênh lệch mua bán, không chỉ lệnh thua.

Xem số liệu mới nhất: bản tin Discord mỗi sáng, hoặc `ssh dev-brandon 'docker exec trading-bot-paperx-paperx-1 python -m trader.paperx_main --report'` (in ra màn hình, không gửi Discord).
