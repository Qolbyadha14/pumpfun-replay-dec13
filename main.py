"""Selective crowd-confirmation bot for make.fun pumpfun-replay/v2.

Protocol: the harness sends one hello line, then one batch per slot; this
bot answers every batch with its orders for that slot (see vendor shim).

Idea: most new Pump.fun coins are losers, so selection is the whole game.
The main sleeve only buys very young coins that already look like a crowd
rather than a trap, at a small stake. A minimum-stake filler sleeve only
unlocks when the distinct-coin count falls behind pace toward the
20-coin round-trip guardrail. Exits are purely mechanical.

Deterministic: no network, no clock, no randomness. Standard library only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- main sleeve (tier A): early crowd confirmation ---
A_MAX_AGE_SLOTS = 40          # only in the coin's first 40 slots
A_MIN_BUYERS = 6              # distinct buyers already in
A_MAX_SELLS = 0               # nobody has sold yet
A_MIN_REAL_SOL = 1.5          # real quote reserves, SOL
A_MAX_REAL_SOL = 25.0
A_MAX_PRICE_MULT = 1.30       # price still within 1.3x of launch
A_MAX_CREATOR_BUY_SOL = 1.5   # creator skin, but not a loaded exit
A_MAX_TOP_SHARE = 0.45        # no single buyer dominates buy flow
A_STAKE_MAX = 40_000_000      # 0.04 SOL, also capped at 95% of size cap

# --- filler sleeves: only when behind guardrail pace ---
PACE_TARGET_COINS = 22        # buffer above the 20-coin guardrail
PACE_SLOTS = 45_000           # reach the target inside a 6h window
PACE_BEHIND = 1               # unlock filler when this far behind pace
B_MAX_AGE_SLOTS = 120
B_MIN_BUYERS = 5
B_MAX_SELLS = 1
B_MIN_REAL_SOL = 1.2
B_STAKE_MAX = 12_000_000      # 0.012 SOL
C_MAX_AGE_SLOTS = 400
C_MIN_BUYERS = 3
C_MIN_REAL_SOL = 1.1
C_STAKE_MAX = 11_000_000      # 0.011 SOL (guardrail needs >= 0.01)
C_BEHIND = 6                  # deeper shortfall unlocks tier C

MIN_STAKE = 11_000_000        # never buy below the round-trip minimum
BUY_SLIPPAGE_BPS = 2_000      # refuse to chase a >20% two-slot jump
SELL_SLIPPAGE_BPS = 10_000    # exits must fill, even into a dump

# --- mechanical exits ---
STOP_LOSS = 0.06              # -6%
TAKE_PROFIT = 0.30            # +30%
TRAIL_ARM = 0.20              # trailing stop arms after +20%
TRAIL_DROP = 0.08             # exit 8% below the peak once armed
STALE_SLOTS = 40              # no trades for 40 slots: leave
MAX_HOLD_SLOTS = 250          # time stop


class Coin:
    """Per-mint flow statistics gathered from batch events."""

    __slots__ = (
        "created_slot", "creator", "launch_price", "last_trade_slot",
        "buyers", "buy_count", "sell_count", "buy_sol", "per_user",
        "creator_buy_sol", "creator_sold", "complete",
    )

    def __init__(self, slot, creator, launch_price):
        self.created_slot = slot
        self.creator = creator
        self.launch_price = launch_price
        self.last_trade_slot = slot
        self.buyers = set()
        self.buy_count = 0
        self.sell_count = 0
        self.buy_sol = 0.0
        self.per_user = {}
        self.creator_buy_sol = 0.0
        self.creator_sold = False
        self.complete = False

    def top_share(self):
        if self.buy_sol <= 0 or not self.per_user:
            return 1.0
        return max(self.per_user.values()) / self.buy_sol


coins = {}          # mint -> Coin
traded = set()      # mints we have ordered a buy on (never rebuy)
entry_price = {}    # mint -> decision-time price of our buy
entry_slot = {}     # mint -> slot the position was first seen held
peak_price = {}     # mint -> highest price since entry
start_slot = None   # slot of the first batch, for pace


def curve_price(state, mint):
    curve = state.curves.get(mint)
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def observe(state, batch):
    """Fold this batch's events into per-coin statistics; return touched mints."""
    touched = []
    seen = set()
    for event in batch["events"]:
        mint = event["mint"]
        kind = event["event"]
        if kind == "CreateEvent":
            vt = int(event["virtual_token_reserves"])
            vq = int(event["virtual_quote_reserves"])
            launch = vq / vt if vt > 0 else 0.0
            coins[mint] = Coin(batch["slot"], event.get("creator"), launch)
        elif kind == "TradeEvent":
            coin = coins.get(mint)
            if coin is None:
                continue
            coin.last_trade_slot = batch["slot"]
            amount = int(event.get("quote_amount") or event.get("sol_amount") or 0) / SOL
            user = event.get("user")
            if event["is_buy"]:
                coin.buy_count += 1
                coin.buy_sol += amount
                coin.buyers.add(user)
                coin.per_user[user] = coin.per_user.get(user, 0.0) + amount
                if user == coin.creator:
                    coin.creator_buy_sol += amount
            else:
                coin.sell_count += 1
                if user == coin.creator:
                    coin.creator_sold = True
        elif kind == "CompleteEvent":
            coin = coins.get(mint)
            if coin is not None:
                coin.complete = True
        if mint not in seen:
            seen.add(mint)
            touched.append(mint)
    return touched


def reconcile_fills(batch):
    """A rejected or failed buy never traded: allow the coin to be reconsidered."""
    for fill in batch["fills"]:
        if fill.get("side") == "buy" and fill.get("status") not in ("filled", None):
            mint = fill.get("mint")
            traded.discard(mint)
            entry_price.pop(mint, None)


def exit_orders(state, batch, pending_sell):
    orders = []
    slot = batch["slot"]
    for mint, holding in list(state.positions.items()):
        if mint in pending_sell:
            continue
        coin = coins.get(mint)
        if coin is not None and coin.complete:
            continue  # harness closes completed curves itself
        price = curve_price(state, mint)
        if price <= 0:
            continue
        if mint not in entry_slot:
            entry_slot[mint] = slot
            if mint not in entry_price and holding.token_amount > 0:
                entry_price[mint] = holding.cost_lamports / holding.token_amount
            peak_price[mint] = price
        entry = entry_price.get(mint, 0.0)
        if entry <= 0:
            continue
        peak_price[mint] = max(peak_price.get(mint, price), price)
        gain = price / entry - 1.0
        peak_gain = peak_price[mint] / entry - 1.0
        held_slots = slot - entry_slot[mint]
        last_trade = coin.last_trade_slot if coin is not None else slot
        leave = (
            gain <= -STOP_LOSS
            or gain >= TAKE_PROFIT
            or (peak_gain >= TRAIL_ARM and price <= peak_price[mint] * (1.0 - TRAIL_DROP))
            or (coin is not None and coin.creator_sold and held_slots > 2)
            or held_slots >= MAX_HOLD_SLOTS
            or (slot - last_trade >= STALE_SLOTS and held_slots >= STALE_SLOTS)
        )
        if leave:
            orders.append({
                "side": "sell",
                "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            pending_sell.add(mint)
    # forget bookkeeping for positions that are gone
    for mint in list(entry_slot):
        if mint not in state.positions and mint not in pending_sell:
            entry_slot.pop(mint, None)
            peak_price.pop(mint, None)
    return orders


def entry_orders(state, batch, touched, pending_buy, pending_sell, slots_left, order_room):
    orders = []
    slot = batch["slot"]
    elapsed = slot - start_slot if start_slot is not None else 0
    pace_needed = PACE_TARGET_COINS * min(elapsed / PACE_SLOTS, 1.0)
    behind = pace_needed - len(traded)
    tx_fee = state.tx_fee_lamports()
    free_cash = state.free_cash_lamports()
    for mint in touched:
        if slots_left <= 0 or len(orders) >= order_room:
            break
        if mint in traded or mint in state.positions:
            continue
        if mint in pending_buy or mint in pending_sell:
            continue
        coin = coins.get(mint)
        curve = state.curves.get(mint)
        if coin is None or curve is None or coin.complete or curve.complete:
            continue
        if coin.creator_sold:
            continue
        cap = state.max_buy_lamports(mint)
        if cap < MIN_STAKE:
            continue
        age = slot - coin.created_slot
        real_sol = curve.real_quote_reserves / SOL
        price = curve_price(state, mint)
        price_mult = price / coin.launch_price if coin.launch_price > 0 else 99.0
        stake = None
        if (
            age <= A_MAX_AGE_SLOTS
            and len(coin.buyers) >= A_MIN_BUYERS
            and coin.sell_count <= A_MAX_SELLS
            and A_MIN_REAL_SOL <= real_sol <= A_MAX_REAL_SOL
            and price_mult <= A_MAX_PRICE_MULT
            and coin.creator_buy_sol <= A_MAX_CREATOR_BUY_SOL
            and coin.top_share() <= A_MAX_TOP_SHARE
        ):
            stake = min(cap * 95 // 100, A_STAKE_MAX)
        elif (
            behind > PACE_BEHIND
            and age <= B_MAX_AGE_SLOTS
            and len(coin.buyers) >= B_MIN_BUYERS
            and coin.sell_count <= B_MAX_SELLS
            and real_sol >= B_MIN_REAL_SOL
        ):
            stake = min(cap * 95 // 100, B_STAKE_MAX)
        elif (
            behind > C_BEHIND
            and age <= C_MAX_AGE_SLOTS
            and len(coin.buyers) >= C_MIN_BUYERS
            and real_sol >= C_MIN_REAL_SOL
        ):
            stake = min(cap * 95 // 100, C_STAKE_MAX)
        if stake is None or stake < MIN_STAKE:
            continue
        if free_cash < stake + tx_fee:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": stake,
            "max_slippage_bps": BUY_SLIPPAGE_BPS,
        })
        traded.add(mint)
        entry_price[mint] = price
        free_cash -= stake + tx_fee
        slots_left -= 1
    return orders


def prune(state, slot):
    """Drop flow stats for coins too old to enter and not held.

    Keeps memory bounded when the final window carries the full universe:
    entry tiers only look at coins up to C_MAX_AGE_SLOTS old, and exits only
    need the creator/staleness flags of held positions.
    """
    if slot % 1000 != 0:
        return
    for mint in list(coins):
        coin = coins[mint]
        if mint not in state.positions and slot - coin.created_slot > 2000:
            del coins[mint]


def on_batch(state, batch):
    global start_slot
    if start_slot is None:
        start_slot = batch["slot"]
    reconcile_fills(batch)
    touched = observe(state, batch)
    prune(state, batch["slot"])
    pending_buy = set()
    pending_sell = set()
    for pending in state.pending.values():
        if pending.order["side"] == "buy":
            pending_buy.add(pending.order["mint"])
        else:
            pending_sell.add(pending.order["mint"])
    orders = exit_orders(state, batch, pending_sell)
    caps = state.hello["caps"]
    slots_left = caps["max_open_positions"] - state.committed_position_count()
    order_room = caps["max_orders_per_batch"] - len(orders)
    if slots_left > 0 and order_room > 0:
        orders += entry_orders(
            state, batch, touched, pending_buy, pending_sell, slots_left, order_room
        )
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
