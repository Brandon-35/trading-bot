"""Polymarket read-only data adapter: market metadata (Gamma), order books (CLOB), price history and trades
(Data API v2). Public GET endpoints only, no keys, no wallet, and no order endpoint exists in this module.

Market text (question, outcome names) is third-party input: it goes through clean() before it is stored or shown,
it is never parsed for anything but a strict numeric pattern, and it never influences an order size."""
import json
import re
import time
import unicodedata
from datetime import datetime

import httpx

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
DATA = "https://data-api.polymarket.com/v2"
_http: httpx.Client | None = None


def _get(url: str, **params):
    global _http
    if _http is None:   # Gamma serves pages above 50 rows compressed only; httpx sends Accept-Encoding: gzip
        _http = httpx.Client(timeout=15, headers={"User-Agent": "paperx-readonly/1.0"})
    for attempt in range(3):
        r = _http.get(url, params={k: v for k, v in params.items() if v is not None})
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 * (attempt + 1))
            continue
        break
    r.raise_for_status()
    return r.json()


def clean(text, n: int = 120) -> str:
    """Market text made safe to log and to post: no control characters, links, mentions or markdown."""
    s = re.sub(r"https?://\S+|\S+\.(?:gg|com|io|xyz|net|org)/\S*", "", str(text or ""))
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LNPZ" or c in "$%+=^")   # no emoji, bidi or control chars
    s = re.sub(r"[\x00-\x1f\x7f`*_~|<>@#\[\]()\\]", " ", s)
    return re.sub(r"\s+", " ", s).strip()[:n]


def ts(iso: str | None) -> int | None:
    """'2026-12-20T00:00:00Z' or '2026-12-20 02:53:44.39+00' -> unix seconds."""
    if not iso:
        return None
    try:
        s = re.sub(r"\.\d+", "", iso.strip().replace(" ", "T").replace("Z", "+00:00"))
        return int(datetime.fromisoformat(s + (":00" if re.search(r"[+-]\d\d$", s) else "")).timestamp())
    except ValueError:
        return None


def fee(rate: float, price: float, shares: float) -> float:
    """Taker fee in USDC: shares x rate x p x (1 - p), 5 decimals (docs.polymarket.com/trading/fees). Makers pay 0."""
    return round(shares * rate * price * (1 - price), 5)


def parse_market(m: dict) -> dict | None:
    """Gamma market -> the fields the engine uses; None when it is not a plain two-outcome CLOB market."""
    try:
        tokens, outcomes = json.loads(m["clobTokenIds"]), json.loads(m["outcomes"])
        prices = [float(p) for p in json.loads(m.get("outcomePrices") or "[]")]
        if len(tokens) != 2 or len(outcomes) != 2:
            return None
        sched = m.get("feeSchedule") or {}
        rate = float(sched.get("rate", 0.05 if m.get("feesEnabled") else 0.0))   # unknown schedule: assume the top rate
        return {"id": str(m["id"]), "condition": m.get("conditionId"), "question": clean(m.get("question")),
                "tokens": [str(t) for t in tokens], "outcomes": [clean(o, 30) for o in outcomes], "prices": prices,
                "end_ts": ts(m.get("endDate")), "start_ts": ts(m.get("startDate")), "closed": bool(m.get("closed")),
                "closed_ts": ts(m.get("closedTime")), "volume": float(m.get("volumeNum") or 0),
                "volume24h": float(m.get("volume24hr") or 0), "liquidity": float(m.get("liquidityNum") or 0),
                "fee_rate": rate, "fee_type": str(m.get("feeType") or "none"),
                "min_size": float(m.get("orderMinSize") or 5), "tick": float(m.get("orderPriceMinTickSize") or 0.01),
                "event_id": str((m.get("events") or [{}])[0].get("id") or m["id"]),
                "accepting": bool(m.get("acceptingOrders", True)), "neg_risk": bool(m.get("negRisk"))}
    except (KeyError, ValueError, TypeError):
        return None


def markets(**params) -> list[dict]:
    return [p for p in map(parse_market, _get(GAMMA + "/markets", **params)) if p]


def market(market_id: str) -> dict | None:
    return parse_market(_get(f"{GAMMA}/markets/{market_id}"))


def markets_keyset(max_pages: int = 50, **params):
    """Deep pagination (plain offsets stop at a few thousand rows). Yields parsed markets."""
    cursor = None
    for _ in range(max_pages):
        page = _get(GAMMA + "/markets/keyset", after_cursor=cursor, **params)
        yield from (p for p in map(parse_market, page.get("markets") or []) if p)
        cursor = page.get("next_cursor")
        if not cursor:
            return


def events(**params) -> list[dict]:
    """Raw Gamma events; each has 'markets' (parse with parse_market) and 'slug'."""
    return _get(GAMMA + "/events", **params)


def book(token: str) -> dict:
    """{'bids': [(price, size)] best first, 'asks': [(price, size)] best first}."""
    b = _get(CLOB + "/book", token_id=token)
    def side(rows, rev):   # third-party numbers: keep only real price levels (drops NaN, inf, 0 and out-of-range)
        lv = ((float(x["price"]), float(x["size"])) for x in rows or [])
        return sorted(((p, q) for p, q in lv if 0 < p < 1 and 0 < q < 1e12), reverse=rev)
    return {"bids": side(b.get("bids"), True), "asks": side(b.get("asks"), False)}


def history(token: str, start: int | None = None, end: int | None = None, bucket: int | None = None) -> list[tuple]:
    """[(ts, price)] oldest first. Without start: the market's whole life at the server's bucket width."""
    out, cursor = [], None
    window = {"start": start, "end": end} if start else {"interval": "max"}
    for _ in range(20):
        page = _get(DATA + "/prices-history", token_id=token, bucket_seconds=bucket, cursor=cursor, **window)
        out += [(int(p["timestamp"]), float(p["price"])) for p in page.get("data") or []]
        cursor = (page.get("pagination") or {}).get("next_cursor")
        if not cursor or not (page.get("pagination") or {}).get("has_more"):
            break
    return sorted(set(out))


def trades(condition: str, limit: int = 1000, pages: int = 1, taker_only: bool = True) -> list[dict]:
    """Fills of one market, newest first: [{ts, price, size, side, token}]. taker_only=False adds the maker rows."""
    out, cursor = [], None
    for _ in range(pages):
        page = _get(DATA + "/trades", condition=condition, limit=limit, cursor=cursor,
                    taker_only=None if taker_only else "false")
        out += [{"ts": int(r["timestamp"]), "price": float(r["price"]), "size": float(r["size"]),
                 "side": r.get("side"), "token": str(r.get("token_id"))} for r in page.get("data") or []]
        cursor = (page.get("pagination") or {}).get("next_cursor")
        if not cursor or not (page.get("pagination") or {}).get("has_more"):
            break
    return out


def settlement(m: dict, token: str) -> float | None:
    """Payout per share once the market is closed (1, 0, or 0.5 for a split resolution); None while it trades."""
    if not m or not m["closed"] or len(m["prices"]) != 2 or token not in m["tokens"]:
        return None
    p = m["prices"][m["tokens"].index(token)]
    return p if p in (0.0, 0.5, 1.0) else None   # closed but not finalised yet: wait
