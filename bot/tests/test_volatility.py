import httpx

from trader import signals as sg


def mk(n, rng=1.0, price=100.0):
    return {"t": [i * 14_400_000 for i in range(n)], "o": [price] * n, "h": [price + rng] * n,
            "l": [price - rng] * n, "c": [price] * n, "v": [1.0] * n}


def test_calm_false():
    c = mk(700)
    assert sg.volatility_mode(c, mk(700), 650) is False


def test_atr_spike_true():
    c = mk(700)
    for j in range(640, 651):
        c["h"][j], c["l"][j] = 110.0, 90.0
    assert sg.volatility_mode(c, mk(700), 650) is True


def test_btc_range_true():
    btc = mk(700, price=1000.0)
    btc["h"][648] = 1070.0
    assert sg.volatility_mode(mk(700), btc, 650) is True
    assert sg.volatility_mode(mk(700), btc, 660) is False   # spike left the 24h window


def test_dvol_true():
    assert sg.volatility_mode(mk(700), mk(700), 650, dvol=75) is True
    assert sg.volatility_mode(mk(700), mk(700), 650, dvol=60) is False


def test_short_history_false():
    c = mk(60)
    c["h"][-1], c["l"][-1] = 150.0, 50.0
    assert sg.volatility_mode(c, mk(60), 50) is False


def test_dvol_network_error(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(httpx, "get", boom)
    assert sg.dvol() is None


def test_dvol_parses(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self): return {"result": {"data": [[1, 1, 1, 1, 55.0], [2, 1, 1, 1, 61.5]]}}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    assert sg.dvol() == 61.5


def test_equity_vol_risk():
    from trader.backtest import equity
    ts = [{"t_out": 1, "r": -1.0, "vol": True}, {"t_out": 2, "r": 2.0, "vol": False}]
    off, on = equity(ts, False), equity(ts, True)
    assert round(off["pnl_pct"], 3) == round((0.99 * 1.02 - 1) * 100, 3)
    assert round(on["pnl_pct"], 3) == round((0.98 * 1.02 - 1) * 100, 3)
    assert round(on["max_dd_pct"], 6) == 2.0 and on["vol_trades"] == 1
