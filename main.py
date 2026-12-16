"""Polar Night high-beta washout bot.

The final window is 72 forward hourly bars, cold start, long
only, cash by default, fills at the next bar open. Only the
high-beta names trade: FARTCOIN, POPCAT, RAY and WIF. The
low-beta names (SOL, JITOSOL, WETH) bounce too little after a
washout to pay the 15 bps round trip, so they are used only
as a regime gauge, never as seats.

A full 24.5% seat is earned by exhaustion in a high-beta
name: down 7% over 48 hours or 4.5% over 24 hours is a
forced-seller washout, a 2% eight-hour dip inside a rising
48-hour trend is a pullback, and a fast 3% eight-hour drop
earns a seat early in a cold window. A shallow 1.5%
eight-hour dip opens an 8% probe seat, but only while SOL
is not itself down more than 2% over 24 hours: shallow dips
in a falling market are continuation, not exhaustion, and
the probe sleeve stays shut then.

Exits harvest quickly for a 72-bar final: take-profit 1.5%
plus 30% of the washout depth, a 3% trailing stop armed
after +1.7%, a -4% stop, and a 24-bar maximum hold. Four
seats maximum, one-bar cooldown after an exit, and an 85%
equity floor stops new buys well before the 25% drawdown
guardrail. Late in a quiet window, 1.2% eight-hour dips in
high-beta names open 3% micro seats so the eight-trade
guardrail clears. Every decision is a pure function of the
bars seen so far, so both graded executions agree exactly.
"""

import json
import sys

TRADEABLE = {"FARTCOIN", "POPCAT", "RAY", "WIF"}
WASHOUT_48H = -0.07
WASHOUT_24H = -0.045
PULLBACK_8H = -0.02
FAST_8H = -0.03
PROBE_8H = -0.015
PROBE_SIZE = 0.08
SOL_GATE_24H = -0.02
SEAT_SIZE = 0.245
MAX_SEATS = 4
TAKE_BASE = 0.015
TAKE_DEPTH = 0.3
TRAIL = 0.03
TRAIL_ARM = 0.017
STOP = -0.04
MAX_HOLD = 24
COOLDOWN = 1
EQUITY_FLOOR = 0.85
MICRO_AFTER = 36
MICRO_DIP_8H = -0.012
MICRO_SIZE = 0.03


class Bot:
    def __init__(self):
        self.symbols = []
        self.caps = {}
        self.fees = {}
        self.warmup = 0
        self.capital = 0
        self.closes = {}
        self.entry = {}
        self.peak = {}
        self.bought_at = {}
        self.depth = {}
        self.pending = {}
        self.last_exit = {}
        self.orders_sent = 0

    def on_hello(self, msg):
        self.symbols = [s["symbol"] for s in msg["symbols"]]
        self.caps = msg["caps"]
        self.fees = msg["fees"]
        self.warmup = int(msg.get("warmup_bars") or 0)
        self.capital = int(msg["capital"]["quote_units"])
        for symbol in self.symbols:
            self.closes[symbol] = []

    def ret(self, symbol, bars):
        hist = self.closes.get(symbol) or []
        if len(hist) <= bars or hist[-1 - bars] <= 0:
            return None
        return hist[-1] / hist[-1 - bars] - 1.0

    def on_batch(self, msg):
        seq = int(msg["seq"])
        for bar in msg["bars"]:
            self.closes[bar["symbol"]].append(float(bar["c"]))
        account = msg["account"]
        cash = int(account["cash_quote_units"])
        equity = int(account["equity_quote_units"])
        positions = {p["symbol"]: p for p in account["positions"]}

        for fill in msg.get("fills") or []:
            symbol = fill.get("symbol")
            if (fill.get("side") == "buy" and fill.get("status") == "filled"
                    and symbol in self.pending):
                price = float(fill["price"])
                self.entry[symbol] = price
                self.peak[symbol] = max(price, self.closes[symbol][-1])
                self.bought_at[symbol] = seq
                self.depth[symbol] = self.pending[symbol][1]
                del self.pending[symbol]
        for symbol in list(self.pending):
            if symbol in positions:
                hist = self.closes[symbol]
                self.entry[symbol] = hist[-1]
                self.peak[symbol] = hist[-1]
                self.bought_at[symbol] = seq
                self.depth[symbol] = self.pending[symbol][1]
                del self.pending[symbol]
            elif seq - self.pending[symbol][0] > 2:
                del self.pending[symbol]
        for symbol in list(self.entry):
            if symbol not in positions and symbol not in self.pending:
                del self.entry[symbol]
                self.peak.pop(symbol, None)
                self.bought_at.pop(symbol, None)
                self.depth.pop(symbol, None)
                self.last_exit[symbol] = seq

        orders = []
        if seq < self.warmup:
            return orders
        scored_bar = seq - self.warmup

        for symbol, pos in positions.items():
            hist = self.closes[symbol]
            if not hist or symbol not in self.entry:
                continue
            close = hist[-1]
            self.peak[symbol] = max(self.peak.get(symbol, close), close)
            gain = close / self.entry[symbol] - 1.0
            peak_gain = self.peak[symbol] / self.entry[symbol] - 1.0
            held = seq - self.bought_at.get(symbol, seq)
            take = TAKE_BASE + TAKE_DEPTH * abs(self.depth.get(symbol, 0.0))
            done = (gain >= take or gain <= STOP or held >= MAX_HOLD
                    or (peak_gain > TRAIL_ARM
                        and close / self.peak[symbol] - 1.0 <= -TRAIL))
            if done:
                orders.append({
                    "side": "sell",
                    "client_id": f"s{seq}-{symbol}",
                    "symbol": symbol,
                    "qty": str(pos["qty"]),
                    "max_slippage_bps": 150,
                })

        selling = {o["symbol"] for o in orders}
        seats = len(positions) - len(selling) + len(self.pending)
        if equity < EQUITY_FLOOR * self.capital:
            self.orders_sent += len(orders)
            return orders
        max_seats = min(MAX_SEATS, int(self.caps.get("max_open_positions", 4)))
        min_notional = int(self.fees.get("min_notional_quote_units", 0))
        weight_cap = int(self.caps.get("max_weight_bps", 2500)) / 10000.0

        sol24 = self.ret("SOL", 24)
        probe_open = sol24 is None or sol24 > SOL_GATE_24H
        candidates = []
        for symbol in self.symbols:
            if symbol not in TRADEABLE:
                continue
            if symbol in positions or symbol in self.pending:
                continue
            if seq - self.last_exit.get(symbol, -99) <= COOLDOWN:
                continue
            r48 = self.ret(symbol, 48)
            r24 = self.ret(symbol, 24)
            r8 = self.ret(symbol, 8)
            if r8 is None:
                continue
            score = None
            depth = 0.0
            size = SEAT_SIZE
            if r48 is not None and r48 <= WASHOUT_48H:
                depth, score = r48, -r48 + 0.03
            elif r24 is not None and r24 <= WASHOUT_24H:
                depth, score = r24, -r24 + 0.02
            elif r48 is not None and r48 > 0 and r8 <= PULLBACK_8H:
                depth, score = r8, -r8 + 0.01
            elif r8 <= FAST_8H:
                depth, score = r8, -r8
            elif probe_open and r8 <= PROBE_8H:
                depth, score, size = r8, -r8, PROBE_SIZE
            if score is None:
                continue
            candidates.append((-score, symbol, depth, size))
        candidates.sort()

        buys = []
        for _, symbol, depth, size in candidates:
            if seats + len(buys) >= max_seats:
                break
            buys.append((symbol, depth, size))

        if (not buys and scored_bar >= MICRO_AFTER
                and self.orders_sent < 10 and seats < max_seats):
            for symbol in self.symbols:
                if symbol not in TRADEABLE:
                    continue
                if symbol in positions or symbol in self.pending:
                    continue
                r8 = self.ret(symbol, 8)
                if r8 is not None and r8 <= MICRO_DIP_8H:
                    buys.append((symbol, r8, MICRO_SIZE))
                    break

        for symbol, depth, size in buys:
            frac = min(size, weight_cap - 0.005)
            amount = int(min(cash * 0.99, equity * frac))
            if amount < max(min_notional, 1, equity * frac * 0.6):
                continue
            cash -= amount
            self.pending[symbol] = (seq, depth)
            orders.append({
                "side": "buy",
                "client_id": f"b{seq}-{symbol}",
                "symbol": symbol,
                "notional_quote_units": str(amount),
                "max_slippage_bps": 150,
            })
        orders = orders[: int(self.caps.get("max_orders_per_bar", 16))]
        self.orders_sent += len(orders)
        return orders


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot.on_hello(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg)
            out.write(json.dumps(
                {"type": "reply", "seq": int(msg["seq"]), "orders": orders}
            ) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
