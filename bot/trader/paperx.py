"""Venue-agnostic paper engine: one account per strategy arm, fills against a venue's live order book, the same
hard caps as the live bot (risk.CAPS). No real order can leave this module: a venue here is a read-only object.

A venue provides:  book(instrument) -> {'bids': [(price, size)], 'asks': [(price, size)]} best first
                   fee(rate, price, qty) -> taker fee in account currency
                   settlement(position) -> final payout per unit, or None while the instrument still trades

A strategy hands over an Intent: what to buy and the worst price it accepts. It never names a size; the engine
sizes every entry from the account's risk budget. 1R = what the position loses at its stop. An instrument with no
enforceable stop (a binary outcome token) has stop 0, so 1R = the whole premium plus the entry fee.

shortcut: long-only (buying a token, incl. the NO token); short perps need a margin model, add it with the first
perp strategy."""
import logging
import math
import random
import time
from dataclasses import dataclass, field

from .risk import CAPS, _clamp, daily_room, floor_step
from .store import Store


log = logging.getLogger("paperx")


@dataclass(frozen=True)
class Limits:
    risk_pct: float = CAPS["risk_pct"]              # equity lost when one position goes to its stop
    max_total_risk: float = CAPS["max_total_risk"]  # all open positions together, incl. the new one
    daily_stop_pct: float = CAPS["daily_stop_pct"]  # counts the risk of the next entry (risk.daily_room)
    leverage: float = 1.0                           # cash venues: 1x; never above CAPS['leverage']
    floor_equity: float = 85.0                      # full stop; 8/18.74 of the start, the live bot's ratio
    max_entries_day: int = 6

    def __post_init__(self):
        if self.risk_pct <= 0 or self.daily_stop_pct <= 0 or self.leverage <= 0:
            raise ValueError("risk_pct, daily_stop_pct and leverage must be > 0")
        _clamp(self, risk_pct=CAPS["risk_pct"], max_total_risk=CAPS["max_total_risk"],
               daily_stop_pct=CAPS["daily_stop_pct"], leverage=CAPS["leverage"])


@dataclass
class Intent:
    strategy: str
    venue: str
    instrument: str          # venue id of the thing to buy (Polymarket: outcome token id)
    market_id: str
    event_id: str            # one open position per event
    label: str               # cleaned display text
    limit: float             # worst acceptable average fill price
    fee_rate: float
    min_qty: float
    stop: float = 0.0        # 0 = no enforceable stop: the whole premium is at risk
    step: float = 0.01
    meta: dict = field(default_factory=dict)


def fill_buy(asks: list[tuple], qty: float, limit: float) -> tuple[float, float]:
    """Walk the asks up to `limit`: (filled qty, average price). (0, 0) when nothing is offered at or below it."""
    got = cost = 0.0
    for price, size in asks:
        if price > limit + 1e-12 or got >= qty:
            break
        take = min(size, qty - got)
        got, cost = got + take, cost + take * price
    return (got, cost / got) if got > 0 else (0.0, 0.0)


def fill_sell(bids: list[tuple], qty: float) -> tuple[float, float]:
    got = cash = 0.0
    for price, size in bids:
        if got >= qty:
            break
        take = min(size, qty - got)
        got, cash = got + take, cash + take * price
    return (got, cash / got) if got > 0 else (0.0, 0.0)


def mark(bids: list[tuple], qty: float) -> float:
    """Per-unit value if the whole position were sold into the bids now; what the book cannot absorb counts as 0."""
    got, avg = fill_sell(bids, qty)
    return got * avg / qty if qty > 0 else 0.0


class Account:
    """One arm: cash, open positions and the day's counters, persisted as 'px_state' events in its Store."""

    def __init__(self, name: str, store: Store, venues: dict, start: float = 200.0, limits: Limits | None = None,
                 now=time.time):
        self.name, self.store, self.venues, self.lim, self.now = name, store, venues, limits or Limits(), now
        st = store.last("px_state") or {}
        self.cash = st.get("cash", start)
        self.positions: list[dict] = st.get("positions", [])
        self.day = st.get("day", "")
        self.day_start = st.get("day_start", start)
        self.entries_today = st.get("entries_today", 0)
        self.halted = st.get("halted", False)
        self.marks: dict = st.get("marks", {})      # instrument -> last bid seen
        self.start = st.get("start", start)

    def _save(self):
        self.store.log("px_state", cash=self.cash, positions=self.positions, day=self.day, day_start=self.day_start,
                       entries_today=self.entries_today, halted=self.halted, marks=self.marks, start=self.start)

    def equity(self) -> float:
        return self.cash + sum(p["qty"] * self.marks.get(p["instrument"], 0.0) for p in self.positions)

    def open_risk(self) -> float:
        return sum(p["risk"] for p in self.positions)

    def roll_day(self):
        day = time.strftime("%Y-%m-%d", time.gmtime(self.now()))
        if day != self.day:
            self.day, self.day_start, self.entries_today = day, self.equity(), 0
            self._save()

    def reject(self, it: Intent, risk: float) -> str | None:
        """Reason this entry may not open, or None. Every cap is checked here, before the book is touched."""
        eq = self.equity()
        if self.halted or eq < self.lim.floor_equity:
            return "floor"
        if any(p["event_id"] == it.event_id for p in self.positions):
            return "event already held"
        if self.entries_today >= self.lim.max_entries_day:
            return "max entries per day reached"
        if self.open_risk() + risk > self.lim.max_total_risk * eq + 1e-9:
            return f"total open risk {self.open_risk() + risk:.2f} > {self.lim.max_total_risk:.0%} of equity"
        return daily_room(self.day_start, eq, risk, self.lim)

    def enter(self, it: Intent) -> tuple[dict | None, str | None]:
        """Size from the risk budget, fill on the live book, record. -> (position, None) or (None, reason)."""
        self.roll_day()
        if not (math.isfinite(it.limit) and 0 <= it.stop < it.limit and it.fee_rate >= 0 and it.min_qty > 0):
            return None, "bad intent"
        venue = self.venues[it.venue]
        budget = self.equity() * self.lim.risk_pct
        why = self.reject(it, budget)
        if why:
            return None, why
        bk = venue.book(it.instrument)
        asks = [a for a in bk["asks"] if a[0] <= it.limit + 1e-12]
        if not asks:
            return None, "book too thin at the limit price"
        # size from the price actually offered, then shrink until the filled risk fits the budget
        qty = floor_step(budget / (asks[0][0] - it.stop + venue.fee(it.fee_rate, asks[0][0], 1.0)), it.step)
        if qty < it.min_qty:   # too small is rejected, never rounded up (same rule as risk.size_v2)
            return None, f"qty {qty} < min {it.min_qty} for a {budget:.2f} risk budget"
        for _ in range(6):
            got, avg = fill_buy(asks, qty, it.limit)
            got = floor_step(got, it.step)
            if got < it.min_qty:
                return None, "book too thin at the limit price"
            if not (math.isfinite(avg) and it.stop < avg <= it.limit + 1e-9):   # a venue adapter returned a bad level
                return None, "bad fill price"
            fee_in = venue.fee(it.fee_rate, avg, got)
            risk = got * (avg - it.stop) + fee_in
            if risk <= budget + 1e-9:
                break
            qty = floor_step(got * budget / risk - it.step, it.step)
        else:
            return None, "could not size inside the risk budget"
        cost = got * avg / self.lim.leverage + fee_in
        if cost > self.cash:
            return None, "not enough cash"
        pos = {"id": f"{int(self.now())}-{it.instrument[:8]}", "strategy": it.strategy, "venue": it.venue,
               "instrument": it.instrument, "market_id": it.market_id, "event_id": it.event_id, "label": it.label,
               "qty": got, "entry": avg, "fee_in": fee_in, "stop": it.stop, "fee_rate": it.fee_rate,
               "risk": risk, "opened": int(self.now()), "meta": it.meta}
        self.cash -= got * avg + fee_in
        self.positions.append(pos)
        self.marks[it.instrument] = mark(bk["bids"], got)   # marked at what the bids would pay: the spread is a loss now
        self.entries_today += 1
        self.store.log("px_open", **pos)
        self._save()
        return pos, None

    def _close(self, pos: dict, price: float, fee_out: float, why: str) -> dict:
        pnl = pos["qty"] * (price - pos["entry"]) - pos["fee_in"] - fee_out
        self.cash += pos["qty"] * price - fee_out
        self.positions.remove(pos)
        self.marks.pop(pos["instrument"], None)
        rec = {**pos, "exit": price, "fee_out": fee_out, "pnl": pnl, "r": pnl / pos["risk"], "why": why,
               "closed": int(self.now()), "equity": self.equity()}
        self.store.log("px_close", **rec)
        self._save()   # at once: a crash later in the pass must not settle this position a second time
        return rec

    def tick(self) -> list[dict]:
        """Settle what resolved, fill stops, refresh marks, apply the floor. -> the positions closed this pass."""
        self.roll_day()
        done = []
        for pos in list(self.positions):
            venue = self.venues[pos["venue"]]
            try:
                final = venue.settlement(pos)
                if final is not None:
                    done.append(self._close(pos, final, 0.0, "resolved"))
                    continue
                bids = venue.book(pos["instrument"])["bids"]
            except Exception as e:   # one dead market (404 book, outage) must not block the other positions
                log.warning("%s tick %s: %s", self.name, pos["id"], type(e).__name__)
                continue
            self.marks[pos["instrument"]] = mark(bids, pos["qty"])
            if pos["stop"] > 0 and bids and bids[0][0] <= pos["stop"]:   # a gap fills below the stop: R < -1 is real
                got, avg = fill_sell(bids, pos["qty"])
                if got >= pos["qty"] - 1e-9:
                    done.append(self._close(pos, avg, venue.fee(pos["fee_rate"], avg, got), "stop"))
        if not self.halted and self.equity() < self.lim.floor_equity:
            self.halted = True
            self.store.log("px_halt", equity=self.equity())
        self._save()
        return done


def luck(closes: list[dict], draws: int = 5000, seed: int = 7) -> float | None:
    """How often pure chance averages at least the R seen here. "Chance" = every token wins exactly as often as its all-in
    cost says (0.20 paid -> 20 %), i.e. zero edge after fees. None unless every trade is an all-or-nothing token.
    Coin-price markets (`fair`) that settle on the same day win or lose together, so they share one draw: counting them
    as separate evidence would make a lucky day look like proof."""
    if not closes or any(c["stop"] > 0 or c["exit"] not in (0.0, 1.0) for c in closes):
        return None
    cost = [c["risk"] / c["qty"] for c in closes]
    if any(not 0 < p < 1 for p in cost):
        return None
    seen, rng = sum(c["r"] for c in closes), random.Random(seed)
    days: dict = {}
    for k, (c, p) in enumerate(zip(closes, cost)):
        days.setdefault(c["closed"] // 86400 if c.get("strategy") == "fair" else f"t{k}", []).append(p)
    hits = 0
    for _ in range(draws):
        total = -float(len(cost))
        for group in days.values():
            u = rng.random()
            total += sum(1 / p for p in group if u < p)
        hits += total >= seen - 1e-9
    return hits / draws


def stats(store: Store, since: int = 0) -> dict:
    """Closed-trade numbers for the digest and the decision table.
    avg_r weighs every trade the same; money_r = pnl / money risked, so a tiny fill cannot carry the result.
    max_dd marks open positions at the bid (spread included); closed_dd counts only finished trades."""
    closes = [c for c in store.all("px_close") if c["closed"] >= since]
    rs, risked = [c["r"] for c in closes], sum(c["risk"] for c in closes)
    eq, peak, dd = None, 0.0, 0.0
    for s in store.all("px_equity"):
        eq = s["equity"]
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak if peak else 0.0)
    bal = top = (store.last("px_state") or {}).get("start", 200.0)
    cdd = 0.0
    for c in closes:
        bal += c["pnl"]
        top = max(top, bal)
        cdd = max(cdd, (top - bal) / top)
    pnl = sum(c["pnl"] for c in closes)
    return {"n": len(rs), "wins": sum(r > 0 for r in rs), "sum_r": sum(rs), "avg_r": sum(rs) / len(rs) if rs else 0.0,
            "pnl": pnl, "money_r": pnl / risked if risked else 0.0, "max_dd": dd, "closed_dd": cdd, "equity": eq,
            "luck": luck(closes)}
