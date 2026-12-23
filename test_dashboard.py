"""The dashboard prototype. Invented reports only."""
from contextlib import redirect_stderr, redirect_stdout
import copy
from html.parser import HTMLParser
from io import StringIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dashboard as d
import paper_rules as rules


class Words(HTMLParser):
    """Visible text and every tag on the page."""
    def __init__(self, text):
        super().__init__()
        self.words, self.tags, self.inside = [], [], None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self.inside = tag

    def handle_data(self, data):
        if self.inside not in ("style", "script"):
            self.words.append(data)


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import paper_journal
        real = paper_journal.rehearse
        def once(*args):
            cls.checks, cls.history = real(*args)
            return cls.checks, cls.history
        with patch("socket.socket", side_effect=AssertionError("offline only")), patch.object(paper_journal, "rehearse", once):
            cls.docs = json.loads(json.dumps(d.fixtures()))

    def words(self, doc):
        return Words(d.page(doc))

    def test_the_four_states(self):
        self.assertEqual(set(self.docs), set(d.STATES))
        for state, doc in self.docs.items():
            self.assertEqual((doc["state"], doc["ready"], doc["schema"]), (state, False, d.SCHEMA))
        text = {s: "".join(self.words(doc).words) for s, doc in self.docs.items()}
        for state, parts in dict(blocked=("The next ranking is blocked", "size unknown", "AAI", "open now"), empty=("Nothing has been recorded", "No figures yet", "ahead"),
                                 provisional=("Some holdings have only an old price", "2027-01-04", "no opening price"), reconciled=("Every holding has a real price", "protected April input")).items():
            for part in (d.LABEL, "Not ready", "approves nothing", "NZ", "Needs Treasury bill returns", *parts):
                with self.subTest(state=state, part=part):
                    self.assertIn(part, text[state])

    def test_every_figure_matches_the_terminal(self):
        for state, history in (("provisional", d.through_halt(self.history)), ("reconciled", self.history)):
            out = StringIO()
            with redirect_stdout(out):
                rules.terminal(history)
            text, doc = out.getvalue(), self.docs[state]
            for name in doc["metrics"]:
                line = re.search(rf"^{re.escape(name)} +(.+)$", text, re.M)[1].split()
                self.assertEqual([v.replace("-0.0%", "0.0%") for v in line], [shown.replace("-0.0%", "0.0%") for _, shown, _ in doc["metrics"][name]])
            told = re.search(r"benchmark · (\S+) bp · doubled costs (\S+) bp · without funding (\S+) bp", text)
            self.assertEqual([doc["gaps"][c] for c in ("original", "doubled", "unborrowed")], [f"{g} bp" for g in told.groups()])
            page = "".join(self.words(doc).words)
            for rows in doc["metrics"].values():
                for _, shown, _ in rows:
                    self.assertIn(shown, page)
            for issue in doc["issues"]:
                self.assertIn(issue, text)

    def test_text_from_a_report_is_never_markup(self):
        bad = '"><script>x</script><img src=y onerror=z>\'&'
        def spoil(value, key=None):
            if isinstance(value, dict):
                return {k: spoil(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [spoil(v, key) for v in value]
            return value+bad if value and isinstance(value, str) and key not in ("schema", "state", "day") else value
        for state, doc in self.docs.items():
            spoiled = dict(spoil(copy.deepcopy(doc)), state=state)
            with self.assertRaises(ValueError):                                              # Figures have a fixed form, so the check refuses it.
                d.check(spoiled)
            with patch.object(d, "check", lambda doc: doc):                                  # The page must be safe even without that check.
                clean, dirty = self.words(doc).tags, self.words(spoiled).tags
            self.assertEqual([t for t, _ in clean], [t for t, _ in dirty])
            self.assertEqual([set(a) for _, a in clean], [set(a) for _, a in dirty])

    def test_nothing_leaves_the_page(self):
        for doc in self.docs.values():
            page = d.page(doc)
            tags = Words(page).tags
            self.assertFalse({t for t, _ in tags} & {"a", "img", "link", "iframe", "form", "button", "object", "embed", "base", "video", "audio"})
            self.assertFalse([a for _, a in tags if {"src", "href", "action", "style"} & set(a) or any(k.startswith("on") for k in a)])
            self.assertNotRegex(page, r"https?:|//[a-z]|@import|url\(")
            self.assertNotRegex(d.SCRIPT, r"fetch|XMLHttp|WebSocket|sendBeacon|import|innerHTML|localStorage|cookie|eval|Number|Math|parse")
            self.assertIn("default-src 'none'", page)
            self.assertIn(d._digest(d.SCRIPT), page)
            self.assertNotIn("unsafe", page)

    def test_only_a_complete_invented_report_is_shown(self):
        good = self.docs["reconciled"]
        first = next(iter(good["metrics"]))
        for text, change in (("invented", dict(invented=False)), ("invented", dict(invented=1)), ("version", dict(schema="aegis.dashboard.v2")), ("version", dict(state="fine")), ("version", dict(more=1)),
                             ("without a reason", dict(metrics={first: good["metrics"][first]})), ("without a reason", dict(metrics=dict(good["metrics"], **{first: [["Value", None, None]]})))):
            with self.subTest(change=list(change)), self.assertRaisesRegex(ValueError, text):
                d.page(dict(good, **change))
        with self.assertRaisesRegex(ValueError, "version"):
            d.page({k: v for k, v in good.items() if k != "issues"})
        with self.assertRaisesRegex(ValueError, "invented"):
            d.report([], dict(invented=False))

    def test_every_expected_figure_is_there_or_says_why_not(self):
        """Thena's check of 23 December. An empty list of figures was shown as if it were complete."""
        def refuse(text, state, change):
            doc = copy.deepcopy(self.docs[state])
            change(doc)
            with self.assertRaisesRegex(ValueError, text):
                d.page(doc)
        for name in sorted(self.docs["reconciled"]["metrics"]):
            for n, title in enumerate(d.METRICS):
                with self.subTest(name=name, title=title):
                    refuse("without a reason", "reconciled", lambda doc: doc["metrics"][name].pop(n))
                    for state, row in (("reconciled", [title, None, "Later"]), ("reconciled", [title, "nan", None]), ("reconciled", [title, "", None]), ("reconciled", ["Other", "1", None]), ("reconciled", [title, "1.0", "Also a reason"]),
                                       ("empty", [title, None, " "]), ("empty", [title, None, None]), ("empty", [title, "1.0000", None]), ("empty", [title, "1.0000", "Also a reason"])):
                        refuse("without a reason", state, lambda doc: doc["metrics"][name].__setitem__(n, row))
            refuse("without a reason", "reconciled", lambda doc: doc["metrics"].__setitem__(name, []))
            refuse("without a reason", "reconciled", lambda doc: doc["metrics"][name].reverse())
            refuse("differs from its last", "reconciled", lambda doc: doc["metrics"][name][0].__setitem__(1, "9.9999"))
            for bad in (None, "1.0", float("nan"), float("inf"), True, 0, -1.0):
                refuse("missing the value", "reconciled", lambda doc: doc["path"][1].__setitem__(name, bad))
            refuse("missing the value", "reconciled", lambda doc: doc["path"][1].pop(name))
        for case in d.CASES:
            refuse("without a reason", "reconciled", lambda doc: doc["gaps"].__setitem__(case, None))
            refuse("without a reason", "empty", lambda doc: doc["gaps"].__setitem__(case, "+1 bp"))
            refuse("without a reason", "reconciled", lambda doc: doc["gaps"].pop(case))
        for n in range(3):
            refuse("without a reason", "reconciled", lambda doc: doc["withheld"].pop(n))
            refuse("without a reason", "reconciled", lambda doc: doc["withheld"][n].__setitem__(1, ""))
        refuse("out of order", "reconciled", lambda doc: doc["path"].insert(0, doc["path"][1]))
        refuse("state does not fit", "provisional", lambda doc: doc.update(state="reconciled"))
        refuse("state does not fit", "blocked", lambda doc: doc.update(blocked=[]))
        refuse("damaged", "reconciled", lambda doc: doc.update(stale=None))

    def test_the_chart(self):
        path = self.docs["reconciled"]["path"]
        self.assertIn("two rebalances", d.chart(path[:1], "original"))
        got = d.chart(path, "original")
        self.assertEqual((got.count("<circle"), got.count('class="hit"')), (8, 4))
        ends = [float(y) for y in re.findall(r'class="end" x="[\d.]+" y="([\d.]+)"', d.chart([dict(p, **{"benchmark.original": p["momentum.original"]}) for p in path], "original"))]
        self.assertGreaterEqual(abs(ends[0]-ends[1]), 16.9)                                  # Equal results still have separate labels.
        flat = [{k: v if k == "day" else 1.0 for k, v in p.items()} for p in path]
        self.assertIn("<polyline", d.chart(flat, "doubled"))

    def test_command_writes_a_new_folder_only(self):
        with TemporaryDirectory() as folder, patch.object(d, "fixtures", return_value=self.docs):
            target, out = Path(folder)/"pages", StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                self.assertEqual(d.main(["--demo", str(target)]), 0)
                self.assertEqual(len(list(target.iterdir())), 8)
                self.assertEqual(d.main(["--demo", str(target)]), 1)                         # Never written over.
        self.assertIn("Nothing shown", out.getvalue())


if __name__ == "__main__":
    unittest.main()
