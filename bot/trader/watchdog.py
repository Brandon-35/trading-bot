"""Alerts for a dead, recovered, underfunded or halted bot: python -m trader.watchdog [--once | --test-alert].
The live loop calls beat(db) every pass; run_forever (a daemon thread in the dashboard) calls check() every 5 min."""
import logging
import os
import sqlite3
import sys
import time

from . import notify, sync
from .store import halted_since

log = logging.getLogger("watchdog")
STALE_S, MIN_WALLET, MIN_CREDIT, REPEAT_S, HALT_REPEAT_S = 2 * 3600, 15.0, 0.50, 24 * 3600, 6 * 3600


def beat(db):
    sync.set_state(db, "heartbeat", {"ts": int(time.time())})
    db.commit()


def _ict(ts: float) -> str:
    return time.strftime("%H:%M %d/%m", time.gmtime(ts + 7 * 3600)) + " (ICT)"


def check(db, now: float | None = None, dry: bool = False) -> list[str]:
    """Messages to send now; the de-dup flags live in state key `alerts` ({name: last sent ts}). dry = do not save them."""
    now = int(now if now is not None else time.time())
    sent = (sync.get_state(db, "alerts") or ({}, 0))[0]
    out: list[str] = []

    def due(name: str, bad: bool, text: str, every: int):
        if not bad:
            sent.pop(name, None)
        elif now - sent.get(name, 0) >= every:
            sent[name] = now
            out.append(text)

    hb = sync.get_state(db, "heartbeat")
    if hb:   # no heartbeat yet = bot not upgraded, stay quiet
        stale = now - hb[0]["ts"] > STALE_S
        if stale and "stale" not in sent:
            out.append(f"🔴 Bot không chạy: không có nhịp tim từ {_ict(hb[0]['ts'])}")
            sent["stale"] = now
        elif not stale and "stale" in sent:
            out.append("🟢 Bot chạy lại")
            sent.pop("stale")

    live = sync.get_state(db, "live")
    w = live and (live[0].get("wallet") if live[0].get("wallet") is not None else live[0].get("equity"))
    if w is not None:
        due("wallet", w < MIN_WALLET, f"⚠️ Ví Futures USD-M còn {notify.money(w, False)}, dưới {MIN_WALLET:.0f} USDT. "
            "Hãy nạp thêm USDT vào ví USD-M Futures.", REPEAT_S)

    llm = sync.get_state(db, "llm")
    if llm:
        left = float(os.getenv("LLM_CREDIT", "2.0")) - max(0.0, llm[0]["usage"] - float(os.getenv("LLM_USAGE_BASELINE", "0.00267")))
        due("credit", left < MIN_CREDIT, f"⚠️ Credit OpenRouter còn ${left:.2f}, dưới ${MIN_CREDIT:.2f}. Hãy nạp thêm OpenRouter.",
            REPEAT_S)

    h = halted_since(db)
    due("halt", h is not None, f"🛑 Bot vẫn DỪNG HẲN từ {_ict(h or 0)}. Chủ bot chạy `python -m trader.main --clear-halt` "
        "để mở lại.", HALT_REPEAT_S)

    if not dry:
        sync.set_state(db, "alerts", sent)
        db.commit()
    return out


def _open(path: str):
    db = sqlite3.connect(path, timeout=5)
    db.execute("PRAGMA busy_timeout = 5000")
    return db


def run_forever(db_path: str, every: int = 300):
    while True:
        try:
            db = _open(db_path)
            try:
                now = time.time()
                msgs = check(db, now, dry=True)
                if all([notify.send(m) for m in msgs]):   # flags are saved only once every alert went out
                    check(db, now)
            finally:
                db.close()
        except Exception as e:   # never stop watching
            log.warning("watchdog pass failed: %s", type(e).__name__)
        time.sleep(every)


def main(argv: list[str]) -> int:
    if "--test-alert" in argv:
        notify.send("[THỬ] Kiểm tra cảnh báo của bot giao dịch: kênh hoạt động")
        return 0
    if "--once" in argv:
        for m in check(_open(os.getenv("DB_PATH", "/data/live.db")), dry=True):
            print(m)
        return 0
    print("usage: python -m trader.watchdog --once | --test-alert")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
