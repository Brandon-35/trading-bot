"""Read-only third-party market data for the committee: Polymarket odds, perp funding/OI on other venues, Deribit DVOL.
Everything is public (no keys), 5 s timeouts, and every function returns {} / None on error. Never any order endpoint."""
import json
import logging
import time

import ccxt
import httpx

log = logging.getLogger("venues")
GAMMA_SEARCH = "https://gamma-api.polymarket.com/public-search"
DERIBIT = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
TIMEOUT = 5
_KEYS = ("bitcoin", "btc", "ethereum", "eth ")
_VENUES = {"hyperliquid": lambda: ccxt.hyperliquid({"timeout": 5000}),
           "bybit": lambda: ccxt.bybit({"timeout": 5000, "options": {"defaultType": "swap"}}),
           "okx": lambda: ccxt.okx({"timeout": 5000, "options": {"defaultType": "swap"}})}
_ex: dict = {}      # venue -> ccxt instance (markets cached on it)
_down: set = set()  # venues that failed load_markets (geo-blocked or unreachable): skipped until restart


def parse_polymarket(rows: list[dict], limit: int = 6) -> list[dict]:
    """BTC/ETH price questions with a Yes probability, biggest volume first."""
    out = []
    for m in rows:
        q = m.get("question") or ""
        if not any(k in (q + " ").lower() for k in _KEYS):
            continue
        try:
            outcomes, prices = json.loads(m["outcomes"]), json.loads(m["outcomePrices"])
            yes = float(prices[outcomes.index("Yes")])
            out.append({"id": "pm:" + str(m["id"]), "question": q[:200], "yes_prob": round(yes, 3),
                        "volume": round(float(m.get("volume") or 0)), "end_date": (m.get("endDate") or "")[:10]})
        except (KeyError, ValueError, TypeError, IndexError):
            continue
    return sorted(out, key=lambda x: x["volume"], reverse=True)[:limit]


def polymarket() -> list[dict]:
    """Top volume-active BTC and ETH price markets (3 each) via Gamma public-search; plain /markets rarely lists them."""
    out = []
    for q in ("bitcoin price", "ethereum price"):
        try:
            r = httpx.get(GAMMA_SEARCH, timeout=TIMEOUT, params={"q": q, "limit_per_type": 5, "events_status": "active"})
            r.raise_for_status()
            rows = [m for e in r.json().get("events", []) for m in e.get("markets", [])
                    if m.get("active") and not m.get("closed")]
            out += parse_polymarket(rows, 3)
        except Exception as e:
            log.warning("polymarket %r failed: %s", q, type(e).__name__)
    return out


def dvol() -> float | None:
    try:
        end = int(time.time() * 1000)
        r = httpx.get(DERIBIT, timeout=TIMEOUT, params={"currency": "BTC", "resolution": 3600,
                                                        "start_timestamp": end - 7_200_000, "end_timestamp": end})
        r.raise_for_status()
        return float(r.json()["result"]["data"][-1][4])   # [ts, open, high, low, close]
    except Exception as e:
        log.warning("dvol failed: %s", type(e).__name__)
        return None


def _get(venue: str):
    if venue in _down:
        return None
    if venue not in _ex:
        try:
            ex = _VENUES[venue]()
            ex.load_markets()
            _ex[venue] = ex
        except Exception as e:
            log.warning("venue %s unavailable: %s", venue, type(e).__name__)
            _down.add(venue)
            return None
    return _ex[venue]


def map_symbol(symbol: str, venue: str, markets=None) -> str | None:
    """Binance 'SOL/USDT:USDT' -> the venue's perp symbol, or None when it does not list it."""
    base = symbol.split("/")[0]
    if venue == "hyperliquid":
        cands = [f"{base}/USDC:USDC"] + ([f"K{base[4:]}/USDC:USDC"] if base.startswith("1000") else [])
    else:
        cands = [symbol]
    if markets is None:
        return cands[0]
    return next((c for c in cands if c in markets), None)


def basis_bps(mark: float | None, ref: float | None) -> float | None:
    return round((mark / ref - 1) * 1e4, 1) if mark and ref else None


def perp_context(symbol: str, binance_mark: float | None = None) -> dict:
    """{venue: {funding, open_interest, mark, basis_bps_vs_binance}}; venues that fail are left out."""
    out = {}
    for venue in _VENUES:
        try:
            ex = _get(venue)
            sym = ex and map_symbol(symbol, venue, ex.markets)
            if not sym:
                continue
            fr = ex.fetch_funding_rate(sym)
            mark = fr.get("markPrice") or ex.fetch_ticker(sym).get("last")
            try:
                oi = ex.fetch_open_interest(sym).get("openInterestAmount")
            except Exception:
                oi = None
            out[venue] = {"funding": fr.get("fundingRate"), "open_interest": oi, "mark": mark,
                          "basis_bps_vs_binance": basis_bps(mark, binance_mark)}
        except Exception as e:
            log.warning("perp %s %s failed: %s", venue, symbol, type(e).__name__)
    return out


def context(symbol: str, binance_mark: float | None = None) -> dict:
    """Everything the committee may see, plus `sources`: ids/names of what is actually in it."""
    pm, perps, vol = polymarket(), perp_context(symbol, binance_mark), dvol()
    sources = [m["id"] for m in pm] + [f"perp:{v}" for v in perps] + (["deribit:dvol"] if vol is not None else [])
    return {"polymarket": pm, "perps": perps, "dvol": vol, "sources": sources}


def paper_exchange(venue: str):
    """Public ccxt instance as the Paper broker's price/candle source. None for an unknown venue."""
    if venue == "hyperliquid":
        return ccxt.hyperliquid({"enableRateLimit": True})
    return None


def paper_symbol(symbol: str, venue: str, markets=None) -> str | None:
    return map_symbol(symbol, venue, markets)


class VenueData:
    """Price source for a paper arm on another venue: fills, tickers, candles and market limits come from the
    venue under Binance symbol names; the universe and Binance-only derivatives data still come from Binance."""

    def __init__(self, binance, venue: str, ex=None):
        self.binance, self.venue, self.ex = binance, venue, ex or paper_exchange(venue)
        if self.ex is None:
            raise ValueError(f"unknown paper venue {venue!r}")

    def load_markets(self):
        self.ex.load_markets()
        return self.binance.load_markets()   # the universe is picked from Binance markets

    def to_venue(self, symbol: str) -> str:
        s = map_symbol(symbol, self.venue, self.ex.markets)
        if s is None:
            raise ccxt.BadSymbol(f"{symbol} is not listed on {self.venue}")
        return s

    def lists(self, symbol: str) -> bool:
        return map_symbol(symbol, self.venue, self.ex.markets) is not None

    def market(self, symbol):
        return self.ex.market(self.to_venue(symbol))

    def fetch_ticker(self, symbol):
        return self.ex.fetch_ticker(self.to_venue(symbol))

    def fetch_ohlcv(self, symbol, *a, **k):
        return self.ex.fetch_ohlcv(self.to_venue(symbol), *a, **k)

    def fetch_funding_rate(self, symbol):
        return self.ex.fetch_funding_rate(self.to_venue(symbol))

    def __getattr__(self, name):     # everything else (universe tickers, fapi* derivatives endpoints) is Binance
        return getattr(self.binance, name)
