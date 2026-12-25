"""Forward paper run of the Polymarket strategies: one Account (own SQLite file, own 200 USD) per arm.

  python -m trader.paperx_main            loop: every PX_INTERVAL s settle, mark, scan, enter; one digest per day
  python -m trader.paperx_main --once     a single pass
  python -m trader.paperx_main --digest   post the digest now
  python -m trader.paperx_main --report   print the digest here, send nothing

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


GATE_N, GATE_R, KILL_DD, LUCK_MAX = 30, 0.10, 0.15, 0.05   # roadmap G2 / K2; LUCK_MAX: proposed, docs/backtest/2026-12-25


def verdict(life: dict, first: int | None, now: float) -> str:
    """One plain sentence per arm against the rules set for 15/01/2027."""
    n = life["n"]
    if life["max_dd"] >= KILL_DD:
        return f"NÊN DỪNG nhánh này: sụt giảm {num(life['max_dd'] * 100, 1)}%, chạm ngưỡng {num(KILL_DD * 100, 0)}%"
    if n < GATE_N:
        s = f"Chưa đủ dữ liệu để kết luận: {n}/{GATE_N} lệnh"
        days = (now - first) / 86400 if first else 0
        if n and days >= 1:
            s += ", theo tốc độ này đủ khoảng " + time.strftime("%d/%m/%Y", time.gmtime(now + (GATE_N - n) * days / n * 86400 + 7 * 3600))
        return s
    if life["avg_r"] < 0:
        return f"NÊN DỪNG nhánh này: sau {n} lệnh trung bình vẫn lỗ"
    if life["avg_r"] < GATE_R:
        return f"CHƯA ĐẠT: trung bình dưới +{num(GATE_R)}R sau {n} lệnh"
    if life["luck"] is None or life["luck"] > LUCK_MAX:
        return f"Đạt mức tối thiểu ({n} lệnh, từ +{num(GATE_R)}R) nhưng CHƯA loại được may mắn"
    return f"Chiến lược có dấu hiệu lợi thế thật sau {n} lệnh. Polymarket vẫn không dùng tiền thật (lý do pháp lý)"


def digest_lines(arm: str, acct: Account, now: float) -> list[str]:
    day, life = stats(acct.store, int(now) - 86400), stats(acct.store)
    r = lambda v: num(v, 2, sign=True) + "R"   # noqa: E731
    usd = lambda v: num(v, 2, sign=True) + " USD"   # noqa: E731
    opens = acct.store.all("px_open")
    out = [f"**{NAMES[arm]}**" + (" (ĐÃ DỪNG: vốn dưới mức sàn)" if acct.halted else ""),
           f"Kết luận: {verdict(life, opens[0]['ts'] if opens else None, now)}",
           f"24 giờ: {usd(day['pnl'])} trên {day['n']} lệnh (thắng {day['wins']})"]
    if life["n"]:
        out.append(f"Từ đầu: {usd(life['pnl'])} trên {life['n']} lệnh (thắng {life['wins']}), trung bình "
                   f"{r(life['avg_r'])}/lệnh, tính theo tiền {r(life['money_r'])}")
    if life["luck"] is not None and life["n"] >= 10:   # on a handful of trades the number reads as proof and is not
        out.append(f"Nếu chiến lược không có lợi thế, may rủi vẫn cho kết quả từ mức này trở lên trong {num(life['luck'] * 100, 0)}% trường hợp")
    out += [f"Vốn ảo nếu bán hết ngay: {num(acct.equity())} USD (bắt đầu {num(acct.start)}) · sụt giảm lớn nhất "
            f"{num(life['max_dd'] * 100, 1)}%, chỉ tính lệnh đã đóng {num(life['closed_dd'] * 100, 1)}%",
            f"Đang mở: {len(acct.positions)} lệnh, rủi ro {num(acct.open_risk())} USD"]
    for c in [c for c in acct.store.all("px_close") if c["closed"] >= now - 86400][-3:]:
        out.append(f"- {'Thắng' if c['r'] > 0 else 'Thua'} {usd(c['pnl'])} ({r(c['r'])}): {pm.clean(c['label'], 90)}")
    return out


def digest_text(accts: dict[str, Account], now: float) -> str:
    lines = [ln for arm, a in accts.items() for ln in digest_lines(arm, a, now) + [""]]
    lines.append("Tiền ảo, không có lệnh thật. 1R = số tiền mất nếu lệnh thua (khoảng 2 USD). "
                 "Mốc 15/01/2027: mỗi chiến lược cần 30 lệnh, trung bình từ +0,10R.")
    return "\n".join(lines)


def digest(accts: dict[str, Account], now: float | None = None) -> bool:
    """One Vietnamese card for all arms, no mentions. True when Discord accepted it (or no webhook is set)."""
    now = now or time.time()
    text = digest_text(accts, now)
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
    if "--report" in sys.argv:
        return print(digest_text(accts, time.time()))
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
