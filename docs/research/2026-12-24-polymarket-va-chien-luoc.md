# Polymarket và các chiến lược cho tài khoản 200 USD

Ngày lập: 24/12/2026. Chỉ là nghiên cứu, không đặt lệnh thật. Đây không phải tư vấn pháp lý hay đầu tư.
Giới hạn của bot: vốn 200 USD, rủi ro 1% mỗi lệnh (2 USD), đòn bẩy tối đa 5x, dừng khi lỗ 6% trong ngày (12 USD).

## Kết luận ngắn

- Không nên đưa tiền thật vào Polymarket từ Việt Nam. `polymarket.com` không kết nối được từ máy ở Việt Nam trong phép thử ngày 24/12/2026, và luật Việt Nam coi đánh bạc trái phép qua internet là tội hình sự khi vượt ngưỡng (mục 4).
- Bot futures hiện tại cũng có rủi ro pháp lý riêng: giao dịch tài sản mã hóa ngoài tổ chức được Bộ Tài chính cấp phép sẽ bị phạt sau giai đoạn chuyển tiếp (mục 4b).
- Nên làm trên giấy: (1) đo dự báo của LLM so với giá thị trường, (2) mô phỏng cash-and-carry. Không chiến lược nào trong tài liệu này cho lợi nhuận đáng kể với 200 USD.

Hai chiến lược Polymarket đã được code, backtest và đang chạy paper (định giá coin theo mô hình, mua phía giá rẻ): kết quả và bảng quyết định cho 15/01/2027 ở `docs/backtest/2026-12-24-polymarket.md`. Chúng chỉ chạy bằng tiền ảo, đúng với kết luận pháp lý ở mục 4.

## 1. Cơ chế Polymarket

### API công khai, không cần khóa

| API | Dùng để | Giới hạn chung (mỗi 10 giây, theo IP) |
|---|---|---|
| Gamma `https://gamma-api.polymarket.com` | metadata thị trường; `/markets` 300 lượt | 4.000 |
| Data v2 `https://data-api.polymarket.com/v2/` | `/v2/trades` 300, `/v2/prices-history` 200 | 800 |
| CLOB `https://clob.polymarket.com` | `/book` 1.500, `/rewards/markets/current` 300 | 9.000 |
| Bridge `https://bridge.polymarket.com` | nạp, rút, báo phí | 50 |

Nguồn: https://docs.polymarket.com/api-reference/rate-limits.md . Vượt giới hạn thì yêu cầu bị xếp hàng. Đặt lệnh cần ví và khóa. `/v2/resolutions` bắt buộc truyền đúng một trong `question_id`, `condition`, `event_id` (https://data-api.polymarket.com/v2/openapi.json).

### Mức tối thiểu

- Sổ lệnh trả về `min_order_size` = 5 share; lệnh nhỏ hơn mức của thị trường bị từ chối (https://docs.polymarket.com/trading/place-orders.md , https://docs.polymarket.com/market-data/market-details.md). Ví dụ lệnh thị trường trong tài liệu cũng kiểm tra mức 5 share này.
- Tài liệu chưa nhất quán: cùng trang market-details lại ghi `orderMinSize` và `minimumOrderSize` là mức tối thiểu tính bằng USDC, không phải share.
- Lệnh mua khớp ngay (marketable BUY) còn cần giá trị tối thiểu 1 USD. Chỉ có nguồn bên thứ ba, chưa kiểm chứng bằng tài liệu chính thức (https://docs.rs/crate/polynode/0.13.7/source/src/trading/V2_ORDER_FLOW.md). Nguồn này còn nói lệnh 4 share từng được chấp nhận, nên cách áp mức 5 share là chưa chắc chắn.
- Hệ quả với rủi ro 2 USD: mua rồi giữ đến khi phân giải thì có thể mất toàn bộ tiền mua. 5 share ở giá p tốn 5p USD, nên chỉ nằm trong giới hạn khi p không quá 0,40. Cắt lỗ không bảo đảm vì giá có thể nhảy thẳng về 0.

### Phí giao dịch

Phí taker = shares x feeRate x p x (1-p); maker trả 0. feeRate: crypto up-down 5 phút/15 phút 0,05; crypto khác 0,01; sports, finance, tech, elections 0,05; politics khác, economics, culture, weather, mentions 0,01; geopolitics 0; other 0,05 (https://docs.polymarket.com/trading/fees.md). Ví dụ: 5 share, p = 0,5, feeRate 0,05: phí 0,0625 USD trên 2,5 USD (2,5% một chiều).

### pUSD, nạp và rút

- pUSD (Polymarket USD) là token ERC-20 trên Polygon, bảo chứng bằng USDC qua hợp đồng on-chain; là tài sản thế chấp cho mọi giao dịch. Nạp USDC hoặc USDC.e thì được bọc thành pUSD (https://docs.polymarket.com/concepts/pusd.md , https://docs.polymarket.com/trading/bridge/deposit.md).
- Nạp tối thiểu: 2 USD từ Polygon, Arbitrum, Base; 7 USD từ Ethereum; 9 USD từ Bitcoin, Tron (https://docs.polymarket.com/trading/bridge/supported-assets.md).
- Báo giá ngày 24/12 cho 200 USDC trên Polygon sang pUSD: phí ứng dụng 0, gas 0,0023 USD, trượt giá khoảng 0,04 USD (`POST https://bridge.polymarket.com/quote`).
- Rút: pUSD đổi về USDC qua pool Uniswap v3, giao diện giữ chênh lệch dưới 10 bp; pool có thể cạn tạm thời (https://docs.polymarket.com/trading/bridge/withdraw.md).
- Chi phí đưa USDC ra khỏi Binance qua Polygon: 0,12 USD (https://www.binance.com/bapi/capital/v1/public/capital/getNetworkCoinAll).

### Thưởng cho người đặt lệnh chờ

- Maker rebate: trả hằng ngày, chỉ bắt đầu từ 200.000 USD khối lượng maker có trọng số trong 30 ngày; tối thiểu 1 USD mới trả. Với 200 USD coi như bằng 0 (https://docs.polymarket.com/programs/maker-rebates.md).
- Liquidity rewards: mỗi thị trường có khối lượng tối thiểu và spread tối đa; điểm tỷ lệ với ((v - s)/v)^2 (v: spread tối đa, s: khoảng cách tới giá giữa), lấy mẫu mỗi phút; giá trong 0,10-0,90 thì đặt một phía vẫn được điểm (chia 3); trả lúc 0h UTC, dưới 1 USD không trả (https://docs.polymarket.com/programs/liquidity-rewards.md).
- Dữ liệu ngày 24/12: 7.766 thị trường có thưởng, tổng khoảng 71.802 USD/ngày; trung vị mỗi thị trường 3 USD/ngày, khối lượng tối thiểu 20 share, spread tối đa 4,5 cent; 77% thị trường có mức thưởng không quá 5 USD/ngày (https://clob.polymarket.com/rewards/markets/current). Phần của một người phụ thuộc đối thủ, không tính trước được.
- Holding Rewards: 5%/năm trên giá trị vị thế ở thị trường đủ điều kiện, tỷ lệ có thể đổi (https://docs.polymarket.com/concepts/positions-tokens.md). 5% của 200 USD là tối đa khoảng 0,83 USD/tháng, chưa trừ rủi ro giá.

## 2. Thanh khoản theo loại thị trường

Đo ngày 24/12/2026 trên toàn bộ 85.588 thị trường đang `active`, chưa đóng (không chỉ top theo khối lượng). Gamma giới hạn 100 bản ghi mỗi trang nên phải phân trang (khoảng 860 trang, 16-20 phút).

| feeType | Số thị trường | Trung vị KL 24h (USD) | Có giao dịch trong 24h | Tổng KL 24h (triệu USD) | Trung vị spread | Trung vị thanh khoản (USD) |
|---|---|---|---|---|---|---|
| sports_fees_v3 | 60.428 | 0 | 6% | 10,58 | 0,260 | 356 |
| crypto_fees_v2 | 5.882 | 0 | 15% | 3,62 | 0,020 | 2.125 |
| politics_fees | 4.073 | 0 | 31% | 1,48 | 0,030 | 7.052 |
| culture_fees | 2.617 | 0 | 29% | 1,39 | 0,044 | 2.369 |
| weather_fees | 2.382 | 111 | 68% | 1,17 | 0,017 | 979 |
| finance_prices_fees | 2.305 | 0 | 28% | 0,41 | 0,057 | 377 |
| tech_fees | 2.203 | 0 | 31% | 1,45 | 0,030 | 1.657 |
| politics_elections_fees | 1.901 | 0 | 19% | 2,45 | 0,010 | 10.493 |
| economics_fees | 1.221 | 0 | 45% | 1,67 | 0,020 | 2.274 |
| không có (null) | 1.125 | 0 | 46% | 2,83 | 0,017 | 10.223 |
| zero_fees | 831 | 11 | 54% | 1,62 | 0,010 | 5.800 |
| crypto_btc_5m_15m_fees | 401 | 0 | 2% | 0,01 | 0,020 | 16.482 |
| general_fees | 148 | 0 | 45% | 0,12 | 0,010 | 3.197 |
| mentions_fees | 70 | 81 | 60% | 0,02 | 0,080 | 839 |
| crypto_15_min | 1 | 0 | - | - | 1,000 | - |
| Tất cả | 85.588 | 0 | 14% | 28,82 | 0,100 | 988 |

Spread tính theo đơn vị giá (0,01 = 1 cent). Thanh khoản là trung vị của những thị trường có trường `liquidityNum`.

- Chỉ 2.271 thị trường (2,7%) có khối lượng 24h từ 1.000 USD; nhóm này có trung vị spread 0,01 và thanh khoản khoảng 21.300 USD. Đây mới là vùng giao dịch được.
- Spread trung vị 26 cent ở sports: đa số là sổ lệnh gần như trống.
- `orderMinSize` = 5 ở 85.562 thị trường; 1.143 thị trường bật Holding Rewards.

Không dùng `/markets?...&order=volume24hr&offset=...` vì ở offset lớn API báo "offset too large, use /markets/keyset". Lệnh đã dùng (rút gọn phần thử lại khi lỗi):

```python
import json, urllib.request, statistics as st, collections
rows, cur = {}, None
while True:
    u = "https://gamma-api.polymarket.com/markets/keyset?closed=false&limit=100" + (f"&after_cursor={cur}" if cur else "")
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "research-client"})))
    rows.update({m["id"]: m for m in d["markets"] if m.get("active")})
    cur = d.get("next_cursor")
    if not cur or not d["markets"]:
        break
groups = collections.defaultdict(list)
for m in rows.values():
    groups[m.get("feeType") or "null"].append(m)
for name, g in groups.items():
    vol = [float(m.get("volume24hr") or 0) for m in g]
    med = lambda k: st.median([float(m[k]) for m in g if m.get(k) is not None] or [float("nan")])
    print(name, len(g), st.median(vol), sum(v > 0 for v in vol) / len(g), sum(vol), med("spread"), med("liquidityNum"))
```

## 3. Rủi ro phân giải và oracle

- Thị trường thường dùng UMA Optimistic Oracle: người đề xuất đặt cọc thường là 750 pUSD; có 2 giờ để khiếu nại; khiếu nại lần hai thì UMA token holder bỏ phiếu (tranh luận 24-48 giờ, bỏ phiếu khoảng 48 giờ). Không khiếu nại: khoảng 2 giờ; có khiếu nại: tổng 4-6 ngày (https://docs.polymarket.com/concepts/resolution.md). Thị trường crypto up-down dùng Chainlink TWAP, không qua khiếu nại.
- Vốn bị khóa từ lúc mua đến khi phân giải. Thời gian chờ từ sự kiện đến lúc có người đề xuất không có mức cam kết. Một số thị trường phân giải 50-50 hoặc theo "last fair market price" khi sự kiện bị hủy (cùng nguồn).
- Tranh cãi đã ghi nhận:
  - Thỏa thuận khoáng sản Ukraine, 3/2025, khoảng 7 triệu USD: giá nhảy từ 9% lên 100% và phân giải Yes dù chưa có thỏa thuận; Polymarket gọi là tấn công quản trị và không hoàn tiền (https://www.theblock.co/post/348171).
  - "Zelenskyy mặc vest", 7/2025, hơn 237 triệu USD: phân giải No dù nhiều báo gọi trang phục đó là vest (https://decrypt.co/329210).
  - 2026: hơn 1.150 thị trường bị khiếu nại; theo điều tra của WSJ, ở phần lớn vụ, 10 ví lớn nhất chiếm hơn một nửa phiếu (dẫn lại tại https://www.kucoin.com/news/flash/85m-polymarket-dispute-over-microstrategy-s-bitcoin-sale-tests-uma-s-oracle , nguồn thứ cấp).
- `/v2/resolutions` trả: `status`, `resolved_at`, `settlement_time_basis`, `expected_settlement_time`, `was_disputed`, `was_arbitrated`, `payouts`, `proposed_price`, và khối `uma` gồm đề xuất, khiếu nại, `dispute_count` (https://data-api.polymarket.com/v2/openapi.json).

## 4. Pháp lý đối với người ở Việt Nam

### 4a. Điều khoản và chặn địa lý

- Terms of Use hiệu lực 11/08/2026 (https://polymarket.com/tos ; đọc qua máy chủ crawl vì máy ở Việt Nam không vào được) cấm người cư trú hoặc đang ở: "THE UNITED STATES OF AMERICA, ALBERTA, AUSTRALIA, BELGIUM, BRITISH COLUMBIA, FRANCE, GERMANY, HUNGARY, IRELAND, ITALY, ONTARIO, POLAND, QUEBEC, RUSSIA, SINGAPORE, SLOVAKIA, SLOVENIA, TAIWAN, THAILAND, THE NETHERLANDS, NEW ZEALAND, THE UNITED KINGDOM, OR ANY OTHER RESTRICTED TERRITORY". Không thấy tên Việt Nam trong văn bản.
- Trang danh sách chặn (https://docs.polymarket.com/api-reference/geoblock.md) cũng không có Việt Nam (VN). Hai danh sách không trùng nhau hoàn toàn.
- Nhưng cùng Terms buộc người dùng cam kết không dùng dịch vụ "if the laws of your country, or any Applicable Law, prohibit you from doing so", và cấm dùng VPN để vượt hạn chế. Vậy "không có trong danh sách" không có nghĩa là được phép.
- Phép thử ngày 24/12/2026 từ máy có IP Việt Nam: TLS tới `polymarket.com` bị ngắt (`SSL_ERROR_SYSCALL`), trong khi `gamma-api`, `clob`, `docs`, `bridge` vẫn truy cập được. Vì vậy không gọi được `/api/geoblock` từ Việt Nam. Báo tiền mã hóa đưa tin Polymarket bị chặn ở Việt Nam từ cuối 01/2026 và dẫn Cục An ninh mạng coi đây là cờ bạc (https://blockhay.com/polymarket-chinh-thuc-bi-chan-tai-viet-nam-canh-bao-rui-ro-phap-ly-nghiem-trong-505355.html). Chưa tìm được thông báo chính thức của Bộ Công an.

### 4b. Luật Việt Nam

Đánh bạc (Bộ luật Hình sự, Điều 321, sửa đổi 2017 và 2025; trích theo tài liệu phổ biến pháp luật của Cần Thơ, https://pbgdpl.cantho.gov.vn/uploads/filedinhkem/9-12-2026_admin_4%20toi%20danh%20bac%20va%20to%20chuc%20danh%20bac.pdf):

- Đánh bạc trái phép được thua bằng tiền hay hiện vật từ 5 triệu đến dưới 50 triệu đồng (hoặc dưới 5 triệu nhưng đã bị xử phạt hoặc kết án): phạt tiền 20-100 triệu đồng, cải tạo không giam giữ đến 3 năm, hoặc tù 6 tháng đến 3 năm.
- Dùng mạng internet, phương tiện điện tử để phạm tội là tình tiết của khoản 2: tù 3-7 năm. 200 USD là khoảng 5,2 triệu đồng (26.072 đồng/USD, https://open.er-api.com/v6/latest/USD , ngày 23/12/2026). Mỗi lệnh chỉ 2-5 USD; việc so cả số vốn với ngưỡng 5 triệu là giả định của người viết, không phải cách tính đã được cơ quan tố tụng xác nhận.
- Điều 322 (tổ chức đánh bạc, gá bạc) nhắm vào người tổ chức, không phải người chơi thông thường.
- Nghị định 06/2017/NĐ-CP chỉ cho kinh doanh đặt cược đua ngựa, đua chó và bóng đá quốc tế qua doanh nghiệp được cấp phép; đặt cược qua internet đang bị cấm và mới nằm trong dự thảo thay thế (https://thesaigontimes.vn/cho-phep-dat-cuoc-bong-da-quoc-te-do-fifa-va-cac-thanh-vien-to-chuc/ , báo đăng 21/10/2025). Thị trường dự đoán không thuộc loại nào. Việc nghị định thay thế đã ký hay chưa: chưa kiểm chứng.

Tài sản mã hóa:

- Luật Công nghiệp công nghệ số 71/2025/QH15 có hiệu lực 01/01/2026 và đưa tài sản số vào phạm vi điều chỉnh (https://thuvienphapluat.vn/van-ban/Cong-nghe-thong-tin/Luat-Cong-nghiep-cong-nghe-so-2025-so-71-2025-QH15-621341.aspx ; trang chặn truy cập tự động, nội dung chi tiết chưa kiểm chứng).
- Nghị quyết 05/2025/NQ-CP lập thị trường thí điểm 5 năm: sau 6 tháng kể từ khi tổ chức đầu tiên được cấp phép, nhà đầu tư trong nước giao dịch không qua tổ chức được cấp phép sẽ bị xử phạt hành chính hoặc truy cứu hình sự (https://lsvn.vn/tu-y-giao-dich-tai-san-ma-hoa-ngoai-he-thong-chinh-thuc-co-the-bi-truy-cuu-hinh-su-a163072.html).
- Nghị định 284/2026/NĐ-CP, hiệu lực 01/09/2026, Điều 9: phạt 30-50 triệu đồng, cá nhân bằng một nửa (15-25 triệu đồng) (https://luatminhnguyen.com.vn/nghi-dinh-so-284-2026-nd-cp-quy-dinh-xu-phat-vi-pham-hanh-chinh-ve-tai-san-ma-hoa-va-thi-truong-tai-san-ma-hoa/).
- Ngày 06/10/2026, Bộ Tài chính cho biết mốc áp dụng tính theo ngày cấp phép đầu tiên, và khi đó chưa có tổ chức nào được cấp phép (https://cafef.vn/tu-nay-theo-quy-dinh-moi-ban-tai-san-ma-hoa-tren-san-quoc-te-de-thu-ve-tien-mat-co-vi-pham-hay-khong-188261006141344168.chn). Một bài báo gần đây ghi rằng tính đến 17/12 vẫn chưa có thông báo cấp giấy phép đầu tiên (https://fireant.vn/bai-viet/cuoc-dua-san-tai-san-ma-hoa-10000-ty-dong-buoc-sang-giai-doan-moi/43199627). Từ 18/12 đến 24/12: chưa kiểm chứng.

Kết luận:

- Polymarket từ Việt Nam: coi là bị cấm. Độ tin cậy trung bình đến cao: chưa thấy bản án hay văn bản nêu đích danh Polymarket từ cơ quan nhà nước, nhưng nó là đặt cược ăn tiền trên mạng, không được cấp phép, và đang bị chặn.
- Giao dịch futures trên sàn nước ngoài (bot hiện tại): đang trong giai đoạn chờ, sẽ thành vi phạm hành chính 6 tháng sau giấy phép đầu tiên. Độ tin cậy trung bình. Cần theo dõi ngày cấp phép.

Rủi ro thực tế: nạp và rút phải qua stablecoin và P2P, có thể bị ngân hàng phong tỏa tài khoản (chưa kiểm chứng mức độ); thuế thu nhập cá nhân 0,1% trên giá chuyển nhượng từng lần qua tổ chức được cấp phép (Thông tư 32/2026/TT-BTC theo https://tienphong.vn/ap-thue-0-1-moi-giao-dich-tai-san-ma-hoa-post1831544.html , chưa đọc toàn văn); mất tiền trên nền tảng nước ngoài gần như không có nơi khiếu nại, và Terms mặc định buộc giải quyết bằng trọng tài theo luật Panama.

## 5. Sàn và chiến lược khác

### (a) Funding rate / cash-and-carry

Mua spot, bán perpetual cùng khối lượng. Funding quy năm (%), tính đến 24/12/2026, lấy từ API công khai:

| Sàn, coin | 7 ngày | 30 ngày | 90 ngày | 365 ngày |
|---|---|---|---|---|
| Binance BTC | 6,00 | 4,32 | 4,81 | 3,48 |
| Binance ETH | 6,62 | 4,08 | 3,65 | 2,37 |
| OKX BTC | 5,08 | 2,81 | 4,23 | chỉ có khoảng 92 ngày |
| OKX ETH | 3,46 | 1,99 | 2,37 | chỉ có khoảng 92 ngày |
| Hyperliquid BTC | 8,69 | 6,52 | 7,79 | 5,80 |
| Hyperliquid ETH | 8,19 | 6,89 | 6,44 | 5,88 |

Nguồn: https://fapi.binance.com/fapi/v1/fundingRate , https://www.okx.com/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP , `POST https://api.hyperliquid.xyz/info` (`fundingHistory`; trả mỗi giờ).

Phí mức thấp nhất (taker): Binance spot 0,1% (https://www.binance.com/en/fee/schedule), futures 0,05% (dẫn theo https://www.okx.com/en-us/learn/crypto-futures-fees-compared ; chưa đọc được trực tiếp từ Binance); OKX spot 0,10% (https://www.okx.com/help/important-notice-removal-token-pairs), futures 0,05% (https://www.okx.com/help/trading-fee-rules-faq); Hyperliquid perp 0,045%, spot 0,070% (https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees).

Giả định: 150 USD spot + 50 USD ký quỹ cho short 150 USD (3x). Mở và đóng đủ 4 lệnh.

| Trường hợp | Phí 4 lệnh | Lãi ròng | USD/tháng | %/năm trên 200 USD |
|---|---|---|---|---|
| Binance BTC, funding 90 ngày, giữ 90 ngày | 0,30% | 1,33 USD/90 ngày | 0,44 | 2,7 |
| Binance BTC, funding 365 ngày, giữ 1 năm | 0,30% | 4,77 USD/năm | 0,40 | 2,4 |
| Hyperliquid BTC, funding 365 ngày, giữ 1 năm | 0,23% | 8,36 USD/năm | 0,70 | 4,2 |

Chưa tính chênh lệch basis lúc vào và ra, phí chuyển tiền, rủi ro sàn, thanh lý chân short khi giá tăng mạnh. Mức tối thiểu BTCUSDT futures là 0,001 BTC (khoảng 47 USD), ETH notional 20 USD (https://fapi.binance.com/fapi/v1/exchangeInfo), nên khả thi về kích cỡ.
Phán quyết: ACCEPT-FOR-PAPER. Con số quyết định: 0,40-0,70 USD/tháng. Đúng dấu nhưng quá nhỏ để chạy thật.

### (b) Chênh lệch giá spot giữa hai sàn

30 lần lấy mẫu BTC, ETH, SOL, XRP, DOGE giữa Binance và OKX (khoảng vài phút, qua REST): trung vị từ -2,02 đến 0,84 bp, lớn nhất 2,51 bp (https://api.binance.com/api/v3/ticker/bookTicker , https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT). Phí taker hai chiều khoảng 20 bp. Rút USDT: 0,01 USD qua BSC, 2 USD qua Tron, tức tới 100 bp của 200 USD (https://www.binance.com/bapi/capital/v1/public/capital/getNetworkCoinAll).
Phán quyết: REJECT. Con số quyết định: 2,51 bp lớn nhất so với 20 bp phí. Mẫu ngắn, không đại diện cho lúc biến động mạnh.

### (c) Tạo lập thị trường ở thị trường dự đoán mỏng

- Phần thưởng trung vị 3 USD/ngày chia cho mọi người đặt lệnh; dưới 1 USD không trả; maker rebate cần 200.000 USD khối lượng.
- Cạnh tranh tập trung: 1% địa chỉ maker hàng đầu chiếm 84,1% khối lượng phía maker, trên 1,2 tỷ giao dịch (https://arxiv.org/pdf/2606.04217).
- Lựa chọn bất lợi (adverse selection): lệnh chờ dễ khớp đúng lúc người biết tin đi ngược. Chưa tìm được nghiên cứu đo lãi ròng của maker nhỏ.

Phán quyết: REJECT. Con số quyết định: thưởng trung vị 3 USD/ngày cho cả thị trường, trong khi một tin xấu có thể làm mất toàn bộ vị thế 20 share trở lên.

### (d) LLM đọc tin rồi giao dịch

| Nghiên cứu | Kết quả |
|---|---|
| ForecastBench (ICLR 2025), https://arxiv.org/pdf/2409.19839 | Brier (thấp là tốt): superforecaster 0,096; LLM tốt nhất 0,122. Mô hình đã cũ |
| Prediction Arena, 57 ngày, 12/01-09/03/2026, https://arxiv.org/pdf/2604.07355 | Tiền thật: lợi nhuận trên Kalshi từ -16,0% đến -30,8%; trên Polymarket trung bình -1,1% |
| PolyBench, 06-12/02/2026, mô phỏng khớp lệnh, https://arxiv.org/pdf/2604.14199 | 2 trong 7 mô hình có lãi (17,6% và 6,2%, lợi nhuận theo trọng số độ tự tin), 5 lỗ; chỉ một tuần |
| Foresight Arena, https://arxiv.org/pdf/2605.00420 | Phân tích lý thuyết: phần vượt giá thị trường nếu có rất nhỏ, cỡ 0,01-0,03 điểm Brier |

Phán quyết: ACCEPT-FOR-PAPER, chỉ để đo. Con số quyết định: 5/7 mô hình lỗ, nên chưa có cơ sở dùng tiền. Điều kiện xét lại: trên ít nhất vài trăm thị trường đã phân giải, Brier của bot thấp hơn giá thị trường tại cùng thời điểm và lãi giả lập sau phí và spread dương.

### (e) Thiên lệch favourite-longshot và độ chuẩn của giá

- 588 triệu giao dịch, 2,48 triệu ví (https://arxiv.org/pdf/2609.12878): mua dưới 10 cent lỗ 19,3 cent mỗi USD (gộp mọi lệnh); mua từ 90 cent trở lên lãi 0,83 cent. Kết quả đổi dấu theo cách gộp: nếu gộp theo sự kiện, longshot lãi 4,1 cent. Không thấy ở Sports.
- Ai thắng ai thua: theo Akey và cộng sự, 1% người có lãi đứng đầu lấy 76,5% tổng lãi (https://cepr.org/publications/dp21615 ; trang chặn truy cập tự động, con số chỉ thấy qua công cụ tìm kiếm, chưa kiểm chứng).

Tính với 5 share giá 0,95: tốn 4,75 USD, lãi tối đa 0,25 USD trước phí, thua thì mất 4,75 USD (gấp 2,4 lần giới hạn 2 USD). Phí taker ở feeRate 0,05 khoảng 0,25% vốn, ăn khoảng 30% của lợi thế 0,83%.
Phán quyết: REJECT. Con số quyết định: 4,75 USD rủi ro so với trần 2 USD, lợi thế dưới 1%.

### (f) Kalshi và thị trường dự đoán có giấy phép

Kalshi (Mỹ, do CFTC quản lý) chặn 55 khu vực theo Member Agreement bản 15/11/2026; bảng tổng hợp bên thứ ba không có Việt Nam (https://www.datawallet.com/crypto/kalshi-restricted-countries). Chưa đọc được bản gốc (https://kalshi.com/docs/kalshi-member-agreement.pdf trả lỗi 429 cả khi thử lại), nên việc người Việt mở được tài khoản và qua KYC là chưa kiểm chứng. Giấy phép Mỹ không làm cho việc đặt cược từ Việt Nam thành hợp pháp.
Phán quyết: REJECT. Con số quyết định: trong thử nghiệm tiền thật, các mô hình trên Kalshi lỗ 16,0% đến 30,8% (mục 5d); ngoài ra không có giấy phép Việt Nam cho loại hình này.

## 6. Bảng tổng hợp

| Chiến lược | Nơi | Lợi thế kỳ vọng sau phí | Hợp với 200 USD | Phán quyết | Nguồn |
|---|---|---|---|---|---|
| Cash-and-carry | Binance, Hyperliquid | 2,4-4,2%/năm (0,40-0,70 USD/tháng) | Được về kích cỡ, lãi quá nhỏ | ACCEPT-FOR-PAPER | https://fapi.binance.com/fapi/v1/fundingRate ; https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees |
| Chênh lệch spot hai sàn | Binance, OKX | khoảng -17 bp trở xuống (tối đa 2,51 trừ 20 bp) | Không | REJECT | https://api.binance.com/api/v3/ticker/bookTicker |
| Tạo lập thị trường | Polymarket | rebate 0; thưởng trung vị 3 USD/ngày cho cả thị trường | Không | REJECT | https://clob.polymarket.com/rewards/markets/current |
| LLM theo tin | Polymarket (giả lập) | trung bình -1,1% trong 57 ngày | Chỉ trên giấy | ACCEPT-FOR-PAPER | https://arxiv.org/pdf/2604.07355 |
| Mua favourite | Polymarket | khoảng +0,6% mỗi lệnh (0,83 trừ 0,25 phí), chưa trừ spread | Không, rủi ro 4,75 USD | REJECT | https://arxiv.org/pdf/2609.12878 |
| Cược sự kiện bằng LLM | Kalshi | -16,0% đến -30,8% trong 57 ngày | Không | REJECT | https://arxiv.org/pdf/2604.07355 |

## Điểm chưa kiểm chứng

- Thông báo chính thức của cơ quan Việt Nam nêu đích danh Polymarket.
- Sàn tài sản mã hóa đã được cấp phép trong giai đoạn 18/12-24/12/2026 hay chưa.
- Nghị định 284/2026/NĐ-CP mới đọc qua bản đăng lại của một trang luật, chưa đối chiếu công báo.
- Mức tối thiểu 1 USD và cách áp mức 5 share cho lệnh thị trường.
- Phí futures Binance đọc trực tiếp từ Binance; Member Agreement gốc của Kalshi; toàn văn Nghị quyết 05/2025, Nghị định 06/2017, Luật 71/2025, Thông tư 32/2026.
