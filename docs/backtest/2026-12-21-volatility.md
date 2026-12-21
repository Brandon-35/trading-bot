# Volatility mode backtest (2026-12-21)

## Method
- Signal: `pullback` (the live signal), 4h bars, 720 d of Binance USDT-M public klines, 12-symbol universe (SOL ZEC BTW SKYAI XRP HYPE STRK DOGE INIT RESOLV ENA BNB), BTC regime from BTC 4h.
- `volatility_mode(c, btc, i, dvol=None)` is True when own ATR% is above the 80th percentile of the previous 540 bars, or BTC 24h range > 6 %. DVOL is not used (no history).
- Baseline = 1 % risk per trade. `--vol-mode` = 2 % risk on trades whose entry bar is in vol mode, else 1 %.
- Costs as in `backtest.py` (taker 0.05 %, maker 0.02 %, funding ignored). Run on dev-brandon (`nice -n 19 ionice -c3`); klines were fetched on the Mac because Binance returns HTTP 451 to dev-brandon.
- Look-ahead check: the percentile window is bars `[i-540, i)` (strictly earlier closed bars); bar i itself is closed and only compared against it. The BTC range uses bars `i-5..i`, all closed.

## Caveats
- Survivorship bias: the universe is today's top-volume alts (several are recent listings), so past results look better than live will.
- Same-side concurrency (3 vs 2) is NOT simulated: symbols run independently. Trades are compounded in exit order, so overlapping trades are treated as sequential. Compare per-trade R and compounded PnL only.
- Max drawdown is on that compounded curve.

## 720 d, all trades
| run | trades | win % | avg R | max DD % | PnL % |
|---|---|---|---|---|---|
| 1 % flat | 826 | 36.0 | +0.098 | 30.7 | +102.1 |
| vol mode (2 % in vol) | 826 | 36.0 | +0.098 | 40.8 | +132.9 |

Split by flag: 273 vol-mode trades avg R +0.083 (win 37.7 %); 553 other trades avg R +0.105 (win 35.1 %).

## 2026-12-03 .. 2026-12-06 (entries in window, UTC)
| run | trades | win % | avg R | max DD % | PnL % |
|---|---|---|---|---|---|
| 1 % flat | 10 | 70.0 | +0.375 | 2.3 | +3.8 |
| vol mode (2 % in vol) | 10 | 70.0 | +0.375 | 4.5 | +7.5 |

All 10 trades in the window were vol-mode bars. n = 10, no statistical weight.

## Verdict
Vol mode does not improve the signal: avg R in vol bars (+0.083) is no better than outside (+0.105), so doubling risk there only scales PnL (+102 % to +133 %) and drawdown (30.7 % to 40.8 %) together. Not a reason to raise risk; the edge itself is thin (avg R +0.098, below the 0.10 gate).
