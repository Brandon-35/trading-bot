"""Second opinion on the Binance signal: python -m trader.edge_audit [--signal pullback] [--from 2021-10]

Differs from backtest.py where that one flatters the result:
  universe   the top 30 alts by the PREVIOUS day's quote volume, day by day, delisted coins included (no survivorship)
  funding    real funding payments charged
  portfolio  one account with the live caps: 3 positions, 2 per side (3 in volatility mode), 6 entries a day
  error bar  bootstrap over whole weeks, because alts move together and trades in one week are not independent
Data: https://data.binance.vision (public archive, reachable from hosts where fapi.binance.com answers 451).

Limits: entry at the close of the signal bar (the live loop acts minutes later); a delisted coin exits at its last close;
the funding + long/short crowding filter is not applied (no long/short history)."""
import argparse
import calendar
import csv
import io
import json
import os
import random
import re
import time
import zipfile
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import backtest as bt
from . import signals as sg
from .risk import V2Limits

FILES = "https://data.binance.vision/"
LIST = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
CACHE = os.path.join(os.path.dirname(bt.CACHE), "vision")
MIN_NOTIONAL = 5.0
H4, DAY, WEEK = 14_400_000, 86_400_000, 7 * 86_400_000
SELECTED_ON = "2024-12-07"      # the signal was picked on the 720 days from here to 2026-11-27: earlier data is unseen
CHOSEN = "2026-11-27"


def ms(day: str) -> int:
    return calendar.timegm(time.strptime(day, "%Y-%m-%d")) * 1000


def _get(cl: httpx.Client, url: str, **kw) -> httpx.Response:
    for k in range(4):
        try:
            r = cl.get(url, **kw)
            if r.status_code < 500:
                r.raise_for_status()
                return r
        except httpx.TransportError:
            pass
        time.sleep(1 + 2 * k)
    raise RuntimeError(f"no answer: {url}")


def listing(cl, prefix: str, tag: str, delimiter: str = "") -> list[str]:
    out, marker = [], ""
    while True:
        x = _get(cl, LIST, params={"prefix": prefix, "marker": marker, "delimiter": delimiter}).text
        got = re.findall(f"<{tag}>([^<]+)</{tag}>", x.split("</Marker>")[-1] if "</Marker>" in x else x)
        got = [g for g in got if g != prefix]
        out += got
        if "<IsTruncated>true" not in x or not got:
            return out
        marker = got[-1]


def _rows(cl, key: str) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(_get(cl, FILES + key).content)) as z:
        return [r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r and r[0].isdigit()]


def _keys(cl, folder: str, sid: str, tail: str, since: str) -> list[str]:
    """Monthly files from `since`, plus the daily files of the month that has no monthly file yet."""
    pick = lambda ks: [k for k in ks if k.endswith(".zip")]   # noqa: E731
    month = lambda k: re.search(r"(\d{4}-\d{2})(-\d{2})?\.zip$", k).group(1)   # noqa: E731
    mk = [k for k in pick(listing(cl, f"data/futures/um/monthly/{folder}/{sid}/{tail}", "Key")) if month(k) >= since]
    now = time.strftime("%Y-%m", time.gmtime())
    dk = pick(listing(cl, f"data/futures/um/daily/{folder}/{sid}/{tail}{sid}-4h-{now}", "Key")) if folder == "klines" else []
    return mk + dk


def fetch(cl, kind: str, sid: str, since: str) -> list:
    """kind klines -> [[t, o, h, l, c, v, quote volume]], fundingRate -> [[t, rate]]; cached per symbol."""
    path = os.path.join(CACHE, f"{kind}_{sid}_{since}.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    rows = {}
    for k in _keys(cl, kind, sid, "4h/" if kind == "klines" else "", since):
        for r in _rows(cl, k):
            rows[int(r[0])] = [int(r[0]), *map(float, r[1:6]), float(r[7])] if kind == "klines" else [int(r[0]), float(r[2])]
    out = [rows[t] for t in sorted(rows)]
    os.makedirs(CACHE, exist_ok=True)
    with open(path + ".part", "w") as f:
        json.dump(out, f)
    os.replace(path + ".part", path)
    return out


def alive(rows: list) -> list:
    """Rows up to the last traded bar: after a delisting the archive repeats the last price with zero volume for years,
    and a trade still open there would block one of the three slots for good (FTT, 2022-11)."""
    n = len(rows)
    while n and rows[n - 1][6] == 0:
        n -= 1
    return rows[:n]


def tradfi(rows: list) -> bool:
    """A tokenised stock or commodity: the archive does not label them (the live bot drops them by underlyingType), but
    their volume dies at the weekend, a coin's does not. Uses volume only, never price."""
    med = lambda x: sorted(x)[len(x) // 2] if x else 0.0   # noqa: E731
    wk = [[r[6] for r in rows if ((r[0] // DAY + 3) % 7 >= 5) is flag] for flag in (True, False)]   # 1970-01-01 = Thursday
    return min(map(len, wk)) >= 12 and med(wk[0]) < 0.35 * med(wk[1])


def daily_universe(kl: dict, n: int = 30) -> dict[int, list[str]]:
    """{day start ms: symbols ranked by the quote volume of the day before}."""
    vol: dict = {}
    for s, rows in kl.items():
        for r in rows:
            d = r[0] // DAY * DAY + DAY
            vol.setdefault(d, {})[s] = vol.get(d, {}).get(s, 0.0) + r[6]
    return {d: sorted(v, key=v.get, reverse=True)[:n] for d, v in vol.items()}


def funding_r(t: dict, fr: list) -> float:
    """R paid (-) or received (+) as funding while the trade was open; half size after TP1. Price taken as the entry."""
    ts = [x[0] for x in fr]
    lo, hi = bisect_right(ts, t["t_in"] + H4 + 60_000), bisect_right(ts, t["t_out"] + 60_000)
    d = 1 if t["side"] == "long" else -1
    return sum(-d * rate * (0.5 if t["t_half"] is not None and when > t["t_half"] + H4 else 1.0) for when, rate in fr[lo:hi]) \
        * t["entry"] / t["dist"]


def candidates(kl: dict, btc_rows: list, uni: dict, signal: str) -> dict[int, list]:
    """{bar open ms: [(rank, symbol, side, candles, atr, i, vol_mode)]} for every signal on a coin in that day's universe."""
    btc, fn, out = sg.to_candles([r[:6] for r in btc_rows]), sg.SIGNALS[signal], {}
    rank = {d: {s: k for k, s in enumerate(v)} for d, v in uni.items()}
    for s in sorted({s for v in uni.values() for s in v}):
        c = sg.to_candles([r[:6] for r in kl[s]])
        if len(c["c"]) < sg.warm(c) + 2 if len(c["c"]) > 1 else True:
            continue
        b, a = sg.align(c, btc), sg.atr(c)
        for i in range(sg.warm(c), len(c["c"]) - 1):
            k = rank.get((c["t"][i] + H4) // DAY * DAY, {}).get(s)
            if k is not None and a[i] > 0 and (side := fn(c, b, i)):
                out.setdefault(c["t"][i], []).append((k, s, side, c, a, i, sg.volatility_mode(c, b, i)))
    return out


def portfolio(cand: dict, mult: float, lim: V2Limits | None = None, base: float | None = None) -> list[dict]:
    """Trades one account would have taken, in the order the live scan sees them (by volume rank inside a bar).
    base = account size in USDT: entries whose size falls under the 5 USDT exchange minimum are dropped, as live does."""
    lim, openp, out, per_day = lim or V2Limits(), [], [], {}
    for t in sorted(cand):
        now = t + H4
        openp = [p for p in openp if p["t_out"] + H4 > now]
        for _, s, side, c, a, i, vol in sorted(cand[t], key=lambda x: x[0]):
            same = lim.vol_max_same_side if vol else lim.max_same_side
            if (len(openp) >= lim.max_positions or any(p["symbol"] == s for p in openp)
                    or sum(p["side"] == side for p in openp) >= same or per_day.get(now // DAY, 0) >= lim.max_entries_day):
                continue
            if base and base * lim.risk_pct < MIN_NOTIONAL * mult * a[i] / c["c"][i]:
                continue
            tr = bt.walk(c, a, i, side, mult)[0] | {"symbol": s, "vol": vol}
            openp.append(tr)
            out.append(tr)
            per_day[now // DAY] = per_day.get(now // DAY, 0) + 1
    return out


def week_ci(trades: list[dict], draws: int = 4000, seed: int = 7) -> tuple[float, float]:
    """95 % interval of the mean R, resampling whole weeks."""
    weeks: dict = {}
    for t in trades:
        weeks.setdefault(t["t_in"] // WEEK, []).append(t["r"])
    w, rng, means = [(sum(v), len(v)) for v in weeks.values()], random.Random(seed), []
    for _ in range(draws):
        x = rng.choices(w, k=len(w))
        means.append(sum(a for a, _ in x) / sum(n for _, n in x))
    means.sort()
    return means[int(0.025 * draws)], means[int(0.975 * draws)]


def gate_pass(rs: list[float], edge: float, n: int, need: float = 0.10, draws: int = 20000, seed: int = 7) -> float:
    """How often n trades average >= `need` when the true mean is `edge` (observed R list, shifted)."""
    m, rng = sum(rs) / len(rs), random.Random(seed)
    x = [r - m + edge for r in rs]
    return sum(sum(rng.choices(x, k=n)) / n >= need for _ in range(draws)) / draws


def line(name: str, tr: list[dict]) -> str:
    if len(tr) < 2:
        return f"{name:<44}{len(tr):>6}"
    rs, (lo, hi) = [t["r"] for t in tr], week_ci(tr)
    return (f"{name:<44}{len(rs):>6}{sum(r > 0 for r in rs) / len(rs) * 100:>7.1f}{sum(rs) / len(rs):>+8.3f}"
            f"   [{lo:+.3f}, {hi:+.3f}]{bt.stats(tr, 1)['max_dd_r']:>8.1f}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--signal", default="pullback", choices=list(sg.SIGNALS))
    p.add_argument("--from", dest="since", default="2021-10")
    p.add_argument("--top", type=int, default=30)
    p.add_argument("--json", help="also write the trades here")
    a = p.parse_args()
    cl = httpx.Client(timeout=40, limits=httpx.Limits(max_connections=24))
    pre = "data/futures/um/monthly/klines/"
    ids = [x[len(pre):-1] for x in listing(cl, pre, "Prefix", "/") if x.endswith("USDT/")]
    skip = {b + "USDT" for b in sg.NON_CRYPTO | sg.REGIME_ONLY | {"USDC", "BTCDOM", "DEFI", "FOOTBALL", "BLUEBIRD", "ANTHROPIC"}}
    ids = [s for s in ids if s not in skip]
    with ThreadPoolExecutor(24) as ex:
        kl = dict(zip(ids, ex.map(lambda s: fetch(cl, "klines", s, a.since), ids)))
        stocks = [s for s, r in kl.items() if tradfi(r)]
        kl = {s: x for s, r in kl.items() if s not in stocks and (x := alive(r))}
        btc = fetch(cl, "klines", "BTCUSDT", a.since)
        uni = daily_universe(kl, a.top)
        cand = candidates(kl, btc, uni, a.signal)
        mult = sg.stop_mult(a.signal)
        raw, small = portfolio(cand, mult), portfolio(cand, mult, base=18.74)
        free = portfolio(cand, mult, V2Limits(max_positions=999, max_same_side=999, vol_max_same_side=999, max_entries_day=999))
        names = sorted({t["symbol"] for t in raw + small + free})
        fr = dict(zip(names, ex.map(lambda s: fetch(cl, "fundingRate", s, a.since), names)))
    last = btc[-1][0]
    tr, small, free = ([t | {"r": t["r"] + funding_r(t, fr[t["symbol"]])} for t in x] for x in (raw, small, free))
    dead = sum(r[-1][0] < last - 7 * DAY for r in kl.values())
    day = lambda x: time.strftime("%Y-%m-%d", time.gmtime(x / 1000))   # noqa: E731
    print(f"{a.signal}: {len(kl)} coins ({dead} no longer trade), universe top {a.top} per day, trades {day(tr[0]['t_in'])} .. {day(last)}")
    print(f"left out as stock/commodity tokens ({len(stocks)}): {' '.join(s[:-4] for s in stocks)}")
    print(f"coins without funding data: {sum(not v for v in fr.values())} of {len(fr)}")
    print(f"{'':<44}{'n':>6}{'win%':>7}{'avgR':>8}   {'95% (weeks)':<18}{'maxDD R':>8}")
    print(line("all, fees only", raw))
    print(line("all, fees + funding", tr))
    for slip in (0.0002, 0.0005):
        print(line(f"  + {slip:.2%} slippage per side", [t | {"r": t["r"] - 2 * slip * t["entry"] / t["dist"]} for t in tr]))
    s0, s1 = ms(SELECTED_ON), ms(CHOSEN)
    print(line(f"unseen, before {SELECTED_ON}", [t for t in tr if t["t_in"] < s0]))
    print(line("used to pick the signal", [t for t in tr if s0 <= t["t_in"] < s1]))
    print(line(f"after the choice, {CHOSEN} on", [t for t in tr if t["t_in"] >= s1]))
    for y in sorted({day(t["t_in"])[:4] for t in tr}):
        print(line(f"  year {y}", [t for t in tr if day(t["t_in"])[:4] == y]))
    for side in ("long", "short"):
        print(line(f"  {side}", [t for t in tr if t["side"] == side]))
    print("every signal, one trade per coin, no cap on open positions (bigger sample):")
    print(line("  all", free))
    print(line(f"  unseen, before {SELECTED_ON}", [t for t in free if t["t_in"] < s0]))
    print(line("  used to pick the signal", [t for t in free if s0 <= t["t_in"] < s1]))
    print(line("  stop <= 3.7 % (what 18.74 USDT can size)", [t for t in free if t["dist"] / t["entry"] <= 0.0375]))
    months = (last - tr[0]["t_in"]) / DAY / 30.4
    print(line("  only what 18.74 USDT can size", small))
    print(f"trades a month: {len(tr) / months:.1f}, with 18.74 USDT: {len(small) / months:.1f}")
    rs = [t["r"] for t in tr]
    print("chance that n trades average >= +0.10R:   " + "".join(f"n={n:<6}" for n in (30, 100, 300, 600)))
    for e in (0.0, 0.10, 0.20):
        print(f"  true edge {e:+.2f}R                          " + "".join(f"{gate_pass(rs, e, n):<8.0%}" for n in (30, 100, 300, 600)))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(tr, f)
    return tr


if __name__ == "__main__":
    main()
