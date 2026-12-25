"""Hand examples for the comparison with peers. Generated data only."""
import json
from pathlib import Path
import random
import unittest

import confidence
import peer_evidence as peer
from scripts import peer_assessment as study


def row(day, share, score, result, *, taken=None, side="long", sector="Tech"):
    return dict(day=day, share=share, score=score, result=result, taken=score > 0 if taken is None else taken, side=side, sector=sector)


def many(edge=0.0, shares=60, days=200, each=6, seed=4, **more):
    rng, out = random.Random(seed), []
    for d in range(days):
        for s in rng.sample(range(shares), each):
            score = rng.gauss(0, 1)
            out.append(row(d, f"S{s:02}", score, rng.gauss(0, 100)+edge*(score > 0), **more))
    return out


class Peers(unittest.TestCase):
    def test_pairs_by_hand(self):
        rows = [row(0, "A", 3, 50), row(0, "B", 2, 10), row(0, "C", 1, 10), row(0, "D", 9, -500, sector="Oil"), row(0, "E", 9, -500, side="short"), row(1, "A", 1, 5), row(1, "B", 1, 9)]
        found = peer.rate(rows)
        # Day 0: A beats B, A beats C, B equals C. Oil and the short have no peer. Day 1 has equal scores.
        self.assertEqual(sorted((d, who, v) for d, who, v, _ in found), [(0, ("A", "B"), 1), (0, ("A", "C"), 1), (0, ("B", "C"), 0.5)])
        self.assertAlmostEqual(sum(w for *_, w in found), 1)
        self.assertAlmostEqual(peer.estimate(found, 20)["value"], 2.5/3)

    def test_taken_against_skipped_by_hand(self):
        rows = [row(0, "A", 1, 60), row(0, "B", 1, 20), row(0, "C", -1, 10), row(0, "D", -1, 30), row(0, "E", 1, 7, sector="Oil"), row(0, "F", -1, 1, sector="Oil"), row(0, "G", 1, 999, sector="Bank")]
        # Tech: skipped average 20, so +40 and 0. Oil +6. Three trades taken: 46 / 3. The bank had nothing skipped.
        found = peer.gain(rows)
        self.assertAlmostEqual(sum(v*w for *_, v, w in found), 46/3)
        self.assertAlmostEqual(sum(w for *_, w in found), 1)

    def test_what_lifts_the_whole_group_cancels(self):
        rows = many()
        lifted = [dict(r, result=r["result"]+1000*(r["day"] % 7)) for r in rows]
        for measure in (peer.rate, peer.gain):
            a, b = (peer.estimate(measure(x), 20) for x in (rows, lifted))
            for k in ("value", "low", "high"):
                self.assertAlmostEqual(a[k], b[k], 6)

    def test_each_day_counts_once(self):
        busy = [row(0, f"S{n}", n, n) for n in range(10)]
        quiet = [row(1, "A", 2, 1), row(1, "B", 1, 5)]
        self.assertAlmostEqual(peer.estimate(peer.rate(busy+quiet), 20)["value"], 0.5)

    def test_real_skill_is_seen_and_none_is_not(self):
        self.assertGreater(peer.estimate(peer.gain(many(60)), 20)["low"], 0)
        self.assertGreater(peer.estimate(peer.rate(many(60)), 20)["low"], 0.5)
        e = peer.estimate(peer.gain(many()), 20)
        self.assertLess(e["low"], 0 < e["high"])

    def test_one_good_share_widens_the_range(self):
        """The same average edge, once spread over all shares and once from six of them only."""
        rng, rows = random.Random(8), many(days=300)
        lucky = [dict(r, taken=int(r["share"][1:]) < 6 or rng.random() < 0.3, result=r["result"]+200*(int(r["share"][1:]) < 6)) for r in rows]
        even = [dict(r, share=f"S{rng.randrange(10**9)}") for r in lucky]
        width = lambda x: (lambda e: e["high"]-e["low"])(peer.estimate(peer.gain(x), 20))
        self.assertGreater(width(lucky), 1.5*width(even))

    def test_the_range_against_a_slow_second_calculation(self):
        """Every comparison against every other: related when they share a block, a share, or both."""
        items = peer.gain(many(30, days=170, each=4))
        n, weight = len({d for d, *_ in items}), {}
        mean = sum(v*w for *_, v, w in items)/n
        for _, who, _, w in items:
            for s in who:
                weight[s] = weight.get(s, 0)+w/n
        z = [(d//20, set(who), (v-mean)*w/n) for d, who, v, w in items]
        share = within = 0.0
        for b, who, x in z:
            for c, other, y in z:
                both = who & other
                if both:
                    part = x*y*(sum(1/(1-weight[s])**2 for s in both)-(who == other))
                    share += part
                    within += part*(b == c)
        days = {b: len({d for d, *_ in items if d//20 == b}) for b in {b for b, *_ in z}}
        time = (len(days)-1)/len(days)*sum((sum(x for b, _, x in z if b == k)*n/(n-m))**2 for k, m in days.items())
        e = peer.estimate(items, 20)
        self.assertAlmostEqual(e["high"]-mean, confidence.quantile(len(days)-1)*max(time, share, time+share-within)**0.5, 9)
        self.assertGreater(share, 0)

    def test_a_pair_is_not_counted_twice(self):
        one = dict.fromkeys("AB", 1)
        self.assertEqual(peer._spread({("A", "B"): 3.0}, one), 9)
        self.assertEqual(peer._spread({("A", "B"): 3.0, ("A", "C"): 1.0}, dict(one, C=1)), 16+9+1-9-1)
        self.assertEqual(peer._spread({("A", "B"): 3.0}, dict(A=2, B=1)), 36)

    def test_too_little_is_withheld(self):
        cases = [(many(days=140), "Fewer than 8 blocks"), (many(shares=49), "Fewer than 50 different shares"), ([row(d, f"S{d}", 1, 1) for d in range(200)], "Nothing to compare"),
                 ([row(d, s, n, d) for d in range(200) for n, s in enumerate(("A", f"S{d % 80}"))], "One share is in too many")]
        for rows, why in cases:
            with self.subTest(why):
                e = peer.estimate(peer.rate(rows), 20)
                self.assertIsNone(e["low"])
                self.assertIn(why, e["withheld"])
        with self.assertRaisesRegex(ValueError, "twice"):
            peer.rate([row(0, "A", 1, 1), row(0, "A", 2, 1)])

    def test_unknown_results_can_only_widen(self):
        rows = many(60)
        whole = peer.report(rows, 1)
        self.assertEqual(whole["says"], "Higher scores did better than their peers")
        few = peer.report([dict(r, result=None) if i % 40 == 0 else r for i, r in enumerate(rows)], 1)
        self.assertLess(few["rate"]["low"], whole["rate"]["low"])
        self.assertGreater(few["rate"]["high"], whole["rate"]["high"])
        self.assertIn("unknown", few["gain"]["withheld"])
        self.assertEqual(few["pairs"], whole["pairs"])
        two = [row(0, "A", 2, None), row(0, "B", 1, None), row(0, "C", 0, 5), row(0, "D", -1, 1)]
        self.assertEqual([sum(v*w for *_, v, w in peer.rate(two, end)) for end in (0, 1)], [1/6, 1])      # Only C against D is known.
        self.assertEqual(peer.report([dict(r, result=None) if i % 3 == 0 else r for i, r in enumerate(rows)], 1)["says"], "No sign that a higher score does better")
        self.assertIn("No answer", peer.report(many(shares=20), 1)["says"])
        self.assertEqual(peer.report(rows, 10)["block"], 80)
        for hold in (0, 261, 1.0):
            with self.assertRaises(ValueError):
                peer.report(rows, hold)
        with self.assertRaises(ValueError):
            peer.report([dict(rows[0], taken=1)], 1)

    def test_nothing_changes_with_order_or_names(self):
        rows = many(20)
        other = [dict(r, share="Z"+r["share"][::-1]) for r in rows]
        random.Random(1).shuffle(other)
        for measure in (peer.rate, peer.gain):
            a, b = peer.estimate(measure(rows), 20), peer.estimate(measure(other), 20)
            self.assertAlmostEqual(a["low"], b["low"], 9)
            self.assertAlmostEqual(a["high"], b["high"], 9)

    def test_the_registered_cases(self):
        every = study.cases()
        self.assertEqual((len(every), len({n for n, _ in every})), (54+28+12+10, 104))
        self.assertEqual((study.SEED, study.RUNS, study.FALSE, study.COVER), (20261229, 5000, 0.035, (0.93, 0.97)))
        self.assertEqual({c["part"] for _, c in every}, set(range(1, 8)))
        c = dict(every[0][1])
        for false, cover, want in ((0.035, 0.93, "PASS"), (0.036, 0.95, "FAIL"), (0.02, 0.929, "FAIL"), (0.01, 0.98, "SAFE")):
            self.assertEqual(study.verdict(c, dict(shown=500, false=false, cover=cover)), want)
        self.assertEqual(study.verdict(c, dict(shown=499, false=0, cover=1)), "WITHHELD")

    def test_the_registered_result_is_complete_and_stands(self):
        docs = [json.loads((Path(__file__).parent/f"results/peer-{n}.json").read_text()) for n in range(1, 8)]
        self.assertEqual([(d["seed"], d["runs"], d["part"]) for d in docs], [(20261229, 5000, n) for n in range(1, 8)])
        found, count = {k: v for d in docs for k, v in d["results"].items()}, {}
        self.assertEqual(set(found), {n for n, _ in study.cases()})
        for name, c in study.cases():
            for measure, row in found[name].items():
                self.assertEqual((row["verdict"], row["shown"]+row["withheld"]), (study.verdict(c, row), 5000))
                count[row["verdict"]] = count.get(row["verdict"], 0)+1
        self.assertEqual(count, dict(PASS=86, SAFE=78, SHOWN=34))
        with self.assertRaisesRegex(SystemExit, "never replaced"):
            study.main(["--part", "1", "--save", str(Path(__file__).parent/"results/peer-1.json")])

    def test_the_generated_market_has_no_skill_unless_planted(self):
        base = dict(study.PLAIN, sessions=400, length=1, counts=(20,), sectors=2, shares=200)
        for skill in (0, 50):
            values = [peer.estimate(peer.gain(study.world(random.Random(s), dict(base, skill=skill))), 20)["value"] for s in range(6)]
            self.assertAlmostEqual(sum(values)/6, skill, delta=4)
        for more in (dict(sides=True), dict(tails=True), dict(wild=True), dict(hold=5), dict(wrong=0.3)):
            rows = study.world(random.Random(3), dict(base, **more))
            self.assertTrue(all(set(r) == {"day", "side", "sector", "share", "score", "taken", "result"} for r in rows))
        self.assertEqual({r["side"] for r in study.world(random.Random(3), dict(base, sides=True))}, {"long", "short"})


if __name__ == "__main__":
    unittest.main()
