import sqlite3

from trader import notify, sync, watchdog
from trader.store import Store

H = 3600
T = 1_800_000_000


def mk(tmp_path):
    Store(str(tmp_path / "t.db")).db.close()
    db = sqlite3.connect(tmp_path / "t.db")
    sync.init(db)
    return db


def put(db, key, val):
    sync.set_state(db, key, val)


def test_stale_once_then_recovery_once(tmp_path):
    db = mk(tmp_path)
    put(db, "heartbeat", {"ts": T})
    assert watchdog.check(db, T + 3 * H)[0].startswith("🔴 Bot không chạy")
    assert watchdog.check(db, T + 4 * H) == []
    put(db, "heartbeat", {"ts": T + 5 * H})
    assert watchdog.check(db, T + 5 * H + 60) == ["🟢 Bot chạy lại"]
    assert watchdog.check(db, T + 5 * H + 120) == []


def test_no_heartbeat_is_quiet(tmp_path):
    assert watchdog.check(mk(tmp_path), T) == []


def test_wallet_cross_repeat_reset(tmp_path):
    db = mk(tmp_path)
    put(db, "live", {"wallet": 10.0, "equity": 99})
    m = watchdog.check(db, T)
    assert len(m) == 1 and "nạp" in m[0] and "10,00 USDT" in m[0]
    assert watchdog.check(db, T + 23 * H) == []
    assert len(watchdog.check(db, T + 25 * H)) == 1
    put(db, "live", {"wallet": 20.0})
    assert watchdog.check(db, T + 26 * H) == []
    put(db, "live", {"equity": 14.0})   # falls back to equity, fresh crossing alerts again
    assert len(watchdog.check(db, T + 27 * H)) == 1


def test_credit(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_CREDIT", raising=False)
    monkeypatch.delenv("LLM_USAGE_BASELINE", raising=False)
    db = mk(tmp_path)
    put(db, "llm", {"usage": 1.0})
    assert watchdog.check(db, T) == []
    put(db, "llm", {"usage": 1.6})   # 2.0 - (1.6 - 0.00267) = 0.40
    m = watchdog.check(db, T)
    assert len(m) == 1 and "OpenRouter" in m[0]
    assert watchdog.check(db, T + H) == []
    assert len(watchdog.check(db, T + 25 * H)) == 1


def test_halt_reminder_6h(tmp_path):
    db = mk(tmp_path)
    db.execute("INSERT INTO events VALUES (?, 'halt', '{}')", (T,))
    m = watchdog.check(db, T + 60)
    assert len(m) == 1 and "--clear-halt" in m[0]
    assert watchdog.check(db, T + 5 * H) == []
    assert len(watchdog.check(db, T + 7 * H)) == 1
    db.execute("INSERT INTO events VALUES (?, 'halt_clear', '{}')", (T + 8 * H,))
    assert watchdog.check(db, T + 9 * H) == []


def test_dry_run_saves_nothing(tmp_path):
    db = mk(tmp_path)
    put(db, "live", {"wallet": 1.0})
    assert len(watchdog.check(db, T, dry=True)) == 1
    assert len(watchdog.check(db, T)) == 1


def test_test_alert_sends_one(monkeypatch):
    got = []
    monkeypatch.setattr(notify, "send", got.append)
    assert watchdog.main(["--test-alert"]) == 0
    assert len(got) == 1 and got[0].startswith("[THỬ]")


def test_failed_discord_post_is_retried_next_pass(tmp_path, monkeypatch):
    from trader import sync, watchdog
    from trader.store import Store
    db = Store(str(tmp_path / "w.db")).db
    sync.init(db)
    sync.set_state(db, "heartbeat", {"ts": 0})
    db.commit()
    calls = []
    monkeypatch.setattr(watchdog.notify, "send", lambda m: calls.append(m) or len(calls) > 1)   # first post fails
    monkeypatch.setattr(watchdog.time, "sleep", lambda s: (_ for _ in ()).throw(KeyboardInterrupt))
    for _ in range(2):
        try:
            watchdog.run_forever(str(tmp_path / "w.db"))
        except KeyboardInterrupt:
            pass
    assert len(calls) == 2 and all("không chạy" in c for c in calls)
