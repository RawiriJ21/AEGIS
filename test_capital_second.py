"""The corrected risk rules and the single account against a second calculation. Generated data only."""
from dataclasses import replace
from fractions import Fraction as F
import random
import unittest

import adaptive_risk as risk
import capital_audit as audit
import capital_engine as engine
from capital_scan import generated, scan
from capital_second import plain, smaller, split, trades
import risk_comparison as comparison
import risk_rehearsal as rr
import risk_second as second

P = risk.revised("balanced", carry_close=True)


class CorrectedRules(unittest.TestCase):
    def test_random_sizes_agree_to_the_share(self):
        r, sized, same = random.Random(106), 0, 0
        for n in range(2500):
            p = risk.revised(r.choice(tuple(second.LIMITS)), r.choice(risk.METHODS), spread=r.choice((1, 4, 30)), slippage=r.choice((0, 3, 20)), commission=r.choice((0, 0, 5, 20)), minimum=F(r.choice(("0", "0", "0.35", "1", "5"))), scale=r.choice((F(1), F(1, 2))))
            equity, lots = F(r.choice((1000, 2500, 5000, 10000)))*F(r.randint(90, 110), 100), []
            for i in range(r.randint(0, 3)):
                mark = F(r.randint(500, 30000), 100)
                if q := int(equity*F(r.randint(1, 17), 100)//mark):            # Up to 17%, so holdings above the 10% limit occur.
                    lots.append(dict(issuer=r.choice(("Alpha", "ＡLPHA", "Gamma  Co", f"n{i}")), sector=r.choice(("Tech", "TECH", "Bank", "energy")), q=q, mark=mark, stop=mark*F(99, 100), pending=r.random() < 0.5))
            high = F(r.randint(300, 20000), 100)
            low = high*F(r.randint(970, 1000), 1000)
            s = dict(issuer=r.choice(("alpha", "Delta", "gamma co")), sector=r.choice(("tech", "Bank", "Energy")), low=low, high=high, stop=low*F(r.randint(890, 995), 1000), volume=F(r.choice((3*10**5, 10**9))), score=r.choice((40, 80, 100)),
                     regime=r.choice(("rising", "mixed", "falling")), vol=r.choice((None, 0, 100, 350)), corr=r.choice((None, -5000, 0, 3000, 10000)))
            past = tuple(F(r.choice((-300, -1, 0, 1, 50, 300))) for _ in range(r.choice((0, 7, 8, 20, 21, 30, 60))))
            cash, peak = equity*F(r.randint(20, 100), 100), equity*F(r.randint(100, 112), 100)
            want = second.shares(plain(p), dict(equity=equity, cash=cash, lots=lots, paused=False), s, peak, past)
            book = risk.Budget(equity, cash, tuple(risk.Lot(x["issuer"], x["sector"], x["q"], x["mark"], x["stop"], x["pending"]) for x in lots))
            got = risk.reserve(p, book, risk.Setup("k", s["issuer"], s["sector"], low, high, s["stop"], s["volume"], s["score"], s["regime"], s["vol"], s["corr"]), peak=peak, evidence=past)[0]
            with self.subTest(n):
                self.assertEqual(got["shares"], want)
            sized, same = sized+(want > 0), same+("issuer already held" in got["reasons"])
        self.assertGreater(min(sized, same), 200)

    def test_the_record_brake_is_a_switch(self):
        r, strict = random.Random(20), 0
        for _ in range(3000):
            past = tuple(F(r.choice((-300, -20, -1, 0, 1, 20, 300))) for _ in range(r.randint(0, 45)))
            self.assertEqual(second.record(dict(v2=True), past), risk.evidence_brake(past), past)
            strict += risk.evidence_brake(past) == F(1, 4) and sum(past[-20:]) > 0
        self.assertGreater(strict, 20)                       # Still held back although the last 20 days add up to a profit.

    def test_accounts_with_both_exit_orders_and_carried_pauses(self):
        orders = pauses = fridays = 0
        for seed in range(8):
            tape = second.market(seed, 40, wild=0.015, own=0.03, both=True)
            tape = replace(tape, days=tuple(replace(d, bars=tuple(replace(b, high=b.high*F(102, 100), low=b.low*F(98, 100)) for b in d.bars), signals=tuple(replace(s, stop=s.low*F(992, 1000), target=s.high*F(1008, 1000)) for s in d.signals)) for d in tape.days))
            for method, end, carry in (("fixed", "stop", True), ("evidence", "target", True), ("fixed", "target", False)):
                p = risk.Revised("aggressive", method, risk.CAPS["aggressive"][:4]+(20, 60, 1500, 1200), ambiguity=end, carry_close=carry)
                costs = 1+seed % 2
                hers, (days, sizes) = rr.replay(tape, p, 10000, costs), second.account(tape, plain(p), 10000, costs)
                with self.subTest(seed=seed, method=method):
                    self.assertEqual({d["day"]: (d["nav"], d["cash"], tuple(k in d["pauses"] for k in ("daily", "weekly", "drawdown"))) for d in hers["days"]}, days)
                    self.assertEqual({k: (d["plan"]["shares"], d["quantity"]) for k, d in hers["decisions"].items()}, sizes)
                orders += sum(o["reason"].startswith("ambiguous") for o in hers["outcomes"].values())
                for a, b in zip(hers["days"], hers["days"][1:]):
                    if carry and a["close_hits"]:
                        self.assertFalse(b["fills"])
                        pauses, fridays = pauses+1, fridays+(second.monday(a["day"]) != second.monday(b["day"]))
        self.assertGreater(min(orders, pauses, fridays), 2, (orders, pauses, fridays))


class SingleAccount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tapes = {m: tuple(scan(generated(40, settle=True, market=m), 40, settle=True, relax_volume=x).tape for x in (True, False)) for m in ("neutral", "down")}

    def test_the_account_and_every_trade_from_the_bars(self):
        for market, (_, tape) in self.tapes.items():
            for profile in second.LIMITS:
                for end, costs in (("stop", 2), ("target", 1)):
                    p = risk.revised(profile, ambiguity=end, carry_close=True)
                    hers, (days, sizes) = rr.replay(tape, p, 10000, costs), second.account(tape, plain(p), 10000, costs)
                    with self.subTest(market=market, profile=profile):
                        self.assertEqual({d["day"]: (d["nav"], d["cash"]) for d in hers["days"]}, {d: x[:2] for d, x in days.items()})
                        self.assertEqual({k: (d["plan"]["shares"], d["quantity"]) for k, d in hers["decisions"].items()}, sizes)
                        mine, net, used = trades(tape, p, costs)
                        self.assertEqual({k: (o["shares"], o["net"]) for k, o in hers["outcomes"].items()}, mine)
                        self.assertEqual((sum(x for _, x in mine.values()), used), (net, comparison.metrics(hers)["mean_exposure"]))

    def test_what_the_volume_filter_avoided_missed_and_replaced(self):
        for market, tapes in self.tapes.items():
            for costs in (1, 2):
                before, after = (trades(t, P, costs) for t in tapes)
                hers = audit.contrast(*(rr.replay(t, P, 10000, costs) for t in tapes))
                want = split(before[0], after[0])
                self.assertEqual({k: hers[k] for k in want}, want)
                self.assertEqual((hers["delta"], want["avoided"]-want["missed"]+want["added"]), (after[1]-before[1],)*2)
        self.assertNotEqual(want["missed"], 0)

    def test_trading_smaller_uses_as_much_money_as_the_rule(self):
        tape = self.tapes["neutral"][0]
        half = trades(tape, replace(P, scale=F(1, 2)))
        self.assertEqual(smaller(tape, P, half[2]), half[1])
        self.assertEqual(smaller(tape, P, F(0)), 0)

    def test_all_open_reservations_fit_every_limit_together(self):
        """Each proposal of one evening again, in order, with the earlier ones already in the account."""
        found = 0
        for days in range(1, 41, 3):
            b = engine.decision(scan(generated(days), days), P)
            offers = [r for r in b["rows"] if r.get("shares")]
            lots = [dict(q=r["shares"], high=r["high"], stop=r["stop"]) for r in offers]
            free = b["cash"]-sum(x["q"]*x["high"]+second.leg(plain(P), x["q"]*x["high"])+second.leg(plain(P), x["q"]*x["stop"]) for x in lots)-sum(second.leg(plain(P), h["shares"]*h["stop"]) for h in b["positions"])
            self.assertEqual(b["if_all_fill"]["free_cash"], free, days)
            self.assertGreaterEqual(free, 0)
            for key, cap in (("risk", 200), ("gross", 10000), ("shock", 800)):
                self.assertLessEqual(b["if_all_fill"][key], b["nav"]*F(cap, 10000), (days, key))
            found += len(offers)
        self.assertGreater(found, 5)

    def test_one_bad_high_or_low_never_becomes_an_exit(self):
        """A low of one cent sold the held share at its stop. A high of three times the price would sell it at its target."""
        for column, value in ((2, lambda x: 3*x), (3, lambda x: 1)):
            prices = generated(6)
            prices["AMD"][-1][column] = value(prices["AMD"][-1][column])
            with self.assertRaisesRegex(ValueError, "Unresolved large move for AMD"):
                scan(prices, 6)

    def test_a_low_just_inside_the_limit_still_counts(self):
        prices = generated(6)
        prices["AMD"][-1][3] = 3*prices["AMD"][-2][4]//4+1
        self.assertEqual([r["reason"] for r in engine.decision(scan(prices, 6), P)["ledger"]], ["stop"])

    def test_the_first_rules_are_refused_with_a_reason(self):
        with self.assertRaisesRegex(ValueError, "revised"):
            engine.decision(scan(generated(1), 1), risk.preset("balanced"))


if __name__ == "__main__":
    unittest.main()
