"""Sharing the money of one evening: the same limits for every way, worked out by hand where possible."""
from contextlib import redirect_stdout
from dataclasses import replace
from fractions import Fraction as F
import io
from statistics import correlation, stdev
import unittest

import adaptive_risk as risk
import allocation as al
import capital_second as second
import capital_use as use
import risk_rehearsal as rr

P = risk.revised("balanced", carry_close=True)


def room(shares, lots=(), equity=10000, cash=10000, policy=P):
    """shares = {name: (issuer, sector, [61 closes])}"""
    assets = {k: rr.Asset(k, i, g, None, None, "x") for k, (i, g, _) in shares.items()}
    bars = [{k: rr.Bar(k, *(F(c[t]),)*4, 10**8) for k, (_, _, c) in shares.items()} for t in range(61)]
    return dict(policy=policy, equity=F(equity), cash=F(cash), lots=tuple(lots), held=["held"]*len(lots), assets=assets, bars=bars, i=60, off=frozenset())


def signal(name, high=100, stop=95):
    return rr.Signal("k-"+name, name, None, F(high), F(high), F(stop), F(high*2), 5, 80, "mixed"), F(10**9)


def walk(pattern, scale=1):
    """61 closes with small moves after a pattern of +1, 0 and -1."""
    out = [F(100)]
    for t in range(60):
        out.append(out[-1]*(1+F(scale*pattern[t % len(pattern)], 200)))
    return out


FLAT = [F(100)]*61


class Hand(unittest.TestCase):
    def sizes(self, way, r, turn):
        return {s.security: q for s, _, q in al._fits(r, way(r, turn))}

    def test_the_first_in_the_alphabet_takes_all_and_equal_risk_shares(self):
        # One share risks 5.195 with costs. The room for all together is 200, so 38 shares, and one trade may risk 50: nine shares.
        r = room({k: (k, k, FLAT) for k in "abcdef"})
        turn = [signal(k) for k in "abcdef"]
        self.assertEqual(self.sizes(al.priority, r, turn), dict(a=9, b=9, c=9, d=9, e=2, f=0))
        self.assertEqual(self.sizes(al.equal_risk, r, turn), dict.fromkeys("abcdef", 6))       # 6 x 6 = 36. Seven each would be 42.

    def test_equal_risk_means_equal_dollars_and_not_equal_shares(self):
        r = room({k: (k, k, FLAT) for k in "abcdef"}, equity=100_000, cash=100_000)
        turn = [signal(k, stop=(95 if k < "d" else 90)) for k in "abcdef"]
        got = self.sizes(al.equal_risk, r, turn)
        risks = {s.security: got[s.security]*al._loss(P, s) for s, _ in turn}
        self.assertLess(max(risks.values())-min(risks.values()), al._loss(P, turn[-1][0]))
        self.assertGreater(got["a"], got["d"])

    def test_who_cannot_get_in_takes_nothing_from_the_others(self):
        lot = risk.Lot("held", "z", 1, F(100), F(99))
        r = room(dict(held=("held", "z", FLAT), a=("held", "z", FLAT), b=("b", "b", FLAT), c=("b", "b", FLAT)), [lot])
        turn = [signal(k) for k in "abc"]
        got = self.sizes(al.equal_risk, r, turn)
        self.assertEqual((got["a"], sorted((got["b"], got["c"]))), (0, [0, 9]))                 # a is held already, and b and c are one company.
        self.assertEqual(self.sizes(al.priority, r, turn), dict(a=0, b=9, c=0))

    def test_one_place_for_a_company_is_not_chosen_by_spelling_and_not_wasted(self):
        r = room(dict(b=("b", "b", FLAT), c=("b", "b", FLAT)))
        turn = [signal("b"), signal("c")]
        winner = min(turn, key=al._tie)[0].security
        for order in (turn, turn[::-1]):
            self.assertEqual({k for k, q in self.sizes(al.equal_risk, r, order).items() if q}, {winner})
        # The one that would win has a stop too close to pay its costs. The other must get the place.
        near = [signal(k, stop=(F(999, 10) if k == winner else 95)) for k in "bc"]
        other = "c" if winner == "b" else "b"
        self.assertEqual(self.sizes(al.equal_risk, r, near), {winner: 0, other: 9})

    def test_aware_takes_the_least_added_risk_first(self):
        up = walk([1, -1])
        r = room(dict(a=("a", "a", walk([1, -1], 2)), b=("b", "b", up), c=("c", "c", walk([1, 1, -1, -1])), held=("h", "h", up)), [risk.Lot("h", "h", 5, F(100), F(99))])
        turn = [signal(k) for k in "abc"]
        out = al.aware(r, turn)
        self.assertEqual([s.security for s, *_ in out], ["c", "b", "a"])                        # c moves apart from what is held, a moves twice as far with it.
        most = {s.security: n for s, _, n in out}
        self.assertEqual(most["c"], 9)
        past = {k: al.moves(r, k) for k in ("b", "c", "held")}
        whole = [500*x+900*y for x, y in zip(past["held"], past["c"])]
        self.assertEqual(most["b"], int(9*(1-correlation(past["b"], whole)/2)))

    def test_aware_without_anything_held_starts_with_the_calmest(self):
        r = room(dict(a=("a", "a", walk([1, -1], 3)), b=("b", "b", walk([1, -1])), c=("c", "c", walk([1, 1, -1, -1], 2))))
        out = al.aware(r, [signal(k) for k in "abc"])
        self.assertEqual((out[0][0].security, out[0][2]), ("b", 9))
        self.assertAlmostEqual(al._cov(al.moves(r, "a"), al.moves(r, "a")), stdev(al.moves(r, "a"))**2)

    def test_a_share_that_never_moved_gives_no_false_calm(self):
        r = room(dict(a=("a", "a", FLAT), held=("h", "h", walk([1, -1]))), [risk.Lot("h", "h", 5, F(100), F(99))])
        self.assertEqual(al.aware(r, [signal("a")])[0][2], 4)                                   # Without a correlation the size is halved, as in the risk rules.


class Whole(unittest.TestCase):
    def test_the_existing_order_is_the_frozen_account(self):
        for kind in al.KINDS:
            tape = al.crowd(1, kind, count=30)
            got, want = use.account(tape, P, allocate=al.priority), second.trades(tape, P)
            self.assertEqual((got["trades"], got["net"], got["use"]), want)
            self.assertGreater(len(want[0]), 10)

    def test_every_way_keeps_every_limit(self):
        """The frozen engine itself checks each size, in the order of that way."""
        seen, checked = set(), 0
        for name, way in al.WAYS.items():
            def watched(r, turn, way=way, name=name):
                nonlocal checked
                out = way(r, turn)
                book = risk.Budget(r["equity"], r["cash"], r["lots"])
                for s, volume, q in al._fits(r, out):
                    who = r["assets"][s.security]
                    setup = risk.Setup(s.key, who.issuer, who.sector, s.low, s.high, s.stop, volume, s.score, s.regime)
                    made, after = risk.reserve(P, book, setup, peak=r["equity"], ceiling=q)
                    self.assertEqual(made["shares"], q)
                    book, checked = after, checked+(q > 0)
                    seen.add(name)
                return out
            use.account(al.crowd(2, "one market", count=25), P, allocate=watched)
        self.assertEqual(seen, set(al.WAYS))
        self.assertGreater(checked, 80)

    def test_only_the_spelling_decides_the_existing_order(self):
        tape = al.crowd(3, "alone", count=40)
        turned = {a.security: f"S{11-int(a.security[1:]):02}" for a in tape.assets}
        name = lambda x: replace(x, security=turned[x.security])
        other = replace(tape, assets=tuple(map(name, tape.assets)), days=tuple(replace(d, bars=tuple(map(name, d.bars)), signals=tuple(map(name, d.signals))) for d in tape.days))
        same = {k: use.account(tape, P, allocate=w)["net"] == use.account(other, P, allocate=w)["net"] for k, w in al.WAYS.items()}
        self.assertEqual(same, {"existing order": False, "order by lot": True, "equal risk": True, "portfolio-aware": True})

    def test_no_way_knows_later_prices(self):
        tape = al.crowd(4, "sectors", count=20)
        for way in al.WAYS.values():
            seen = []
            def watched(r, turn, way=way):
                out = way(r, turn)
                later = [{k: replace(b, close=b.close*3, high=b.high*4) for k, b in d.items()} for d in r["bars"][r["i"]+1:]]
                self.assertEqual(way(dict(r, bars=r["bars"][:r["i"]+1]+later), turn), out)
                seen.append(1)
                return out
            use.account(tape, P, allocate=watched)
            self.assertGreater(len(seen), 5)

    def test_a_way_cannot_drop_a_setup_or_lift_a_limit(self):
        tape = al.crowd(5, "alone", count=10)
        with self.assertRaisesRegex(ValueError, "keeps every setup"):
            use.account(tape, P, allocate=lambda r, turn: al.priority(r, turn)[1:])
        greedy = use.account(tape, P, allocate=lambda r, turn: [(s, v, 10**6) for s, v in turn])
        self.assertEqual(greedy["trades"], use.account(tape, P)["trades"])

    def test_left_out_and_the_largest_fall(self):
        got = dict(navs=[F(100), F(110), F(99), F(120)], net=F(20), use=F(1, 2), trades={}, refused={"a": "shock", "b": "cash", "c": "cash"})
        m = al.measured(got, {"a": F(5), "b": F(-3), "d": F(100)})
        self.assertEqual((round(m["fall"], 6), m["left_won"], m["left_lost"], m["no_room"]), (1000, 5, 3, 3))

    def test_alone_is_the_trade_of_an_empty_account(self):
        tape, found = al.crowd(6, "alone", count=12), 0
        single = al.alone(tape, P)
        for i, d in enumerate(tape.days):
            for s in d.signals[:1]:
                only = replace(tape, days=tuple(replace(x, signals=(s,) if x is d else ()) for x in tape.days))
                self.assertEqual({k: v for k, (_, v) in second.trades(only, P)[0].items()}, {k: v for k, v in single.items() if k == s.key})
                found += s.key in single
        self.assertGreater(found, 4)

    def test_the_page(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(al.main(["--seeds", "2"]), 0)
        self.assertTrue(all(k in out.getvalue() for k in al.WAYS))


if __name__ == "__main__":
    unittest.main()
