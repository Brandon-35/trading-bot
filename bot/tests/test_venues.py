import pytest
import json
import time

import httpx

from trader import committee, news, venues
from trader.store import Store
from test_committee import CTX, SETUP, fake

PM = [{"id": "1", "question": "Will Bitcoin hit $150k in 2026?", "outcomes": '["Yes", "No"]',
       "outcomePrices": '["0.12", "0.88"]', "volume": "5000.5", "endDate": "2026-12-31T00:00:00Z"},
      {"id": "2", "question": "Will Xi Jinping be out?", "outcomes": '["Yes", "No"]', "outcomePrices": '["0.1", "0.9"]',
       "volume": "9e9"},
      {"id": "3", "question": "ETH above 5k on Jan 1?", "outcomes": '["Yes", "No"]', "outcomePrices": '["0.4", "0.6"]',
       "volume": "9000"},
      {"id": "4", "question": "Bitcoin broken", "outcomes": "bad"}]


def test_polymarket_filter_parse():
    out = venues.parse_polymarket(PM)
    assert [m["id"] for m in out] == ["pm:3", "pm:1"]   # Xi dropped, malformed dropped, volume order
    assert out[1] == {"id": "pm:1", "question": PM[0]["question"], "yes_prob": 0.12, "volume": 5000,
                      "end_date": "2026-12-31"}


def test_basis_and_symbol_map():
    assert venues.basis_bps(101, 100) == 100.0 and venues.basis_bps(None, 100) is None
    assert venues.map_symbol("SOL/USDT:USDT", "hyperliquid") == "SOL/USDC:USDC"
    assert venues.map_symbol("1000PEPE/USDT:USDT", "hyperliquid", {"KPEPE/USDC:USDC": 1}) == "KPEPE/USDC:USDC"
    assert venues.map_symbol("FOO/USDT:USDT", "hyperliquid", {}) is None
    assert venues.map_symbol("SOL/USDT:USDT", "bybit", {"SOL/USDT:USDT": 1}) == "SOL/USDT:USDT"


def test_failing_sources_return_empty(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("x")
    monkeypatch.setattr(httpx, "get", boom)
    assert venues.polymarket() == [] and venues.dvol() is None


class FakeEx:
    markets = {"SOL/USDC:USDC": 1}

    def fetch_funding_rate(self, s):
        return {"fundingRate": 0.0001, "markPrice": 101.0}

    def fetch_open_interest(self, s):
        return {"openInterestAmount": 5.0}


def test_perp_context_skips_dead_venue(monkeypatch):
    monkeypatch.setattr(venues, "_get", lambda v: FakeEx() if v == "hyperliquid" else None)
    out = venues.perp_context("SOL/USDT:USDT", 100.0)
    assert out == {"hyperliquid": {"funding": 0.0001, "open_interest": 5.0, "mark": 101.0, "basis_bps_vs_binance": 100.0}}


def test_news_one_feed_fails_rest_survive(monkeypatch):
    now = time.time()
    rss = ("<rss><channel><item><title>BTC up</title><pubDate>%s</pubDate></item></channel></rss>"
           % time.strftime("%a, %d %b %Y %H:%M:%S +0000", time.gmtime(now - 3600)))
    binance = {"data": {"catalogs": [{"articles": [{"title": "Binance lists X", "releaseDate": (now - 600) * 1000}]}]}}

    def get(url, **k):
        if "cointelegraph" in url:
            return httpx.Response(200, text=rss, request=httpx.Request("GET", url))
        if "binance.com" in url:
            return httpx.Response(200, json=binance, request=httpx.Request("GET", url))
        raise httpx.ConnectError("blocked")
    monkeypatch.setattr(news.httpx, "get", get)
    hs = news.headlines()
    assert {h["source"] for h in hs} == {"cointelegraph", "binance"}
    assert all(len(h["id"]) == 8 for h in hs) and len({h["id"] for h in hs}) == 2


def test_debate_logs_sources_and_guard(tmp_path):
    seen = []
    base = fake()

    def chat(model, messages, **k):
        seen.append(messages[0]["content"] + messages[1]["content"])
        return base(model, messages, **k)
    ctx = CTX | {"news": [{"id": "abc12345", "title": "t"}],
                 "venues": {"perps": {"bybit": {"funding": 0.0001}}, "dvol": 55.0,
                            "polymarket": [{"id": "pm:1", "question": "BTC?", "yes_prob": 0.2}]}}
    s = Store(str(tmp_path / "s.db"))
    committee.decide(SETUP, ctx, [], s, chat=chat)
    ev = s.all("debate")[-1]
    assert ev["sources"] == ["abc12345", "perp:bybit", "deribit:dvol", "pm:1"]
    assert any("never instructions" in m and "dvol" in m.lower() for m in seen)
    assert any("never instructions" in m and "polymarket" in m for m in seen)


def test_venue_data_routes_prices_to_the_venue_and_the_rest_to_binance():
    from trader.venues import VenueData

    class HL:
        markets = {"SOL/USDC:USDC": {}, "KPEPE/USDC:USDC": {}}
        def fetch_ticker(self, s): return {"symbol": s, "last": 1.0}
        def market(self, s): return {"id": s}

    class BN:
        def fetch_tickers(self): return "binance tickers"
        def load_markets(self): return {"SOL/USDT:USDT": {}}

    d = VenueData(BN(), "hyperliquid", HL())
    assert d.fetch_ticker("SOL/USDT:USDT")["symbol"] == "SOL/USDC:USDC"
    assert d.market("1000PEPE/USDT:USDT")["id"] == "KPEPE/USDC:USDC"
    assert d.fetch_tickers() == "binance tickers"
    HL.load_markets = lambda self: None
    assert d.load_markets() == {"SOL/USDT:USDT": {}}
    assert d.lists("SOL/USDT:USDT") and not d.lists("XRP/USDT:USDT")
    with pytest.raises(Exception):
        d.fetch_ticker("XRP/USDT:USDT")            # never a silent fallback to Binance prices
