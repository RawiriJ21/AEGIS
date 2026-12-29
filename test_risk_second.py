"""Thena's risk engine against a second calculation. Every size is found by trying each share count."""
from dataclasses import replace
from datetime import date
from fractions import Fraction as F
import random
import unittest

import adaptive_risk as risk
import risk_comparison as comparison
import risk_rehearsal as rr
import risk_second as second
import sessions


def plain(policy):
    return {k: getattr(policy, k) for k in ("caps", "method", "spread", "slippage", "commission", "minimum", "scale")}


class Sizes(unittest.TestCase):
    def test_the_hand_examples(self):
        setup = dict(issuer="I", sector="S", low=F(100), high=F(100), stop=F(95), volume=F(10**9), score=80, regime="rising", vol=100, corr=None)
        lot = lambda q, n, sector="T": dict(issuer=f"O{n}", sector=sector, q=q, mark=F(100), stop=F("99.9"), pending=False)
        cases = [(9, {}, {}, []), (10, {}, dict(stop=F(98)), []), (0, {}, dict(stop=F("99.5")), []), (8, dict(minimum=F(1)), {}, []), (3, {}, {}, [lot(7, 1, "S"), lot(7, 2, "S"), lot(8, 3, "S")]), (7, {}, {}, [lot(8, n, f"T{n}") for n in range(4)])]
        for want, costs, change, lots in cases:
            with self.subTest(want):
                policy, s = risk.preset("balanced", **costs), dict(setup, **change)
                cash = F(10000)-sum(x["q"]*100 for x in lots)
                self.assertEqual(second.shares(plain(policy), dict(equity=F(10000), cash=cash, lots=lots, paused=False), s, F(10000)), want)
                self.assertEqual(self.hers(policy, F(10000), cash, lots, s, F(10000), ())["shares"], want)

    def hers(self, policy, equity, cash, lots, s, peak, evidence):
        book = risk.Budget(equity, cash, tuple(risk.Lot(x["issuer"], x["sector"], x["q"], x["mark"], x["stop"], x["pending"]) for x in lots))
        return risk.reserve(policy, book, risk.Setup("k", s["issuer"], s["sector"], s["low"], s["high"], s["stop"], s["volume"], s["score"], s["regime"], s["vol"], s["corr"]), peak=peak, evidence=evidence)[0]

    def test_random_accounts_agree_to_the_share(self):
        r, sized = random.Random(26), 0
        for n in range(4000):
            profile = r.choice(tuple(second.LIMITS))
            caps = second.LIMITS[profile] if r.random() < 0.7 else tuple(r.randint(x//3, x) for x in second.LIMITS[profile])
            policy = risk.Policy(profile, r.choice(risk.METHODS), caps, r.choice((1, 4, 30)), r.choice((0, 3, 20)), r.choice((0, 0, 5, 20)), F(r.choice(("0", "0", "0.35", "1", "5"))), r.choice((F(1), F(1, 2))))
            equity, lots = F(r.choice((1000, 2500, 5000, 10000)))*F(r.randint(90, 110), 100), []
            for i in range(r.randint(0, 3)):
                mark = F(r.randint(500, 30000), 100)
                if q := int(equity*F(r.randint(1, 5), 100)//mark):
                    lots.append(dict(issuer=f"{r.choice('AB')}{i}", sector=r.choice("XYZ"), q=q, mark=mark, stop=mark*F(r.randint(97, 99), 100), pending=r.random() < 0.5))
            high = F(r.randint(300, 20000), 100)
            low = high*F(r.randint(970, 1000), 1000)
            s = dict(issuer=r.choice(("A0", "B1", "C", "D")), sector=r.choice("XYZ"), low=low, high=high, stop=low*F(r.randint(890, 995), 1000), volume=F(r.choice((3*10**5, 10**6, 10**9))), score=r.choice((40, 80, 100)),
                     regime=r.choice(("rising", "mixed", "falling")), vol=r.choice((None, 0, 100, 350)), corr=r.choice((None, -5000, 0, 3000, 10000)))
            cash, peak, evidence = equity*F(r.randint(20, 100), 100), equity*F(r.randint(100, 112), 100), tuple(F(r.randint(-300, 300)) for _ in range(r.choice((0, 7, 8, 20, 21, 30))))
            want = second.shares(plain(policy), dict(equity=equity, cash=cash, lots=lots, paused=False), s, peak, evidence)
            with self.subTest(n):
                self.assertEqual(self.hers(policy, equity, cash, lots, s, peak, evidence)["shares"], want)
            sized += want > 0
        self.assertGreater(sized, 500)


class Pauses(unittest.TestCase):
    def test_random_values_and_exact_limits(self):
        days = [d for d in sessions.DAYS if date(2023, 12, 1) <= d <= date(2025, 6, 30)]
        for seed in range(60):
            r = random.Random(seed)
            policy, start, value = risk.preset(r.choice(tuple(second.LIMITS))), r.randrange(len(days)-30), F(10000)
            hers, mine = risk.Circuit.start(value), second.Pauses(policy.caps, value)
            for day in days[start:start+30]:
                hit, last = False, mine.closes[-1][1] if mine.closes else F(10000)
                for phase in ("open", "close"):
                    value = last*(1-F(policy.caps[4], 10000)) if r.random() < 0.05 else value*F(r.randint(9890, 10115), 10000)
                    hers, now = hers.mark(policy, day, phase, value), mine.look(day, value)
                    hit |= now
                    self.assertEqual(hers.reasons(), (("drawdown",) if mine.locked else ())+(("daily",) if hit else ())+(("weekly",) if second.monday(day) in mine.weeks else ()), (seed, day, phase))
                mine.closes.append((day, value))

    def test_a_weekly_pause_outlives_a_recovery_in_that_week_only(self):
        policy, c = risk.preset("balanced"), risk.Circuit.start(10000)
        for day, value, weekly in ((date(2025, 1, 21), 9600, True), (date(2025, 1, 22), 9990, True), (date(2025, 1, 24 - 1), 9990, True), (date(2025, 1, 24), 9990, True), (date(2025, 1, 27), 9990, False)):
            for phase in ("open", "close"):                  # Monday the 20th was a holiday.
                c = c.mark(policy, day, phase, value)
            self.assertEqual("weekly" in c.reasons(), weekly, day)


class Accounts(unittest.TestCase):
    def test_whole_accounts_agree_to_the_cent(self):
        fills = paused = 0
        for seed in range(8):
            rough = seed % 2
            tape = second.market(seed, 40, **dict(drift=(-0.02, 0.01)[seed//2 % 2], wild=0.03, own=0.03, gap=0.3, rate=0.9) if rough else dict(drift=(-0.003, 0.003)[seed//2 % 2], gap=0.08))
            for method in ("fixed", "volatility", "adaptive") if rough else ("drawdown", "evidence", "adaptive"):
                policy, capital, costs = risk.preset(tuple(second.LIMITS)[seed//2 % 4], method, minimum=F(seed % 3 == 0)), (40000, 10000, 5000)[seed % 3], 1+seed//4
                with self.subTest(seed=seed, method=method):
                    hers, (days, sizes) = rr.replay(tape, policy, capital, costs), second.account(tape, plain(policy), capital, costs)
                    self.assertEqual({d["day"]: (d["nav"], d["cash"], tuple(k in d["pauses"] for k in ("daily", "weekly", "drawdown"))) for d in hers["days"]}, days)
                    self.assertEqual({k: (d["plan"]["shares"], d["quantity"]) for k, d in hers["decisions"].items()}, sizes)
                fills, paused = fills+sum(q > 0 for _, q in sizes.values()), paused+sum(any(x[2]) for x in days.values())
        self.assertGreater(min(fills, paused), 20)

    def test_money_from_a_sale_waits_until_the_next_opening(self):
        """Here cash is short, so using it one evening early would buy more."""
        tape, policy = second.market(102, 40, drift=0.01, wild=0.03, own=0.03, gap=0.3, rate=0.9), risk.preset("aggressive", "fixed")
        self.assertEqual({k: (d["plan"]["shares"], d["quantity"]) for k, d in rr.replay(tape, policy)["decisions"].items()}, second.account(tape, plain(policy), 10000, 1)[1])

    def test_another_future_changes_nothing_before_it(self):
        tape = second.market(3, 30)
        up = lambda b: replace(b, **{k: getattr(b, k)*F(101, 100) for k in ("opening", "high", "low", "close")})
        other = replace(tape, days=tape.days[:75]+tuple(replace(d, bars=tuple(map(up, d.bars)), signals=()) for d in tape.days[75:]))
        for method in risk.METHODS:
            a, b = (rr.replay(t, risk.preset("dynamic", method))["days"][:15] for t in (tape, other))
            self.assertEqual(a, b, method)

    def test_the_receipt_covers_each_decision_on_its_day(self):
        """Two scores that lead to the same trades. Only the saved decision differs, and the receipt of that evening must show it."""
        tape = rr.demo()
        i = next(i for i, d in enumerate(tape.days) if d.signals)
        other = risk.preset("dynamic", "fixed")
        real = risk.reserve
        a = rr.replay(tape, other)["days"][i-60]["receipt"]
        try:
            risk.reserve = lambda *args, **more: (lambda x: (dict(x[0], reasons=(*x[0]["reasons"], "changed")), x[1]))(real(*args, **more))
            b = rr.replay(tape, other)["days"][i-60]["receipt"]
        finally:
            risk.reserve = real
        self.assertNotEqual(a, b)


class Diagnostics(unittest.TestCase):
    def test_equal_exposure_and_time_under_water_by_hand(self):
        self.assertEqual(comparison.matched(dict(mean_exposure=F(4, 10), daily_returns=[F(1, 100), F(3, 100)]), dict(mean_exposure=F(1, 10), daily_returns=[F(1, 100)])), dict(exposure=F(1, 10), base_daily=F(1, 200), other_daily=F(1, 100)))
        day = lambda n, nav: dict(day=date(2025, 1, n), nav=F(nav), exposure=F(0), largest=F(0), fees=F(0), turnover=F(0), pauses=())
        found = comparison.metrics(dict(capital=100, days=[day(2, 90), day(3, 95), day(6, 101), day(7, 100)], outcomes={}, decisions={}))
        self.assertEqual((found["longest_underwater"], found["unrecovered"], found["drawdown"], found["trough"]), (2, 1, F(1, 10), date(2025, 1, 2)))


if __name__ == "__main__":
    unittest.main()
