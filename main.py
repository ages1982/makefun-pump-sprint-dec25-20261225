"""Dec 25 Pump Sprint: Tiny Tickets, Proven Flow, Quick Banking.

Deterministic paper-trading bot for make.fun pumpfun-replay/v2.
Protocol: one hello line, then one batch per slot; every batch is
answered with that slot's orders. Paper money only -- no wallet, no
network, no randomness, no wall clock -- so the same stream always
produces byte-identical orders.

Design, from this sprint's early board (every scored entry so far is
below zero, the leader only about -0.13): the edge is losing less.
- Tiny fixed ticket (0.03 SOL, still 3x the 0.01 SOL round-trip
  guardrail) so no single rug can sink the run, and at most two new
  buys per batch so entries stay selective instead of spraying.
- Buy only young coins with proven, broad, still-accelerating demand:
  12+ distinct non-creator buyers, at least 4 SOL of buy flow with
  sells under 15% of buys, the recent window still buy-dominated,
  creator has never sold, price already 1.6x-2.8x its creation price
  (momentum proven, not yet parabolic), and real reserves deep enough
  that the ticket fits well under the size cap.
- Bank gains mechanically and cut losers faster than they can grow:
  5% hard stop, 25% take-profit, trailing stop armed at +12% giving
  back 5%, instant exit on a creator sell or a liquidity collapse,
  a 500-slot time cap, and a full flatten late in the 6h window.
- Filters relax in three timed steps only if too few coins have
  traded, keeping the 20-coin guardrail reachable without loosening
  early quality; buying stops well before the window ends.
"""
import sys, json, math
from collections import deque

SOL = 1_000_000_000
STAKE = 30_000_000           # 0.03 SOL paper ticket per coin
MIN_BUY = 15_000_000
STOP = 0.05
TAKE = 0.25
TRAIL_ARM = 0.12
TRAIL_GIVE = 0.05
TIME_CAP = 500               # max slots held
MAX_AGE = 300                # only coins this young may be entered
BUY_SLIP = 600
SELL_SLIP = 2000
NO_BUY_AFTER = 40000         # elapsed slots
FLATTEN_AFTER = 50000        # elapsed slots; sell everything left

hello = None
coins = {}
bought = set()
pending = {}
entry_slot = {}
peak = {}
entry_liq = {}
first_slot = None
seq_no = 0


def fresh(slot, creator):
    return {"born": slot, "creator": creator, "p0": None, "price": None,
            "liq": 0, "buy_sol": 0, "sell_sol": 0, "buys": 0, "sells": 0,
            "buyers": set(), "creator_sold": False, "complete": False,
            "last": slot, "recent": deque(maxlen=24)}


def price_of(e):
    vq = int(e.get("virtual_quote_reserves") or e.get("virtual_sol_reserves") or 0)
    vt = int(e.get("virtual_token_reserves") or 0)
    return vq / vt if vq and vt else None


def on_event(e, slot):
    mint = e.get("mint")
    if not mint:
        return
    kind = e.get("event")
    if kind == "CreateEvent":
        c = coins.setdefault(mint, fresh(slot, e.get("creator") or e.get("user")))
        c["born"] = slot
        c["creator"] = e.get("creator") or e.get("user")
        p = price_of(e)
        if p:
            c["p0"] = c["price"] = p
        return
    c = coins.get(mint)
    if c is None:
        c = coins[mint] = fresh(slot, e.get("creator"))
    if kind == "CompleteEvent":
        c["complete"] = True
        return
    if kind != "TradeEvent":
        return
    p = price_of(e)
    if p:
        c["price"] = p
        if c["p0"] is None:
            c["p0"] = p
    c["liq"] = int(e.get("real_quote_reserves") or e.get("real_sol_reserves") or c["liq"])
    amt = int(e.get("sol_amount") or e.get("quote_amount") or 0)
    user = e.get("user")
    c["last"] = slot
    c["recent"].append(amt if e.get("is_buy") else -amt)
    if e.get("is_buy"):
        c["buy_sol"] += amt
        c["buys"] += 1
        if user != c["creator"] and len(c["buyers"]) < 80:
            c["buyers"].add(user)
    else:
        c["sell_sol"] += amt
        c["sells"] += 1
        if user == c["creator"]:
            c["creator_sold"] = True


def decide(batch):
    global first_slot, seq_no
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    elapsed = slot - first_slot
    for e in batch.get("events", []):
        on_event(e, slot)
    for m in batch.get("marks", []):
        c = coins.get(m["mint"])
        if c is not None:
            p = price_of(m)
            if p:
                c["price"] = p
            c["liq"] = int(m["real_quote_reserves"])
    for f in batch.get("fills", []):
        pending.pop(f["client_id"], None)
        if f["status"] == "filled" and f["side"] == "buy":
            entry_slot[f["mint"]] = slot
            c = coins.get(f["mint"])
            entry_liq[f["mint"]] = c["liq"] if c else 0
            peak[f["mint"]] = 1.0
    account = batch.get("account", {})
    cash = int(account.get("cash_lamports", 0))
    positions = {p["mint"]: p for p in account.get("positions", [])}
    caps = hello["caps"]
    fees = hello["fees"]
    tx_fee = int(fees["base_fee_lamports"]) + int(fees["priority_fee_lamports"])
    orders = []

    def add(order):
        global seq_no
        if len(orders) >= caps["max_orders_per_batch"]:
            return False
        seq_no += 1
        order["client_id"] = "o%d" % seq_no
        orders.append(order)
        pending[order["client_id"]] = (order["mint"], order["side"], slot,
                                        int(order.get("quote_lamports", 0)))
        return True

    # Exits first: bank or cut before considering any new entry.
    for mint in sorted(positions):
        pos = positions[mint]
        tokens = int(pos["token_amount"])
        cost = int(pos["cost_lamports"])
        c = coins.get(mint)
        if tokens <= 0 or cost <= 0 or c is None or not c["price"]:
            continue
        ratio = tokens * c["price"] / cost
        peak[mint] = max(peak.get(mint, 1.0), ratio)
        age = slot - entry_slot.get(mint, slot)
        reason = None
        if elapsed > FLATTEN_AFTER:
            reason = "flatten"
        elif ratio <= 1 - STOP:
            reason = "stop"
        elif ratio >= 1 + TAKE:
            reason = "take"
        elif peak[mint] >= 1 + TRAIL_ARM and ratio <= peak[mint] * (1 - TRAIL_GIVE):
            reason = "trail"
        elif c["creator_sold"]:
            reason = "creator sold"
        elif entry_liq.get(mint) and c["liq"] < 0.4 * entry_liq[mint]:
            reason = "liquidity gone"
        elif age > TIME_CAP or slot - c["last"] > 700:
            reason = "time"
        if reason and not any(p[0] == mint and p[1] == "sell" for p in pending.values()):
            add({"side": "sell", "mint": mint, "token_amount": str(tokens),
                 "max_slippage_bps": SELL_SLIP})

    if elapsed > NO_BUY_AFTER:
        return orders
    relax = 0
    if elapsed > 9000 and len(bought) < 8:
        relax = 1
    if elapsed > 20000 and len(bought) < 16:
        relax = 2
    if elapsed > 32000 and len(bought) < 22:
        relax = 3
    need_buyers = (12, 8, 6, 4)[relax]
    need_buy_sol = (4.0, 2.2, 1.2, 0.7)[relax] * SOL
    need_up = (1.6, 1.4, 1.2, 1.08)[relax]
    max_sell_ratio = (0.15, 0.20, 0.28, 0.35)[relax]
    committed = len(positions) + sum(1 for p in pending.values() if p[1] == "buy")
    reserved = sum(p[3] + tx_fee for p in pending.values() if p[1] == "buy")
    free = cash - reserved
    cap_bps = caps["max_order_bps_of_real_reserve"]
    scored = []
    for mint, c in coins.items():
        if mint in bought or mint in positions or c["complete"] or c["creator_sold"]:
            continue
        age = slot - c["born"]
        if age < 5 or age > MAX_AGE or not c["price"] or not c["p0"]:
            continue
        if len(c["buyers"]) < need_buyers or c["buys"] < need_buyers + 5:
            continue
        if c["buy_sol"] < need_buy_sol or c["sell_sol"] > max_sell_ratio * c["buy_sol"]:
            continue
        up = c["price"] / c["p0"]
        if up < need_up or up > 2.8:
            continue
        rb = sum(x for x in c["recent"] if x > 0)
        rs = -sum(x for x in c["recent"] if x < 0)
        if rs > 0.2 * max(rb, 1):
            continue
        size_cap = c["liq"] * cap_bps // 10000
        stake = min(STAKE, size_cap * 9 // 10)
        if stake < MIN_BUY:
            continue
        score = (math.log1p(c["buy_sol"] / SOL) + 0.35 * len(c["buyers"])
                 + 1.1 * math.log(up)
                 + 0.5 * math.log1p(max(rb - rs, 0) / SOL))
        scored.append((-score, mint, stake))
    scored.sort()
    buys_now = 0
    for _neg, mint, stake in scored:
        if buys_now >= 2 or committed >= caps["max_open_positions"]:
            break
        if free < stake + tx_fee:
            break
        if add({"side": "buy", "mint": mint, "quote_lamports": str(stake),
                "max_slippage_bps": BUY_SLIP}):
            bought.add(mint)
            committed += 1
            free -= stake + tx_fee
            buys_now += 1

    if slot % 500 == 0:
        for m in [m for m, c in coins.items()
                  if m not in positions and slot - c["born"] > 5000]:
            del coins[m]
        for cid in [cid for cid, p in pending.items() if slot - p[2] > 40]:
            del pending[cid]
    return orders


def main_loop():
    global hello
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        kind = msg.get("type")
        if kind == "hello":
            hello = msg
        elif kind == "batch" and hello is not None:
            orders = decide(msg)
            out.write(json.dumps({"type": "reply", "seq": msg["seq"],
                                  "orders": orders}, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main_loop()
