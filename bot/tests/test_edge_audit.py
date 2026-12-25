"""The audit's own rules: yesterday's volume picks today's coins, funding signs, live caps, honest error bars. No network."""
import pytest

from trader import edge_audit as ea

D, H4 = ea.DAY, ea.H4


def test_universe_uses_only_the_day_before():
    kl = {"A": [[0, 1, 1, 1, 1, 1, 100.0], [D, 1, 1, 1, 1, 1, 1.0]], "B": [[0, 1, 1, 1, 1, 1, 50.0], [D, 1, 1, 1, 1, 1, 900.0]]}
    uni = ea.daily_universe(kl, 1)
    assert uni[D] == ["A"] and uni[2 * D] == ["B"] and 0 not in uni


def test_stock_tokens_are_spotted_by_their_dead_weekends():
    rows = lambda weekend: [[d * D + k * H4, 1, 1, 1, 1, 1, weekend if d % 7 in (2, 3) else 100.0]   # noqa: E731
                            for d in range(28) for k in range(6)]        # day 2 and 3 after the epoch = Sat, Sun
    assert ea.tradfi(rows(10.0)) and not ea.tradfi(rows(80.0)) and not ea.tradfi(rows(10.0)[:6])


def test_a_delisted_coin_ends_at_its_last_traded_bar():
    rows = [[k * H4, 1, 1, 1, 1, 1, v] for k, v in enumerate((5.0, 0.0, 7.0, 0.0, 0.0))]
    assert len(ea.alive(rows)) == 3 and ea.alive(rows[3:]) == []


def test_funding_longs_pay_shorts_receive_and_half_after_tp1():
    t = {"t_in": 0, "t_out": 5 * H4, "t_half": None, "side": "long", "entry": 100.0, "dist": 5.0}
    fr = [[H4, 0.01], [3 * H4, 0.001], [5 * H4, 0.001], [6 * H4, 0.01]]   # first is at the entry itself, last after the exit
    assert ea.funding_r(t, fr) == pytest.approx(-0.002 * 20)
    assert ea.funding_r(t | {"side": "short"}, fr) == pytest.approx(0.002 * 20)
    assert ea.funding_r(t | {"t_half": 3 * H4}, fr) == pytest.approx(-0.0015 * 20)


def test_portfolio_keeps_the_live_caps(monkeypatch):
    monkeypatch.setattr(ea.bt, "walk", lambda c, a, i, side, m: ({"side": side, "t_in": i * H4, "t_out": (i + 3) * H4, "r": 0.0}, 0))
    sig = lambda i, *rows: {i * H4: [(k, s, side, None, None, i, vol) for k, s, side, vol in rows]}   # noqa: E731
    cand = sig(0, (2, "C", "long", False), (0, "A", "long", False), (1, "B", "long", False), (3, "D", "short", False),
               (4, "E", "short", False)) | sig(1, (0, "F", "short", True)) | sig(3, (0, "A", "long", False))
    assert [t["symbol"] for t in ea.portfolio(cand, 2.0)] == ["A", "B", "D", "A"]   # 2 per side, 3 open, volume order


def test_small_account_skips_what_it_cannot_size():
    c = {"t": [0, H4], "o": [100.0] * 2, "h": [100.0] * 2, "l": [100.0] * 2, "c": [100.0] * 2}
    cand = {0: [(0, "WIDE", "long", c, [2.0, 2.0], 0, False), (1, "TIGHT", "long", c, [1.0, 1.0], 0, False)]}
    assert [t["symbol"] for t in ea.portfolio(cand, 2.0)] == ["WIDE", "TIGHT"]
    assert [t["symbol"] for t in ea.portfolio(cand, 2.0, base=18.74)] == ["TIGHT"]   # 1 % / 4 % stop = 4.7 USDT < 5


def test_gate_pass_rate_and_weekly_interval():
    rs = [2.0, -1.0, -1.0] * 50
    assert 0.25 < ea.gate_pass(rs, 0.0, 30, draws=4000) < 0.50        # a coin flip strategy passes the 30-trade gate often
    assert ea.gate_pass(rs, 0.0, 600, draws=1000) < 0.08
    lo, hi = ea.week_ci([{"t_in": k * ea.WEEK, "r": r} for k, r in enumerate(rs)])
    assert lo < 0 < hi
