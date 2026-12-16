import unittest

from main import Bot, TRADEABLE

SYMBOLS = ["FARTCOIN", "JITOSOL", "POPCAT", "RAY", "SOL", "WETH", "WIF"]


def make_bot():
    bot = Bot()
    bot.on_hello({
        "symbols": [{"symbol": s} for s in SYMBOLS],
        "caps": {"max_open_positions": 10, "max_orders_per_bar": 16,
                 "max_weight_bps": 2500},
        "fees": {"min_notional_quote_units": "1000000"},
        "warmup_bars": 0,
        "capital": {"quote_units": "10000000000"},
    })
    return bot


def batch(bot, seq, closes, positions=None, cash=10000000000):
    return bot.on_batch({
        "seq": seq,
        "bars": [{"symbol": s, "c": str(closes[s])} for s in SYMBOLS],
        "account": {
            "cash_quote_units": str(cash),
            "equity_quote_units": "10000000000",
            "positions": positions or [],
        },
        "fills": [],
    })


class PolarHighBetaTest(unittest.TestCase):
    def test_washout_buys_high_beta_only(self):
        bot = make_bot()
        flat = {s: 100.0 for s in SYMBOLS}
        for seq in range(49):
            batch(bot, seq, flat)
        crashed = dict(flat)
        crashed["RAY"] = 90.0
        crashed["SOL"] = 90.0
        orders = batch(bot, 49, crashed)
        buys = [o for o in orders if o["side"] == "buy"]
        self.assertEqual([o["symbol"] for o in buys], ["RAY"])
        self.assertIn("notional_quote_units", buys[0])
        self.assertNotIn("qty", buys[0])

    def test_probe_shut_when_sol_falling(self):
        bot = make_bot()
        flat = {s: 100.0 for s in SYMBOLS}
        for seq in range(25):
            batch(bot, seq, flat)
        dipped = dict(flat)
        dipped["WIF"] = 98.4
        dipped["SOL"] = 97.0
        orders = batch(bot, 25, dipped)
        self.assertEqual([o for o in orders if o["side"] == "buy"], [])

    def test_probe_open_when_sol_calm(self):
        bot = make_bot()
        flat = {s: 100.0 for s in SYMBOLS}
        for seq in range(25):
            batch(bot, seq, flat)
        dipped = dict(flat)
        dipped["WIF"] = 98.4
        orders = batch(bot, 25, dipped)
        buys = [o for o in orders if o["side"] == "buy"]
        self.assertEqual([o["symbol"] for o in buys], ["WIF"])

    def test_tradeable_set(self):
        self.assertEqual(TRADEABLE, {"FARTCOIN", "POPCAT", "RAY", "WIF"})


if __name__ == "__main__":
    unittest.main()
