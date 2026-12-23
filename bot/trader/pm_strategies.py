"""Two rule-based Polymarket strategies. The decision functions are pure and shared by the backtest
(pm_backtest.py) and the forward paper loop (paperx_main.py); only scan_*() touch the network.

fair  - daily "Bitcoin/Ethereum/Solana/XRP above K" markets against a zero-drift lognormal probability built from the spot
        price and realized volatility; buys the side the market underprices by at least EDGE after the taker fee.
cheap - buys an outcome whose price sits in a fixed band for its fee category in the last days before the end
        date, where the backtest found such outcomes win more often than their price says.

Both only buy at or below MAX_PRICE: with a 200 USD account the 1 % risk budget is 2 USD, the venue minimum is
5 shares, and the whole premium is at risk, so a dearer outcome cannot be sized without breaking the cap."""
import math
import re
import time

import httpx

from . import polymarket as pm
from .paperx import Intent

MAX_PRICE = 0.40
MIN_PRICE = 0.03
EDGE = 0.05                    # fair: model probability minus all-in cost per share
FAIR_SERIES = {"45": "BTC", "42": "ETH", "10022": "SOL", "10024": "XRP"}   # Gamma series: <asset>-multi-strikes-weekly, noon ET expiry
FAIR_WINDOW = (3600, 24 * 3600)            # enter between 1 h and 24 h before expiry
CHEAP_WINDOW = (3600, 72 * 3600)
CHEAP_MIN_VOLUME = 10_000
# fee_type prefix -> (low, high) price band. Picked on the train half of the 2026-12-24 backtest and re-checked on
# real taker fills (one per event: sports 0.03-0.20 +0.42..+1.81R, zero-fee 0.20-0.30 +0.33R, t 2.2-3.7; crypto failed the
# fill check and is left out). Details: docs/backtest/2026-12-24-polymarket.md. Not proven: paper only.
CHEAP_RULES: dict[str, tuple[float, float]] = {"sports": (0.03, 0.20), "zero": (0.20, 0.30)}
_STRIKE = re.compile(r"^(?:Will the price of )?(Bitcoin|Ethereum|Solana|XRP) (?:be )?above \$?([0-9][0-9,]*(?:\.[0-9]+)?) on ")
_ASSET = {"Bitcoin": "BTC", "Ethereum": "ETH", "Solana": "SOL", "XRP": "XRP"}
OKX = "https://www.okx.com/api/v5/market/"


def parse_strike(question: str, spot: dict) -> tuple[str, float] | None:
    """('BTC', 48000.0) from 'Will the price of Bitcoin be above $48,000 on December 24?'. Anything else, or a strike further than
    50 % from spot, is ignored: market text is untrusted and only this one numeric pattern is ever read."""
    m = _STRIKE.match(question or "")
    if not m:
        return None
    asset, k = _ASSET[m.group(1)], float(m.group(2).replace(",", ""))
    s = spot.get(asset)
    return (asset, k) if s and 0.5 * s <= k <= 1.5 * s else None


def prob_above(spot: float, strike: float, vol: float, t_years: float) -> float:
    """P(S_T > K) for a zero-drift lognormal price; vol is annualised."""
    if t_years <= 0 or vol <= 0:
        return 1.0 if spot > strike else 0.0
    sd = vol * math.sqrt(t_years)
    return 0.5 * (1 + math.erf((math.log(spot / strike) / sd - sd / 2) / math.sqrt(2)))


def realized_vol(closes: list[float], bars_per_year: float = 24 * 365) -> float:
    r = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]
    if len(r) < 24:
        return 0.0
    mean = sum(r) / len(r)
    return math.sqrt(sum((x - mean) ** 2 for x in r) / (len(r) - 1) * bars_per_year)


def cost(price: float, fee_rate: float) -> float:
    """All-in cost of one share bought as a taker."""
    return price + pm.fee(fee_rate, price, 1.0)


def fair_pick(p_yes: float, yes_px: float, no_px: float, fee_rate: float, edge: float = EDGE):
    """(outcome index, price, edge) of the better side when it clears `edge` inside the price band, else None."""
    best = None
    for idx, p, px in ((0, p_yes, yes_px), (1, 1 - p_yes, no_px)):
        if px is None or not MIN_PRICE <= px <= MAX_PRICE:
            continue
        e = p - cost(px, fee_rate)
        if e >= edge and (best is None or e > best[2]):
            best = (idx, px, e)
    return best


def cheap_band(fee_type: str, rules: dict | None = None) -> tuple[float, float] | None:
    rules = CHEAP_RULES if rules is None else rules
    return next((band for prefix, band in rules.items() if fee_type.startswith(prefix)), None)


def cheap_pick(fee_type: str, prices: list, rules: dict | None = None) -> int | None:
    """Index of the outcome whose price is inside the band of this fee category (the cheaper one on a tie)."""
    band = cheap_band(fee_type, rules)
    if not band:
        return None
    hits = [(px, i) for i, px in enumerate(prices) if px is not None and band[0] <= px <= min(band[1], MAX_PRICE)]
    return min(hits)[1] if hits else None


# ---- network: spot candles (OKX public REST; Binance is unreachable from dev-brandon) and market scans ----------

def okx_closes(asset: str, bars: int = 168, bar: str = "1H", before_ms: int | None = None) -> list[tuple]:
    """[(open ts s, close)] oldest first, completed candles only."""
    out, after = [], before_ms
    while len(out) < bars:
        r = httpx.get(OKX + ("history-candles" if before_ms else "candles"), timeout=10,
                      params={"instId": f"{asset}-USDT", "bar": bar, "limit": 100, **({"after": after} if after else {})})
        r.raise_for_status()
        rows = [x for x in r.json()["data"] if x[8] == "1"]
        if not r.json()["data"]:
            break
        out += [(int(x[0]) // 1000, float(x[4])) for x in rows]
        after = r.json()["data"][-1][0]
    return sorted(set(out))[-bars:]


def okx_last(asset: str) -> float:
    r = httpx.get(OKX + "ticker", timeout=10, params={"instId": f"{asset}-USDT"})
    r.raise_for_status()
    return float(r.json()["data"][0]["last"])


def best_ask(token: str) -> float | None:
    try:
        asks = pm.book(token)["asks"]
    except httpx.HTTPError:   # no order book for this token (404) or an outage: skip the market, keep scanning
        return None
    return asks[0][0] if asks else None


def _intent(strategy: str, m: dict, idx: int, limit: float, meta: dict) -> Intent:
    return Intent(strategy=strategy, venue="polymarket", instrument=m["tokens"][idx], market_id=m["id"],
                  event_id=m["event_id"], label=f"{m['question']} [{m['outcomes'][idx]}]", limit=limit,
                  fee_rate=m["fee_rate"], min_qty=m["min_size"], meta=meta)


def scan_fair(now: float | None = None) -> list[Intent]:
    now = now or time.time()
    out = []
    for series, asset in FAIR_SERIES.items():
        closes = [c for _, c in okx_closes(asset)]
        if len(closes) < 48:
            continue
        spot, vol = okx_last(asset), realized_vol(closes)   # live price: a stale candle close would trade old news
        for ev in pm.events(closed="false", series_id=series, limit=20):
            best = None
            for m in filter(None, map(pm.parse_market, ev.get("markets") or [])):
                left = (m["end_ts"] or 0) - now
                hit = parse_strike(m["question"], {asset: spot})
                if not hit or len(m["prices"]) != 2 or m["closed"] or not m["accepting"] or not FAIR_WINDOW[0] <= left <= FAIR_WINDOW[1]:
                    continue
                m["event_id"] = str(ev["id"])
                p = prob_above(spot, hit[1], vol, left / (365 * 86400))
                if not fair_pick(p, *m["prices"], m["fee_rate"]):   # cheap pre-filter on Gamma's last prices
                    continue
                pick = fair_pick(p, best_ask(m["tokens"][0]), best_ask(m["tokens"][1]), m["fee_rate"])
                if pick and (best is None or pick[2] > best[1][2]):
                    best = (m, pick, {"p_side": p if pick[0] == 0 else 1 - p, "p_model": round(p, 4), "spot": spot, "vol": round(vol, 4), "strike": hit[1]})
            if best:
                m, (idx, px, e), meta = best
                # may walk the book up to the price where the edge is still EDGE (a 5-share level is often absent)
                # p - EDGE less the largest possible fee per share, so the edge still holds at the limit
                limit = min(MAX_PRICE, math.floor((meta["p_side"] - EDGE - m["fee_rate"] * 0.25) * 1000) / 1000)
                if limit < px:
                    continue
                out.append(_intent("fair", m, idx, limit, {**meta, "edge": round(e, 4), "ask": px}))
    return out


def scan_cheap(now: float | None = None) -> list[Intent]:
    if not CHEAP_RULES:
        return []
    now = now or time.time()
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))   # noqa: E731
    out = []
    found = [m for off in (0, 100, 200, 300)   # Gamma serves at most 100 rows per page
             for m in pm.markets(active="true", closed="false", end_date_min=iso(now + CHEAP_WINDOW[0]),
                                 end_date_max=iso(now + CHEAP_WINDOW[1]), volume_num_min=CHEAP_MIN_VOLUME,
                                 order="volume24hr", ascending="false", limit=100, offset=off)]
    for m in found:
        idx = cheap_pick(m["fee_type"], m["prices"])
        if idx is None or not m["accepting"]:
            continue
        ask = best_ask(m["tokens"][idx])
        if ask is not None and cheap_pick(m["fee_type"], [ask]) is not None:
            limit = min(MAX_PRICE, cheap_band(m["fee_type"])[1])
            out.append(_intent("cheap", m, idx, limit, {"fee_type": m["fee_type"], "ask": ask}))
    return out
