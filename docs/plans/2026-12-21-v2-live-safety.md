# v2 live with hard risk caps (issue #23) — 2026-12-21

Owner go: 2026-12-21 12:37 ICT (via parent session). Size: LARGE (real money).

## Why
- 18 strategy trades lost −7.39 USDT: 9/18 entries broke the bot's own rules at the real fill price (stale price bug, fixed in #24), 10 % risk at 10x, fees 26 % of the loss.
- The bot halted 2026-12-02 (11.93 < floor 12), one day before the 12-03..06 crash. The committee arm failed 95 % of debates (truncated JSON, fixed in #24).

## Decisions
- Live = v2: the 4h pullback signal proposes, the LLM committee approves or skips.
- Hard caps in `risk.CAPS`, clamped not raised (the server `.env` still says 10 %/10x, a raise would crash-loop the container): 1 % risk, 2 % in volatility mode, 5x, 6 % daily loss including the next trade's risk, 6 % total open risk. Floor 8 USDT fixed in compose.
- Volatility mode raises risk to 2 % and allows a third same-side position; never lifts a risk halved after losses.
- New venues are read-only context (Polymarket, Hyperliquid, Bybit, OKX, Deribit DVOL) plus one paper arm at Hyperliquid prices. No orders outside Binance.
- Alerts: no heartbeat > 2 h, recovery, wallet < 15 USDT, OpenRouter credit < $0.50, halt reminder every 6 h.

## Owner-only
- Re-enable "Enable Futures" on the Binance API key (`enableFutures=false` since at least 2026-12-21).
- Approve `--clear-halt` and the live restart. Silence means no.

## Rollback
- Server backup `~/backups/trading-bot-20261221` (code + 3 DBs), image `trading-bot:rollback-20261221`.
- `docker tag trading-bot:rollback-20261221 trading-bot:latest && docker compose --profile live --profile paper2 up -d --no-build`.

## Verify
- `cd bot && uv run pytest -q` passes.
- Startup log line `effective limits risk=0.01 vol_risk=0.02 leverage=5 daily=0.06 floor=8 strategy=v2`.
- `python -m trader.watchdog --test-alert` posts one `[THỬ]` message.
- Backtest report `docs/backtest/2026-12-21-volatility.md`.
