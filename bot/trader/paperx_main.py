"""Forward paper run of the Polymarket strategies: one Account (own SQLite file, own 200 USD) per arm.

  python -m trader.paperx_main            loop: every PX_INTERVAL s settle, mark, scan, enter; one digest per day
  python -m trader.paperx_main --once     a single pass
  python -m trader.paperx_main --digest   post the digest now

Paper only: public market data in, SQLite rows and one Discord card out. There is no key, wallet or order call."""
import logging
import os
import sys
import time

import httpx

from . import pm_strategies as st
from . import polymarket as pm
from .notify import num
from .paperx import Account, Limits, stats
from .store import Store

log = logging.getLogger("paperx")
SCANS = {"fair": st.scan_fair, "cheap": st.scan_cheap}
NAMES = {"fair": "Định giá coin theo mô hình", "cheap": "Mua phía giá rẻ"}
DATA_DIR = os.getenv("DATA_DIR", "/data")


class PolymarketVenue:
    fee = staticmethod(pm.fee)
    book = staticmethod(pm.book)

    @staticmethod
    def settlement(pos: dict) -> float | None:
        return pm.settlement(pm.market(pos["market_id"]), pos["instrument"])


def accounts() -> dict[str, Account]:
    start = float(os.getenv("PX_START", "200"))
    lim = Limits(floor_equity=start * 8 / 18.7392)
    return {arm: Account(arm, Store(os.path.join(DATA_DIR, f"px_{arm}.db")), {"polymarket": PolymarketVenue()}, start, lim)
            for arm in os.getenv("PX_ARMS", "fair,cheap").split(",") if arm in SCANS}


def run_arm(arm: str, acct: Account):
    for c in acct.tick():
        log.info("%s closed %s %+.2fR (%s)", arm, c["label"], c["r"], c["why"])
    eq = acct.equity()
    if int(time.time()) // 3600 != (acct.store.last("px_equity") or {}).get("hour"):
        acct.store.log("px_equity", equity=eq, hour=int(time.time()) // 3600)
    room = acct.lim.max_total_risk * eq - acct.open_risk() >= acct.lim.risk_pct * eq - 1e-9
    if acct.halted or not room or acct.entries_today >= acct.lim.max_entries_day:
        return
    held = {p["event_id"] for p in acct.positions}
    for it in SCANS[arm]():
        if it.event_id in held:
            continue
        pos, why = acct.enter(it)
        if pos:
            held.add(it.event_id)
            log.info("%s opened %s qty %.2f at %.3f risk %.2f", arm, pos["label"], pos["qty"], pos["entry"], pos["risk"])
        else:
            log.info("%s skipped %s: %s", arm, it.label, why)


def digest_lines(arm: str, acct: Account, now: float) -> list[str]:
    day, life = stats(acct.store, int(now) - 86400), stats(acct.store)
    r = lambda v: num(v, 2, sign=True) + "R"   # noqa: E731
    out = [f"**{NAMES[arm]}**" + (" (ĐÃ DỪNG: vốn dưới mức sàn)" if acct.halted else ""),
           f"24 giờ: {r(day['sum_r'])} trên {day['n']} lệnh (thắng {day['wins']})",
           f"Từ đầu: {r(life['sum_r'])} trên {life['n']} lệnh, trung bình {r(life['avg_r'])}/lệnh",
           f"Vốn ảo: {num(acct.equity())} USD (bắt đầu {num(acct.start)}) · sụt giảm lớn nhất {num(life['max_dd'] * 100, 1)}%",
           f"Đang mở: {len(acct.positions)} lệnh, rủi ro {num(acct.open_risk())} USD"]
    for c in [c for c in acct.store.all("px_close") if c["closed"] >= now - 86400][-3:]:
        out.append(f"- {'Thắng' if c['r'] > 0 else 'Thua'} {r(c['r'])}: {pm.clean(c['label'], 90)}")
    return out


def digest(accts: dict[str, Account], now: float | None = None) -> bool:
    """One Vietnamese card for all arms, no mentions. True when Discord accepted it (or no webhook is set)."""
    now = now or time.time()
    lines = [ln for arm, a in accts.items() for ln in digest_lines(arm, a, now) + [""]]
    lines.append("Tiền ảo, không có lệnh thật. Mốc quyết định 15/01/2027: mỗi chiến lược cần 30 lệnh, trung bình từ +0,10R.")
    text = "\n".join(lines)
    log.info("digest | %s", text.replace("\n", " | "))
    url = os.getenv("DISCORD_WEBHOOK_URL", "")
    if not url.startswith("https://discord.com/api/webhooks/"):
        return True
    embed = {"author": {"name": "Thử nghiệm Polymarket (tiền ảo)"},
             "title": "Tổng kết ngày " + time.strftime("%d/%m/%Y", time.gmtime(now + 7 * 3600)),
             "description": text[:3500], "color": 0x3B82F6}
    try:
        r = httpx.post(url, json={"embeds": [embed], "allowed_mentions": {"parse": []}}, timeout=10)
        if r.status_code >= 300:
            log.warning("discord failed: HTTP %s", r.status_code)
        return r.status_code < 300
    except Exception as e:
        log.warning("discord failed: %s", type(e).__name__)
        return False


def digest_due(accts: dict[str, Account], now: float) -> bool:
    """Once per day after 08:00 ICT (01:00 UTC)."""
    store = next(iter(accts.values())).store
    day = time.strftime("%Y-%m-%d", time.gmtime(now - 3600))
    return (store.last("px_digest") or {}).get("day") != day


def one_pass(accts: dict[str, Account]):
    for arm, acct in accts.items():
        try:
            run_arm(arm, acct)
        except Exception as e:   # a venue outage must not stop the other arm or the loop
            log.warning("%s pass failed: %s: %s", arm, type(e).__name__, str(e)[:200])
    now = time.time()
    if accts and digest_due(accts, now) and digest(accts, now):
        next(iter(accts.values())).store.log("px_digest", day=time.strftime("%Y-%m-%d", time.gmtime(now - 3600)))
    with open(os.path.join(DATA_DIR, "px_heartbeat"), "w") as f:
        f.write(str(int(now)))


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    accts = accounts()
    if "--digest" in sys.argv:
        sys.exit(0 if digest(accts) else 1)
    log.info("paper arms %s, start %s USD, caps: %s", list(accts), os.getenv("PX_START", "200"),
             next(iter(accts.values())).lim if accts else None)
    while True:
        one_pass(accts)
        if "--once" in sys.argv:
            return
        time.sleep(float(os.getenv("PX_INTERVAL", "300")))


if __name__ == "__main__":
    main()
