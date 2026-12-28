"""T93. The prospective breakout journal, with invented prices. No network and no private folder."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date, timedelta
from functools import lru_cache
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import breakout_journal as bj
import breakout_lab as lab
import breakout_v2 as b2
from plain_log import digest_of
from sessions import BUFFER, DAYS, close
import snapshots

FIRST = date(2027, 5, 4)
AT = DAYS.index(FIRST)


@lru_cache(None)
def year():
    text = io.StringIO()
    with redirect_stdout(text):
        events, doc = bj.demo(sessions=300, shares=24)
    return events, doc, text.getvalue()


class Year(unittest.TestCase):
    def test_every_evening_knew_only_its_past(self):
        """Each evening was worked out with the prices until then. With all prices of the year the engine finds the same signals and takes the same ones."""
        events, _, _ = year()
        seen = bj.Seen(events)
        eligible = {(s["share"], bj.WARM+n) for n, e in enumerate(seen.evenings) for s in e["signals"] if s["what"] == "eligible"}
        self.assertGreater(len(eligible), 12)
        self.assertEqual(eligible, {(seen.names[n], t["signal"]) for n, t in seen.trades(b2.V2)})
        for k in seen.names:
            found = {i: s for i, s in b2.signals(seen.bars[k], 252).items() if i >= bj.WARM}
            self.assertEqual({i: (s[0], s[1]) for i, s in found.items()}, {bj.WARM+n: (1 if s["side"] == "long" else -1, s["level"]) for n, e in enumerate(seen.evenings) for s in e["signals"] if s["share"] == k})

    def test_other_prices_tomorrow_change_nothing_today(self):
        events, _, _ = year()
        n = next(n for n in range(60, 300) if any(s["what"] == "eligible" for s in events[n]["signals"]))
        one, other = deepcopy(events[:n+2]), deepcopy(events[:n+2])
        for k, b in other[-1]["bars"].items():
            other[-1]["bars"][k] = [x*2 for x in b]
        for x in (one, other):
            self.assertEqual(bj.Seen(x).signals()[bj.WARM+n-1], events[n]["signals"])

    def test_a_signal_says_why_nothing_follows(self):
        events, doc, _ = year()
        self.assertLessEqual({"eligible", "falling market", "position open", "short, off"}, set(doc["signals"]))
        for e in events[1:]:
            for s in e["signals"]:
                if s["what"] == "falling market":
                    self.assertEqual((e["state"], s["side"]), ("falling", "long"))
                if s["what"] == "eligible":
                    self.assertIn(e["state"], ("rising", "mixed"))
                self.assertEqual(s["what"] == "short, off", s["side"] == "short")
                self.assertAlmostEqual(s["stop_below_entry_bp"], 60000*s["calm"]/s["close"], delta=1)

    def test_the_accounts_are_those_of_the_lab(self):
        events, doc, _ = year()
        seen = bj.Seen(events)
        for name, rule in (("v2", b2.V2), ("all", b2.variants()["longs in any market"])):
            series = [seen.bars[k] for k in seen.names]
            done = [(n, t) for n, b in enumerate(series) for t in b2.replay(b, seen.usable, rule) if t["status"] == "trade"]
            path, _ = lab.account(series, done, len(seen.usable))
            self.assertEqual((doc["accounts"][name]["value"], doc["accounts"][name]["trades"]), (path[-1], len(done)))
        self.assertEqual(doc["accounts"]["v2"]["results"]["falling"]["trades"], 0)
        self.assertGreater(doc["rule"]["turned_away"]["trades"], 0)
        self.assertEqual(doc["rule"]["turned_away"], doc["accounts"]["all"]["results"]["falling"])
        whole = {name: {(n, t["entry"]): t["net_bp"] for n, t in seen.trades(rule) if t["status"] == "trade" and t["entry"]+120 <= len(seen.usable)} for name, rule in bj.RULES.items()}
        room = [v for k, v in whole["v2"].items() if k not in whole["all"]]
        self.assertLess(len(room), len(whole["v2"]))
        self.assertEqual(doc["rule"]["only_because_of_it"], bj.sides(room))
        self.assertAlmostEqual(doc["rule"]["account_difference"], doc["accounts"]["v2"]["value"]-doc["accounts"]["all"]["value"])

    def test_only_a_trade_with_its_whole_time_counts(self):
        """One entry with exactly 120 sessions until the last price, and one a session later."""
        events, _, _ = year()
        seen = bj.Seen(events)
        entries = [t["entry"] for _, t in seen.trades(b2.V2) if t["status"] == "trade"]
        entry = sorted(entries)[len(entries)//2]
        for days, counted in ((entry+120, 1), (entry+119, 0)):
            doc = bj.report(events[:1+days-bj.WARM])["accounts"]["v2"]
            self.assertEqual(sum(r["trades"] for r in doc["results"].values()), sum(e < entry+counted for e in entries))
            self.assertEqual(doc["too_young"], doc["trades"]-sum(r["trades"] for r in doc["results"].values()))

    def test_a_signal_changed_afterwards_is_noticed(self):
        events = deepcopy(year()[0])
        e = next(e for e in events[1:] if e["signals"])
        e["signals"][0]["what"] = "eligible" if e["signals"][0]["what"] != "eligible" else "falling market"
        with self.assertRaisesRegex(ValueError, f"saved on {e['day']} do not follow"):
            bj.report(events)
        events = deepcopy(year()[0][:5])
        events[3]["state"] = "falling" if events[3]["state"] != "falling" else "rising"
        with self.assertRaisesRegex(ValueError, "do not follow"):
            bj.report(events)

    def test_the_demo_says_what_it_is(self):
        self.assertIn("NOT SWITCHED ON", year()[2])
        self.assertIn("losses avoided", year()[2])

    def test_both_sides_by_hand(self):
        self.assertEqual(bj.sides(iter([100, -30, 0, -20, 7])), dict(trades=5, losses_bp=50, profits_bp=107))


class Evening(unittest.TestCase):
    """Four shares that rise a little each day, so that every close is a new high."""
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()/"AEGIS"
        self.now = close(FIRST)-timedelta(hours=1)
        self.j = bj.Journal(self.root, lambda: self.now)

    def bar(self, n, up=0):
        c = 500_000+300*n+up
        return c-100, c+100, c-1500, c

    def warm(self, n=bj.WARM):
        return {k: [self.bar(i) for i in range(n)] for k in "ABCD"}

    def begin(self, first=FIRST, bars=None, market=None, **more):
        return self.j.begin(first, bars or self.warm(), market or [1000+i for i in range(bj.WARM)], "invented", **more)

    def tonight(self, n, how="evening", bars=None, wait=timedelta(minutes=5), read=None, market=0, **more):
        day = DAYS[AT+n]
        self.now = close(day)+BUFFER+wait
        full = {**{k: self.bar(bj.WARM+n) for k in "ABCD"}, **(bars or {})}
        return getattr(self.j, how)(day, full, 1000+bj.WARM+n if market == 0 else market, "invented", read or self.now.isoformat(), **more)

    def what(self, event):
        return {s["share"]: s["what"] for s in event["signals"]}

    def test_a_signal_a_position_and_the_next_signal(self):
        self.begin()
        self.assertEqual(self.what(self.tonight(0)), dict.fromkeys("ABCD", "eligible"))
        self.assertEqual(self.what(self.tonight(1)), dict.fromkeys("ABCD", "position open"))
        self.assertEqual(self.j.report()["accounts"]["v2"]["open"], 4)

    def test_only_between_the_close_and_the_next_opening(self):
        self.begin()
        for wait in (timedelta(seconds=-1), bj.opening(DAYS[AT+1])-close(FIRST)-BUFFER):
            with self.subTest(wait), self.assertRaisesRegex(ValueError, "before the next opening"):
                self.tonight(0, wait=wait)
        self.tonight(0, wait=bj.opening(DAYS[AT+1])-close(FIRST)-BUFFER-timedelta(seconds=1))
        with self.assertRaisesRegex(ValueError, "next evening is 2027-05-05"):
            self.tonight(2)

    def test_prices_are_read_after_the_close_and_not_in_the_future(self):
        self.begin()
        ready = close(FIRST)+BUFFER
        for read in ((ready-timedelta(seconds=1)).isoformat(), (ready+timedelta(minutes=6)).isoformat(), "2027-05-04T22:00:00", "now"):
            with self.subTest(read), self.assertRaises(ValueError):
                self.tonight(0, read=read)
        self.tonight(0, read=ready.isoformat())

    def test_a_late_evening_keeps_the_prices_and_starts_nothing(self):
        self.begin()
        with self.assertRaisesRegex(ValueError, "still be saved"):
            self.tonight(0, "late", reason="The computer was off")
        with self.assertRaisesRegex(ValueError, "3 to 500"):
            self.tonight(0, "late", reason=" ", wait=timedelta(days=1))
        e = self.tonight(0, "late", reason="The computer was off", wait=timedelta(hours=20))
        self.assertEqual((self.what(e), e["kind"]), (dict.fromkeys("ABCD", "too late"), "late"))
        self.assertEqual(self.what(self.tonight(1)), dict.fromkeys("ABCD", "eligible"))      # The history is whole, so the next evening works.
        self.tonight(2)
        doc = self.j.report()
        self.assertEqual((doc["late"], doc["signals"]["too late"], doc["accounts"]["all"]["trades"]), (1, 4, 4))

    def test_after_a_split_the_year_starts_again(self):
        self.begin()
        self.tonight(0)
        self.tonight(1)
        half = lambda n: tuple(x//2 for x in self.bar(bj.WARM+n))
        with self.assertRaisesRegex(ValueError, "A moved by more than 35%"):
            self.tonight(2, bars=dict(A=half(2)))
        e = self.tonight(2, bars=dict(A=half(2)), breaks=dict(A="Two for one split, invented"))
        self.assertEqual((e["bars"]["A"], e["blind"]), (None, ["A"]))
        self.tonight(3, bars=dict(A=half(3)), confirmed=dict(A="invented"))
        doc = self.j.report()["accounts"]["v2"]
        self.assertEqual((doc["lost_sight"], doc["trades"]), ([("A", bj.WARM+1)], 3))      # The position in it is named, not dropped in silence.

    def test_a_split_on_the_day_of_the_entry_is_no_position(self):
        self.begin()
        self.tonight(0)
        self.tonight(1, breaks=dict(A="Two for one split, invented"))
        doc = self.j.report()["accounts"]["v2"]
        self.assertEqual((doc["lost_sight"], doc["no_entry"], doc["trades"]), ([], {"missing bar": 1}, 3))

    def test_a_missing_price_is_no_signal_and_is_named(self):
        self.begin()
        e = self.tonight(0, bars=dict(B=None))
        self.assertEqual((sorted(self.what(e)), e["blind"]), (["A", "C", "D"], ["B"]))

    def test_a_share_is_named_until_a_whole_year_is_there(self):
        bars = self.warm()
        bars["A"][1] = None
        self.begin(bars=bars)
        found = [self.tonight(n) for n in range(4)]
        self.assertEqual([e["blind"] for e in found], [["A"], ["A"], [], []])
        self.assertEqual(["A" in self.what(e) for e in found], [False, False, True, True])

    def test_a_real_fall_is_kept_when_somebody_confirms_it(self):
        self.begin()
        self.tonight(0)
        crash = (250_000, 260_000, 240_000, 250_000)
        e = self.tonight(1, bars=dict(A=crash), confirmed=dict(A="Second source, invented"))
        self.assertEqual(e["bars"]["A"], list(crash))
        self.tonight(2, bars=dict(A=crash))
        self.assertEqual(self.j.report()["accounts"]["v2"]["trades"], 4)
        self.assertLess(self.j.report()["accounts"]["v2"]["value"], 1)

    def test_an_explanation_belongs_to_one_share(self):
        self.begin()
        for more in (dict(breaks=dict(Z="invented")), dict(confirmed=dict(Z="invented")), dict(breaks=dict(A="invented"), confirmed=dict(A="invented")), dict(breaks=dict(A=""))):
            with self.subTest(more), self.assertRaises(ValueError):
                self.tonight(0, **more)

    def test_priority_survives_serialisation(self):
        self.begin(bars=dict(reversed(list(self.warm().items()))))
        self.assertEqual(bj.Seen(self.j.log.events()).names, list("DCBA"))
        self.assertEqual([s["share"] for s in self.tonight(0)["signals"]], list("DCBA"))
        events = self.j.log.events()
        events[0]["order"] = list("DAAA")
        with self.assertRaisesRegex(ValueError, "priority"):
            bj.Seen(events)

    def test_losing_a_position_cannot_free_cash_retroactively(self):
        self.begin()
        self.tonight(0)
        self.tonight(1)
        self.tonight(2, bars={"A": None})
        doc = self.j.report()
        self.assertIsNone(doc["rule"]["account_difference"])
        for account in doc["accounts"].values():
            self.assertFalse(account["complete"])
            self.assertEqual(account["lost_sight"], [("A", bj.WARM+1)])
            for field in ("value", "worst_fall", "in_use"):
                self.assertIsNone(account[field])

    def test_what_was_known_before_the_gap_stays(self):
        """Every split or lost price in an open trade would otherwise hide the account for the rest of the journal."""
        self.begin()
        self.tonight(0)
        self.assertIsNone(self.j.report()["until_the_gap"])
        self.tonight(1)
        whole = self.j.report()
        self.tonight(2, bars={"A": None})
        self.tonight(3, bars={"B": None})                                    # A second gap later changes nothing.
        doc = self.j.report()
        self.assertFalse(any(a["complete"] for a in doc["accounts"].values()))
        self.assertEqual((doc["until_the_gap"]["evenings"], doc["until_the_gap"]["day"]), (2, str(DAYS[AT+1])))
        self.assertEqual(doc["until_the_gap"]["accounts"], {k: {f: a[f] for f in ("value", "worst_fall", "in_use")} for k, a in whole["accounts"].items()})
        self.assertEqual(doc["until_the_gap"]["account_difference"], whole["rule"]["account_difference"])
        with redirect_stdout(io.StringIO()) as said:
            bj.show(doc)
        self.assertIn(f"until {DAYS[AT+1]}, the evening before the first gap", said.getvalue())

    def test_a_gap_at_the_entry_itself(self):
        self.begin()
        self.tonight(0)
        whole = self.j.report()
        self.tonight(1, bars={"A": None})
        doc = self.j.report()
        self.assertEqual((doc["until_the_gap"]["evenings"], doc["accounts"]["v2"]["complete"]), (1, False))
        self.assertEqual(doc["until_the_gap"]["accounts"]["v2"]["value"], whole["accounts"]["v2"]["value"])

    def test_deadline_crossed_while_working(self):
        self.begin()
        end = bj.opening(DAYS[AT+1])
        self.j.log.clock = iter((end-timedelta(seconds=1), end)).__next__
        with self.assertRaisesRegex(ValueError, "deadline"):
            self.tonight(0)
        self.assertEqual(len(self.j.log.events()), 1)

    def test_the_list_is_fixed(self):
        self.begin()
        full = {k: self.bar(bj.WARM) for k in "ABCDE"}
        for bars in (full, {k: full[k] for k in "ABC"}):
            self.now = close(FIRST)+BUFFER
            with self.subTest(sorted(bars)), self.assertRaisesRegex(ValueError, "every share"):
                self.j.evening(FIRST, bars, 1252, "invented", self.now.isoformat())
        with self.assertRaisesRegex(ValueError, "A bar is"):             # No signal, and a high below the close.
            self.tonight(0, bars=dict(A=(570_000, 560_000, 550_000, 570_000)))

    def test_an_unknown_market_starts_nothing(self):
        self.begin(market=[1000]*100+[None]+[1000]*151)
        e = self.tonight(0)
        self.assertEqual((e["state"], self.what(e)), (None, dict.fromkeys("ABCD", "market unknown")))
        with self.assertRaises(ValueError):
            self.tonight(1, market=1.5)

    def test_the_year_before_may_not_need_april_2026(self):
        # An older warm-up wholly before April must not allow rolling into it later.
        old = date(2026, 3, 31)
        self.now = close(old)-timedelta(hours=1)
        with self.assertRaisesRegex(ValueError, "April 2026"):
            self.begin(first=old)
        self.now = close(DAYS[AT-1])-timedelta(hours=1)
        with self.assertRaisesRegex(ValueError, "April 2026"):
            self.begin(first=DAYS[AT-1])
        with self.assertRaisesRegex(ValueError, "warm-up"):
            self.begin()
        self.now = close(DAYS[AT-1])+BUFFER
        self.assertEqual(DAYS[AT-bj.WARM], date(2026, 5, 1))
        self.begin()

    def test_a_start_is_whole_and_in_time(self):
        gone = self.warm()
        gone["A"] = gone["A"][1:]
        for more in (dict(bars=gone), dict(market=[1]*251), dict(market=[0]*252), dict(bars={" ": self.warm()["A"]})):
            with self.subTest(list(more)), self.assertRaises(ValueError):
                self.begin(**more)
        jump = self.warm()
        jump["A"][100] = (250_000,)*4
        with self.assertRaisesRegex(ValueError, "A has a move"):
            self.begin(bars=jump)
        self.now = close(FIRST)
        with self.assertRaisesRegex(ValueError, "lie ahead"):
            self.begin()
        self.now -= timedelta(seconds=1)
        self.begin(bars=jump, confirmed=dict(A="invented"))
        with self.assertRaisesRegex(ValueError, "already begun"):
            self.begin()

    def test_no_evening_without_a_start_or_with_other_rules(self):
        with self.assertRaisesRegex(ValueError, "Start"):
            self.tonight(0)
        self.now = close(FIRST)-timedelta(hours=1)
        self.begin()
        with patch.dict(bj.PROTOCOL, shorts="on"), self.assertRaisesRegex(ValueError, "another journal"):
            self.tonight(0)

    def test_the_calendar_ends(self):
        self.begin()
        events = self.j.log.events()
        with self.assertRaisesRegex(ValueError, "Past the supported"):
            bj.Seen(events+[None]*(len(DAYS)-AT-1)).due

    def test_it_is_off_and_its_rules_are_pinned(self):
        """A change here is a new journal with a new name. Change both, and say so in BREAKOUT_JOURNAL.md."""
        self.assertFalse(bj.ACTIVE)
        self.assertEqual(digest_of(bj.PROTOCOL), "878444cda627c29396ae6e22a4ca4801ee3778e14a08f675efb914d738f61eb4")
        self.assertEqual(bj.RULES["v2"], b2.Rule())
        with self.assertRaisesRegex(ValueError, "private"):
            bj.Journal(snapshots.ROOT, None)


if __name__ == "__main__":
    unittest.main()
