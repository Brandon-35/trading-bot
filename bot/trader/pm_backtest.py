"""Backtest of the two Polymarket strategies on resolved markets (public data, cached under bot/.cache/pm/).

  python -m trader.pm_backtest fair  [--days 45]
  python -m trader.pm_backtest cheap [--days 80] [--every 3]
  python -m trader.pm_backtest fills [--sample 300]     cheap bands re-checked on real taker fills

Honesty rules:
- Markets come from a fixed rule (series id / end-date range / volume floor / id modulo), never from a current list.
- The price history is not a book. Every entry pays SLIP on top of the recorded price, plus the taker fee from the
  market's own feeSchedule. The result is also printed with twice the slippage.
- fair: the model sees the spot candle that closed at or before the decision time, the market price is the bucket
  at that time (same age or newer), so timing errors count against the strategy.
- cheap: the band is picked on the first 60 % of markets by end date (train) and judged on the rest (test).
- cheap: the volume floor uses a market's final volume, the live scan its volume at entry time, so the backtest
  includes markets the live scan would have met too early to pass the floor.
- History retention limits the sample: 5-minute bars exist for about 45 days, 30-minute bars for about 100 days.
- 1R = premium + fee (the whole stake); a win pays (1 - cost) / cost R. Outcomes are held to resolution.
"""
import argparse
import bisect
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor

from . import pm_strategies as st
from . import polymarket as pm

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "pm")
SLIP = 0.01
BANDS = [(0.03, 0.10), (0.10, 0.20), (0.20, 0.30), (0.30, 0.40), (0.40, 0.60), (0.60, 0.80), (0.80, 0.97)]
ISO = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))   # noqa: E731


def cached(name: str, build):
    path = os.path.join(CACHE, name + ".json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    text = json.dumps(build())
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return json.loads(text)   # same shape (lists, not tuples) as a cache hit


def r_multiple(price: float, fee_rate: float, payout: float, slip: float = SLIP) -> float:
    c = st.cost(min(price + slip, 0.999), fee_rate)
    return (payout - c) / c


def summary(rs: list[float]) -> dict:
    n = len(rs)
    if not n:
        return {"n": 0, "win": 0.0, "avg_r": 0.0, "t": 0.0, "max_dd_r": 0.0}
    avg = sum(rs) / n
    sd = math.sqrt(sum((r - avg) ** 2 for r in rs) / (n - 1)) if n > 1 else 0.0
    eq = peak = dd = 0.0
    for r in rs:   # drawdown in R with one unit of risk per trade, in entry order
        eq += r
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"n": n, "win": sum(r > 0 for r in rs) / n, "avg_r": avg, "t": avg / (sd / math.sqrt(n)) if sd else 0.0,
            "max_dd_r": dd}


def _hist(job):
    m, start, end, bucket = job
    try:
        return m["id"], pm.history(m["tokens"][0], start=start, end=end, bucket=bucket)
    except Exception as e:   # one missing series must not kill the run
        return m["id"], {"error": type(e).__name__}


def with_history(ms: list[dict], window: tuple, bucket: int) -> list[dict]:
    """Attach the YES-token series inside [end - window[1], end - window[0]] to each market."""
    jobs = [(m, m["end_ts"] - window[1], m["end_ts"] - window[0], bucket) for m in ms]
    with ThreadPoolExecutor(6) as pool:
        got = dict(pool.map(_hist, jobs))
    return [{**m, "hist": got[m["id"]]} for m in ms if isinstance(got[m["id"]], list) and got[m["id"]]]


def resolved(m: dict) -> bool:
    return m["closed"] and sorted(m["prices"]) == [0.0, 1.0] and bool(m["end_ts"])


# ---- fair -------------------------------------------------------------------------------------------------------

def fetch_fair(days: int, now: int) -> dict:
    ms = []
    for series in st.FAIR_SERIES:
        for off in range(0, 400, 50):
            page = pm.events(closed="true", series_id=series, limit=50, offset=off, order="endDate", ascending="false",
                             end_date_min=ISO(now - days * 86400), end_date_max=ISO(now - 3600))
            for ev in page:
                for m in filter(None, map(pm.parse_market, ev.get("markets") or [])):
                    if resolved(m):
                        ms.append({**m, "event_id": str(ev["id"]), "asset": st.FAIR_SERIES[series]})
            if len(page) < 50:
                break
    spot = {a: st.okx_closes(a, (days + 9) * 288, "5m", before_ms=now * 1000) for a in set(st.FAIR_SERIES.values())}
    return {"markets": with_history(ms, (0, st.FAIR_WINDOW[1]), 300), "spot": spot}


def run_fair(data: dict, edge: float = st.EDGE, slip: float = SLIP) -> list[dict]:
    """One entry per event: at each full hour inside the window, the strike with the largest edge that clears it."""
    spot = {a: ([t for t, _ in rows], [c for _, c in rows]) for a, rows in data["spot"].items()}
    events: dict = {}
    for m in data["markets"]:
        events.setdefault(m["event_id"], []).append(m)
    trades = []
    for ms in events.values():
        end, asset = ms[0]["end_ts"], ms[0]["asset"]
        ts_, cl = spot[asset]
        first = (end - st.FAIR_WINDOW[1]) // 3600 * 3600 + 3600
        for t in range(first, end - st.FAIR_WINDOW[0] + 1, 3600):
            i = bisect.bisect_right(ts_, t - 300)        # candle opened at t-300 closed at t
            if i < 168 * 12:
                continue
            s, vol = cl[i - 1], st.realized_vol(cl[i - 168 * 12:i:12])
            best = None
            for m in ms:
                hit = st.parse_strike(m["question"], {asset: s})
                j = bisect.bisect_right(m["hist"], [t, 9e9])
                if not hit or not j or t - m["hist"][j - 1][0] > 900:
                    continue
                yes = m["hist"][j - 1][1]
                p = st.prob_above(s, hit[1], vol, (end - t) / (365 * 86400))
                pick = st.fair_pick(p, yes + slip, 1 - yes + slip, m["fee_rate"], edge)
                if pick and (best is None or pick[2] > best[1][2]):
                    best = (m, pick, p)
            if best:
                m, (idx, px, e), p = best
                trades.append({"t": t, "asset": asset, "q": m["question"], "side": idx, "px": px, "p_model": p,
                               "edge": e, "r": r_multiple(px, m["fee_rate"], m["prices"][idx], 0.0)})
                break
    return sorted(trades, key=lambda x: x["t"])


# ---- cheap ------------------------------------------------------------------------------------------------------

def fetch_cheap(days: int, every: int, now: int) -> list[dict]:
    ms = [m for m in pm.markets_keyset(max_pages=400, closed="true", limit=100, volume_num_min=st.CHEAP_MIN_VOLUME,
                                       end_date_min=ISO(now - days * 86400), end_date_max=ISO(now - 86400))
          if resolved(m) and int(m["id"]) % every == 0 and "5m_15m" not in m["fee_type"]
          and (m["start_ts"] or 0) < m["end_ts"] - st.CHEAP_WINDOW[0]]
    return with_history(ms, st.CHEAP_WINDOW, 1800)


def cheap_trades(ms: list[dict], band: tuple, slip: float = SLIP) -> list[dict]:
    """First time either outcome's price is inside the band during the window: buy it, hold to resolution."""
    out = []
    for m in ms:
        for t, yes in m["hist"]:
            idx = next((i for i, px in enumerate((yes, 1 - yes)) if band[0] <= px <= band[1]), None)
            if idx is not None:
                px = (yes, 1 - yes)[idx]
                out.append({"t": t, "end": m["end_ts"], "fee_type": m["fee_type"], "px": px, "event": m["event_id"],
                            "r": r_multiple(px, m["fee_rate"], m["prices"][idx], slip)})
                break
    out, seen = sorted(out, key=lambda x: x["t"]), set()
    # one trade per event, as the live engine holds one position per event (a match has many correlated markets)
    return [x for x in out if not (x["event"] in seen or seen.add(x["event"]))]


def cheap_fills(ms: list[dict], band: tuple, pages: int = 3) -> dict:
    """Execution check of one band on real fills: the earliest taker BUY inside the window at a price in the band
    proves that price could be paid. Compared with the mid-price result on the same markets."""
    def one(m):
        try:
            tr = pm.trades(m["condition"], pages=pages)
        except Exception:
            return None
        lo, hi = m["end_ts"] - st.CHEAP_WINDOW[1], m["end_ts"] - st.CHEAP_WINDOW[0]
        hit = [t for t in tr if t["side"] == "BUY" and lo <= t["ts"] <= hi and band[0] <= t["price"] <= band[1]
               and t["token"] in m["tokens"]]
        covered = bool(tr) and (len(tr) < pages * 1000 or tr[-1]["ts"] <= lo)   # fetched back to the window start
        if not hit or not covered:   # an uncovered market would be judged on a later fill than the first one
            return {"covered": covered, "r": None}
        t = min(hit, key=lambda x: x["ts"])
        return {"covered": covered, "r": r_multiple(t["price"], m["fee_rate"], m["prices"][m["tokens"].index(t["token"])], 0.0)}
    first = {}
    for m in sorted(ms, key=lambda m: m["id"]):   # one market per event, fixed rule (lowest id)
        first.setdefault(m["event_id"], m)
    ms = list(first.values())
    with ThreadPoolExecutor(6) as pool:
        got = [g for g in pool.map(one, ms) if g]
    return {"markets": len(got), "covered": sum(g["covered"] for g in got),
            "fills": summary([g["r"] for g in got if g["r"] is not None]),
            "mid": summary([x["r"] for x in cheap_trades(ms, band)])}


def group(fee_type: str) -> str:
    return fee_type.split("_fees")[0].split("_prices")[0]


def run_cheap(ms: list[dict], slip: float = SLIP) -> list[dict]:
    """Per fee group and band: train (first 60 % by end date) and test statistics."""
    cut = sorted(m["end_ts"] for m in ms)[int(len(ms) * 0.6)] if ms else 0
    rows = []
    for g in sorted({group(m["fee_type"]) for m in ms} | {"ALL"}):
        sub = [m for m in ms if g == "ALL" or group(m["fee_type"]) == g]
        for band in BANDS:
            tr = cheap_trades(sub, band, slip)
            rows.append({"group": g, "band": band, "train": summary([x["r"] for x in tr if x["end"] < cut]),
                         "test": summary([x["r"] for x in tr if x["end"] >= cut])})
    return rows


def fmt(s: dict) -> str:
    return f"{s['n']:>5} {s['win'] * 100:>5.1f}% {s['avg_r']:>+7.3f}R t={s['t']:>+5.2f} dd={s['max_dd_r']:>5.1f}R"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strategy", choices=["fair", "cheap", "fills"])
    ap.add_argument("--days", type=int)
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--sample", type=int, default=300)
    a = ap.parse_args()
    now = int(time.time()) // 86400 * 86400
    if a.strategy == "fair":
        days = a.days or 45
        data = cached(f"fair_{days}_{now}", lambda: fetch_fair(days, now))
        print(f"fair: {len(data['markets'])} resolved strike markets with history, {days} days")
        for edge in (0.03, 0.05, 0.08, 0.12):
            for slip in (SLIP, 2 * SLIP):
                tr = run_fair(data, edge, slip)
                half = len(tr) // 2
                print(f"edge>={edge:.2f} slip={slip:.2f} all {fmt(summary([x['r'] for x in tr]))} | first half "
                      f"{fmt(summary([x['r'] for x in tr[:half]]))} | second half {fmt(summary([x['r'] for x in tr[half:]]))}")
    elif a.strategy == "fills":
        days = a.days or 80
        ms = cached(f"cheap_{days}_{a.every}_{now}", lambda: fetch_cheap(days, a.every, now))
        for g, band in (("sports", (0.03, 0.10)), ("sports", (0.10, 0.20)), ("zero", (0.20, 0.30)), ("crypto", (0.20, 0.30))):
            sub = sorted((m for m in ms if group(m["fee_type"]) == g and cheap_trades([m], band)), key=lambda m: m["id"])
            first = {}
            for m in sub:
                first.setdefault(m["event_id"], m)
            sub = list(first.values())
            sub = sub[::max(1, len(sub) // a.sample)][:a.sample]
            res = cheap_fills(sub, band)
            print(f"{g} {band[0]:.2f}-{band[1]:.2f}: {res['markets']} markets ({res['covered']} with trades back to the "
                  f"window start) | real fills {fmt(res['fills'])} | mid price, same markets {fmt(res['mid'])}")
    else:
        days = a.days or 80
        ms = cached(f"cheap_{days}_{a.every}_{now}", lambda: fetch_cheap(days, a.every, now))
        print(f"cheap: {len(ms)} resolved markets with history (id % {a.every} == 0, volume >= {st.CHEAP_MIN_VOLUME}), {days} days")
        for slip in (SLIP, 2 * SLIP):
            print(f"-- slip {slip:.2f}: group band | train | test")
            for row in run_cheap(ms, slip):
                if row["train"]["n"] + row["test"]["n"] >= 30:
                    print(f"{row['group']:<20} {row['band'][0]:.2f}-{row['band'][1]:.2f} | {fmt(row['train'])} | {fmt(row['test'])}")


if __name__ == "__main__":
    main()
