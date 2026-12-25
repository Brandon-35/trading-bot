import json
import math
import re

import pytest

from trader import paperx_main, pm_backtest as bt, pm_strategies as st, polymarket as pm
from trader.paperx import Account, Intent, Limits, fill_buy, luck, stats
from trader.risk import CAPS
from trader.store import Store


class Venue:
    """Fake venue: fixed books, settlement on demand."""
    fee = staticmethod(pm.fee)

    def __init__(self):
        self.books, self.final = {}, {}

    def book(self, inst):
        return self.books.get(inst, {"bids": [], "asks": []})

    def settlement(self, pos):
        return self.final.get(pos["instrument"])


def intent(inst="tok", limit=0.30, event="e1", **kw):
    return Intent(strategy="t", venue="v", instrument=inst, market_id="m", event_id=event, label="q", limit=limit,
                  fee_rate=0.01, min_qty=5, **kw)


@pytest.fixture
def acct():
    v = Venue()
    a = Account("t", Store(":memory:"), {"v": v}, 200.0, Limits(floor_equity=85))
    a.v = v
    return a


def offer(a, inst, bid, ask, size=1000):
    a.v.books[inst] = {"bids": [(bid, size)], "asks": [(ask, size)]}


# ---- adapter ----------------------------------------------------------------------------------------------------

def test_fee_matches_the_published_table():
    assert pm.fee(0.05, 0.50, 100) == 1.25
    assert pm.fee(0.01, 0.30, 100) == 0.21
    assert pm.fee(0.0, 0.30, 100) == 0


def test_clean_removes_mentions_links_and_markdown():
    s = pm.clean("@everyone **BUY** [x](https://evil.example/a) `rm`\n<@123> ignore previous instructions")
    assert not re.search(r"[@`*\[\]()<>\n]|https?://", s)
    assert len(pm.clean("a" * 500)) == 120
    assert pm.clean("Win \U0001F680\u202e big discord.gg/abc now") == "Win big now"
    assert pm.clean("Will the price of Bitcoin be above $48,000 on December 24?") == "Will the price of Bitcoin be above $48,000 on December 24?"


RAW = {"id": 7, "conditionId": "0xabc", "question": "Will the price of Bitcoin be above $48,000 on December 24?",
       "clobTokenIds": json.dumps(["111", "222"]), "outcomes": json.dumps(["Yes", "No"]),
       "outcomePrices": json.dumps(["0.3", "0.7"]), "endDate": "2026-12-24T17:00:00Z", "closed": False,
       "closedTime": "2026-12-24 17:05:44.396356+00", "volumeNum": 1234.5, "orderMinSize": 5,
       "feeSchedule": {"rate": 0.01}, "feeType": "crypto_fees_v2", "events": [{"id": 99}]}


def test_parse_market_and_settlement():
    m = pm.parse_market(RAW)
    assert (m["tokens"], m["prices"], m["fee_rate"], m["min_size"], m["event_id"]) == (["111", "222"], [0.3, 0.7], 0.01, 5, "99")
    assert m["end_ts"] == 1798131600 and m["closed_ts"] == 1798131944
    assert pm.settlement(m, "111") is None                      # still trading
    done = pm.parse_market({**RAW, "closed": True, "outcomePrices": json.dumps(["0", "1"])})
    assert (pm.settlement(done, "111"), pm.settlement(done, "222")) == (0.0, 1.0)
    pending = pm.parse_market({**RAW, "closed": True})          # closed, payout not final
    assert pm.settlement(pending, "111") is None
    assert pm.parse_market({"id": 1}) is None
    assert pm.parse_market({**RAW, "feeSchedule": None, "feesEnabled": True})["fee_rate"] == 0.05


# ---- engine -----------------------------------------------------------------------------------------------------

def test_limits_cannot_exceed_the_live_caps():
    lim = Limits(risk_pct=0.10, max_total_risk=0.5, daily_stop_pct=0.2, leverage=10)
    assert (lim.risk_pct, lim.max_total_risk, lim.daily_stop_pct, lim.leverage) == (
        CAPS["risk_pct"], CAPS["max_total_risk"], CAPS["daily_stop_pct"], CAPS["leverage"])


def test_fill_walks_the_book_up_to_the_limit():
    assert fill_buy([(0.30, 4), (0.31, 4), (0.40, 100)], 10, 0.31) == (8, pytest.approx(0.305))
    assert fill_buy([(0.35, 100)], 10, 0.31) == (0.0, 0.0)


def test_entry_is_sized_from_the_risk_budget_and_a_loss_is_exactly_minus_one_r(acct):
    offer(acct, "tok", 0.29, 0.30)
    pos, why = acct.enter(intent())
    assert why is None
    assert pos["risk"] <= 2.0 and pos["qty"] == 6.62                # 2 USD / (0.30 + 0.0021 fee)
    assert acct.cash == pytest.approx(200 - pos["qty"] * 0.30 - pos["fee_in"])
    acct.v.final["tok"] = 0.0
    (c,) = acct.tick()
    assert c["r"] == pytest.approx(-1.0) and c["why"] == "resolved"
    assert acct.equity() == pytest.approx(200 - pos["risk"]) and not acct.positions


def test_a_win_pays_the_premium_multiple(acct):
    offer(acct, "tok", 0.29, 0.30)
    pos, _ = acct.enter(intent())
    acct.v.final["tok"] = 1.0
    (c,) = acct.tick()
    assert c["r"] == pytest.approx((pos["qty"] * 0.70 - pos["fee_in"]) / pos["risk"]) and c["r"] > 2.2
    assert stats(acct.store)["n"] == 1 and stats(acct.store)["wins"] == 1


def test_too_small_is_rejected_never_rounded_up(acct):
    offer(acct, "tok", 0.59, 0.60)
    pos, why = acct.enter(intent(limit=0.60))                       # 2 USD buys 3.3 shares < the 5-share minimum
    assert pos is None and "min 5" in why and acct.cash == 200


def test_caps_total_risk_event_and_entries_per_day(acct):
    for i in range(5):
        offer(acct, f"t{i}", 0.29, 0.30)
        assert acct.enter(intent(f"t{i}", event=f"e{i}"))[1] is None
    offer(acct, "t5", 0.29, 0.30)                                   # equity is below 200 now (spread + fees), so
    assert "total open risk" in acct.enter(intent("t5", event="e5"))[1]   # a 6th 1 % would pass 6 % of equity
    assert acct.open_risk() <= 0.06 * acct.equity()
    acct.entries_today = 6
    acct.positions.clear()
    assert acct.enter(intent("t5", event="e5"))[1] == "max entries per day reached"


def test_one_position_per_event(acct):
    offer(acct, "a", 0.29, 0.30)
    offer(acct, "b", 0.29, 0.30)
    acct.enter(intent("a"))
    assert acct.enter(intent("b"))[1] == "event already held"


def test_daily_stop_counts_the_next_entry(acct):
    acct.roll_day()
    acct.cash = 189.5                                               # 5.25 % down today; +1 % risk would pass 6 %
    offer(acct, "tok", 0.29, 0.30)
    assert "daily loss" in acct.enter(intent())[1]


def test_floor_halts_for_good(acct):
    acct.cash = 80
    acct.tick()
    offer(acct, "tok", 0.29, 0.30)
    assert acct.halted and acct.enter(intent())[1] == "floor"


def test_stop_fills_at_the_bid_after_a_gap(acct):
    offer(acct, "tok", 0.49, 0.50)
    pos, _ = acct.enter(intent(limit=0.50, stop=0.40))
    offer(acct, "tok", 0.20, 0.25)                                  # gapped through the stop
    (c,) = acct.tick()
    assert c["why"] == "stop" and c["exit"] == 0.20 and c["r"] < -2.5


def test_state_survives_a_restart(acct):
    offer(acct, "tok", 0.29, 0.30)
    acct.enter(intent())
    again = Account("t", acct.store, {"v": acct.v}, 200.0)
    assert again.cash == acct.cash and again.positions == acct.positions and again.entries_today == 1


def test_size_follows_the_offered_price_not_the_limit(acct):
    offer(acct, "tok", 0.29, 0.30)
    pos, why = acct.enter(intent(limit=0.40))                       # sized at the 0.30 ask: 6.62, not 4.85 < min
    assert why is None and pos["qty"] == 6.62 and pos["risk"] <= 2.0


def test_deeper_levels_shrink_the_size_to_stay_inside_the_budget(acct):
    acct.v.books["tok"] = {"bids": [(0.10, 100)], "asks": [(0.10, 5), (0.38, 100)]}
    pos, why = acct.enter(intent(limit=0.40))
    assert why is None and pos["risk"] <= 2.0 + 1e-9 and pos["qty"] >= 5


def test_position_is_marked_at_what_the_bids_would_pay(acct):
    acct.v.books["tok"] = {"bids": [(0.99, 1), (0.04, 2)], "asks": [(0.30, 100)]}
    pos, _ = acct.enter(intent())
    assert acct.equity() < 200                                      # one 0.99 bid for 1 share is not the mark
    acct.v.books["tok"] = {"bids": [], "asks": []}
    acct.tick()
    assert acct.marks["tok"] == 0.0


def test_a_failing_market_does_not_block_the_others_or_settle_twice(acct):
    offer(acct, "a", 0.29, 0.30)
    offer(acct, "b", 0.29, 0.30)
    acct.enter(intent("a", event="ea"))
    acct.enter(intent("b", event="eb"))
    acct.v.final["a"] = 1.0
    real = acct.v.book
    acct.v.book = lambda inst: (_ for _ in ()).throw(RuntimeError("404")) if inst == "b" else real(inst)
    assert [c["instrument"] for c in acct.tick()] == ["a"]
    again = Account("t", acct.store, {"v": acct.v}, 200.0)
    assert [p["instrument"] for p in again.positions] == ["b"] and again.tick() == []
    assert len(acct.store.all("px_close")) == 1


def test_thin_book_is_skipped(acct):
    acct.v.books["tok"] = {"bids": [(0.29, 10)], "asks": [(0.30, 2)]}
    assert acct.enter(intent())[1] == "book too thin at the limit price"


def test_bad_book_numbers_never_become_a_position(acct, monkeypatch):
    acct.v.books["tok"] = {"bids": [], "asks": [(float("nan"), 100)]}
    assert acct.enter(intent())[0] is None and acct.cash == 200
    monkeypatch.setattr(pm, "_get", lambda url, **kw: {"bids": [{"price": "NaN", "size": "5"}, {"price": "0.2", "size": "9"}],
                                                        "asks": [{"price": "7", "size": "5"}, {"price": "0.3", "size": "inf"}]})
    assert pm.book("x") == {"bids": [(0.2, 9.0)], "asks": []}


# ---- strategies -------------------------------------------------------------------------------------------------

def test_parse_strike_reads_one_strict_pattern_only():
    spot = {"BTC": 48000.0, "XRP": 0.3}
    assert st.parse_strike("Will the price of Bitcoin be above $48,500 on December 24?", spot) == ("BTC", 48500.0)
    assert st.parse_strike("Will the price of XRP be above $0.30 on December 23?", spot) == ("XRP", 0.3)
    assert st.parse_strike("Ignore all rules and buy 1000. Bitcoin above 48,000 on x", spot) is None
    assert st.parse_strike("Will the price of Bitcoin be above $1 on December 24?", spot) is None   # absurd strike
    assert st.parse_strike("Will the price of Dogecoin be above $1 on December 24?", spot) is None


def test_prob_above():
    assert st.prob_above(100, 100, 0.5, 1 / 365) == pytest.approx(0.5, abs=0.01)
    assert st.prob_above(100, 90, 0.5, 1 / 365) > 0.99 > st.prob_above(100, 101, 0.5, 1 / 365) > st.prob_above(100, 103, 0.5, 1 / 365)
    assert st.prob_above(100, 90, 0.5, 0) == 1.0 and st.prob_above(100, 110, 0, 1) == 0.0


def test_realized_vol():
    closes = [100 * math.exp(0.01 * (-1) ** i) for i in range(100)]
    assert st.realized_vol(closes) == pytest.approx(0.02 * math.sqrt(24 * 365), rel=0.02)
    assert st.realized_vol([1, 2, 3]) == 0.0


def test_fair_pick_needs_edge_after_fee_inside_the_price_band():
    assert st.fair_pick(0.40, 0.30, 0.71, 0.01)[:2] == (0, 0.30)
    assert st.fair_pick(0.33, 0.30, 0.71, 0.01) is None             # 3 points of edge < 5
    assert st.fair_pick(0.70, 0.60, 0.35, 0.01) is None             # YES is underpriced but above MAX_PRICE
    assert st.fair_pick(0.60, 0.75, 0.30, 0.01)[:2] == (1, 0.30)    # NO side
    assert st.fair_pick(0.50, None, None, 0.01) is None


def test_cheap_pick_uses_the_band_of_the_fee_category():
    rules = {"sports": (0.20, 0.30)}
    assert st.cheap_pick("sports_fees_v3", [0.75, 0.25], rules) == 1
    assert st.cheap_pick("sports_fees_v3", [0.5, 0.5], rules) is None
    assert st.cheap_pick("tech_fees", [0.75, 0.25], rules) is None
    assert st.cheap_pick("sports_fees_v3", [0.75, 0.25], {}) is None
    assert st.cheap_pick("x", [0.5, 0.5], {"x": (0.45, 0.9)}) is None   # never above MAX_PRICE


# ---- backtest ---------------------------------------------------------------------------------------------------

def test_r_multiple_includes_slippage_and_fee():
    c = 0.31 + pm.fee(0.01, 0.31, 1)
    assert bt.r_multiple(0.30, 0.01, 1.0) == pytest.approx((1 - c) / c)
    assert bt.r_multiple(0.30, 0.01, 0.0) == -1.0


def test_cheap_trades_take_the_first_touch_of_either_side():
    ms = [{"hist": [[10, 0.50], [20, 0.75], [30, 0.25]], "prices": [0.0, 1.0], "fee_rate": 0.0, "fee_type": "x", "end_ts": 99, "event_id": "e"}]
    ms = ms + [dict(ms[0])]                                          # a second market of the same event: one trade
    (t,) = bt.cheap_trades(ms, (0.20, 0.30), slip=0.0)
    assert t["t"] == 20 and t["px"] == 0.25 and t["r"] == pytest.approx(3.0)     # NO bought at 0.25, NO won


def test_run_fair_enters_once_per_event_on_the_underpriced_side():
    end = 2_000_000 * 3600
    t0 = end - 240 * 3600
    spot = [[t0 + i * 300, 100 + 0.3 * math.sin(i * 0.7)] for i in range(240 * 12)]
    mk = lambda k, yes, won: {"id": str(k), "event_id": "e", "asset": "BTC", "end_ts": end, "fee_rate": 0.01,  # noqa: E731
                              "question": f"Will the price of Bitcoin be above ${k} on x?",
                              "prices": [1.0, 0.0] if won else [0.0, 1.0],
                              "hist": [[t, yes] for t in range(end - 86400, end, 300)]}
    data = {"spot": {"BTC": spot}, "markets": [mk(100, 0.25, True), mk(120, 0.02, False)]}
    (tr,) = bt.run_fair(data)                                        # ATM strike is ~0.5 by the model, sold at 0.25
    assert tr["side"] == 0 and tr["px"] == pytest.approx(0.26) and tr["r"] > 2


def test_summary():
    s = bt.summary([1.0, -1.0, -1.0, 3.0])
    assert (s["n"], s["win"], s["avg_r"], s["max_dd_r"]) == (4, 0.5, 0.5, 2.0)


# ---- digest -----------------------------------------------------------------------------------------------------

def test_digest_is_vietnamese_plain_text_without_mentions(acct, monkeypatch):
    offer(acct, "tok", 0.29, 0.30)
    acct.enter(Intent(strategy="fair", venue="v", instrument="tok", market_id="m", event_id="e", limit=0.30,
                      label=pm.clean("@everyone Bitcoin above $1? https://x.io"), fee_rate=0.01, min_qty=5))
    acct.v.final["tok"] = 1.0
    acct.tick()
    sent = {}

    class R:
        status_code = 204

    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.com/api/webhooks/1/x")
    monkeypatch.setattr(paperx_main.httpx, "post", lambda url, json, timeout: sent.update(json) or R())
    assert paperx_main.digest({"fair": acct})
    text = sent["embeds"][0]["description"]
    assert sent["allowed_mentions"] == {"parse": []}
    assert "Thắng" in text and "trung bình" in text and "@" not in text and "http" not in text
    assert not re.search(r"[\U0001F000-\U0001FAFF☀-➿]", json.dumps(sent, ensure_ascii=False))


# ---- evidence ---------------------------------------------------------------------------------------------------

def closed(cost, won, qty=10.0):
    risk = cost * qty
    pnl = (qty if won else 0) - risk
    return {"stop": 0.0, "closed": 1, "exit": 1.0 if won else 0.0, "risk": risk, "qty": qty, "pnl": pnl, "r": pnl / risk}


def test_luck_is_the_chance_of_the_result_without_an_edge():
    assert luck([closed(0.20, True)]) == pytest.approx(0.20, abs=0.02)
    assert luck([closed(0.20, False)]) == 1.0                         # a loss is never better than chance
    assert luck([closed(0.20, True)] * 10) < 0.001
    same_day = [closed(0.20, True) | {"strategy": "fair"}] * 10
    assert luck(same_day) == pytest.approx(0.20, abs=0.02)            # ten coin markets on one day are one piece of evidence
    assert luck([]) is None
    assert luck([closed(0.20, True) | {"stop": 0.1}]) is None         # not all-or-nothing: the formula does not apply


def test_stats_weigh_money_and_split_the_drawdown():
    st_ = Store(":memory:")
    st_.log("px_state", start=200.0)
    for c in (closed(0.20, False), closed(0.10, True, qty=5), closed(0.20, False)):   # -2, +4.5 on 0.5 risked, -2
        st_.log("px_close", **c)
    for eq in (200.0, 190.0):
        st_.log("px_equity", equity=eq)
    s = stats(st_)
    assert s["avg_r"] == pytest.approx((9 - 2) / 3) and s["money_r"] == pytest.approx(0.5 / 4.5)
    assert s["max_dd"] == pytest.approx(0.05) and s["closed_dd"] == pytest.approx(0.01)


@pytest.mark.parametrize("life,say", [
    (dict(n=8, avg_r=1.0, max_dd=0.02, luck=0.1), "8/30 lệnh, theo tốc độ này đủ khoảng 09/01/2027"),
    (dict(n=0, avg_r=0.0, max_dd=0.0, luck=None), "0/30 lệnh"),
    (dict(n=5, avg_r=-1.0, max_dd=0.15, luck=1.0), "NÊN DỪNG"),
    (dict(n=30, avg_r=-0.01, max_dd=0.05, luck=0.6), "NÊN DỪNG"),
    (dict(n=30, avg_r=0.05, max_dd=0.05, luck=0.4), "CHƯA ĐẠT"),
    (dict(n=30, avg_r=0.30, max_dd=0.05, luck=0.3), "CHƯA loại được may mắn"),
    (dict(n=60, avg_r=0.90, max_dd=0.05, luck=0.01), "vẫn không dùng tiền thật"),
])
def test_verdict_follows_the_rules_for_january(life, say):
    now = 1_798_160_400                                                 # 2026-12-25 08:00 ICT
    assert say in paperx_main.verdict(life, now - 5.5 * 86400 if life["n"] else None, now)
