from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import feeds
import paper_dryrun as dry
import paper_inputs as inputs
from paper_fakes import Market

import stock_list

NOW = dry.datetime(2026, 12, 23, tzinfo=dry.timezone.utc)
KEYS = ("made-up", "made-up")


class Types(unittest.TestCase):
    def test_names(self):
        for name, kind in (
                ("Example, Inc. - Common Stock", "common"), ("Example Corp. Class A Common Stock", "common"),
                ("Example Inc. Common Stock with Preferred Share Purchase Rights", "common"),
                ("Example Class A Preferred Stock", "preferred"), ("Example Class A Warrants to purchase Common Stock", "other"),
                ("Example Class A Units consisting of shares", "unit"), ("Example Class A Common Stock Purchase Warrants", "other"),
                ("Example Common Stock Rights", "other"), ("Example Common Stock and Warrant", "unknown"), ("Example Common Stock, 6% Notes", "unknown"),
                ("Example Series A Warrant, Class A Common Stock", "unknown"), ("Example Class A Shares", "unknown"),
                ("Example Class B Non-Voting Common Stock", "common"), ("Example Class A Stock", "common"),
                ("Example Common Stock and associated Preferred Stock Purchase Rights", "common"),
                ("Unit Corporation Common Stock", "unknown"), ("Example Rights Management, Inc. Common Stock", "unknown"),
                ("Example Acquisition - Units, each consisting of one share of Class A Common Stock and one warrant", "unit"),
                ("Example - Warrants, each exercisable for one share of Common Stock", "other"),
                ("Example 5.25% Notes due 2031", "other"), ("Example 6% Series B Preferred Stock", "preferred"),
                ("Example Depositary Shares each representing 1/1000 of a share of Preferred Stock", "preferred"),
                ("Example Holdings American Depositary Shares, each representing two Common Shares", "depositary"),
                ("Example plc - Ordinary Shares", "foreign"), ("Example N.V. Common Stock", "unknown"), ("Example Subordinate Voting Shares", "foreign"),
                ("Example REIT, Inc. Common Stock", "reit"), ("Example Realty Corp. Common Stock", "unknown"),
                ("Example Properties, Inc. Common Stock", "unknown"), ("Example Trust Common Shares of Beneficial Interest", "unknown"),
                ("Example Ltd. Common Shares", "unknown"), ("Example Partners L.P. Common Stock", "unknown"),
                ("Example Income Fund", "fund"), ("Example Growth Fund, Inc. Common Stock", "unknown"), ("Example", "unknown")):
            with self.subTest(name=name):
                got, evidence = stock_list.classify(name, False)
                self.assertEqual(got, kind)
                self.assertEqual(bool(evidence), kind != "unknown")
        self.assertEqual(stock_list.classify("Example Common Stock", True)[0], "fund")

    def test_both_files_are_joined(self):
        _, one, two = dry.fake()
        rows, info = stock_list.build(one, two)
        self.assertEqual((len(rows), info["tests"], str(info["created"])), (520, 1, "2025-12-31 22:01:00-05:00"))
        self.assertTrue(all(r["listed"] is None and set(r) == inputs.ROSTER | {"name", "likely"} for r in rows))
        self.assertEqual({r["kind"] for r in rows[3:7]}, {"fund", "reit", "unknown", "foreign"})
        # A name can rule a listing out. It can never prove a US common stock.
        self.assertEqual((rows[0]["kind"], rows[0]["likely"], rows[0]["evidence"], rows[0]["checked"]), ("unknown", "common", "", None))
        self.assertEqual((rows[4]["checked"], {r["kind"] for r in rows} & {"common"}), ("2025-12-31", set()))
        odd = two.replace(b"AMA|", b"AM$A|", 1)
        self.assertEqual([r["kind"] for r in stock_list.build(one, odd)[0] if "$" in r["symbol"]], ["preferred"])
        odd = two.replace(b"AMA|", b"AM=A|", 1)
        self.assertEqual([r["kind"] for r in stock_list.build(one, odd)[0] if "=" in r["symbol"]], ["unknown"])

    def test_damaged_files_are_refused(self):
        _, one, two = dry.fake()
        lines = one.split(b"\n")
        for bad in (b"", b"\xff\xfe"*9, one.replace(b"Test Issue", b"Testing"), b"\n".join(lines[:-2]), one.replace(b"|Q|N|", b"|Q|", 1),
                    one.replace(b"|Q|N|", b"|Q|?|", 1), one.replace(b"1231202522:01", b"1228202522:01"), one.replace(b"\nAAB|", b"\nAAA|")):
            with self.subTest(bad=bad[:30]), self.assertRaises(ValueError):
                stock_list.build(bad, two)


def sec_file(folder, rows, days=("2025-10-01", "2025-12-31"), name="midas.zip"):
    path = Path(folder)/name
    body = "Date,Security,Ticker,TradeVolForOddLots(\'000)\n"+"".join(f"{d},{kind},{s},5\n" for d in days for s, kind in rows)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("data.csv", body)
    return path


class Settling(unittest.TestCase):
    END = date(2025, 12, 31)

    def listing(self, symbol, kind, name):
        return dict(id="SYMBOL-"+symbol, symbol=symbol, name=name, issuer=symbol, sector="x", kind=kind, likely=kind, listed=None,
                    evidence="" if kind == "unknown" else "e", checked=None if kind == "unknown" else "2025-12-31")

    def test_two_sources_decide(self):
        midas = {s: {self.END: (kind, 1.0)} for s, kind in dict(AAA="Stock", BBB="Stock", CCC="ETF", DDD="Stock").items()}
        cases = (("AAA", "common", "A Inc. Common Stock", "common", "common"), ("BBB", "unknown", "B Trust Corp", "common", "common"),
                 ("CCC", "common", "C Common Stock", "fund", "fund"), ("DDD", "foreign", "D Ordinary Shares", "unknown", "unknown"),  # They disagree.
                 ("EEE", "common", "E Inc. Common Stock", "unknown", "unknown"), ("FFF", "unknown", "F Realty Trust", "unknown", "other"),
                 ("GGG", "unknown", "G Holdings", "unknown", "unknown"), ("HHH", "foreign", "H Ordinary Shares", "foreign", "foreign"),
                 ("AAA.WS", "other", "A Warrants", "other", "other"))
        got = stock_list.settle([self.listing(s, k, n) for s, k, n, _, _ in cases], midas, self.END)
        for row, (symbol, _, _, kind, likely) in zip(got, cases, strict=True):
            with self.subTest(symbol=symbol):
                self.assertEqual((row["kind"], row["likely"]), (kind, likely))
                self.assertEqual((bool(row["evidence"]), bool(row["checked"])), (kind != "unknown",)*2)

    def test_old_or_broken_membership_proves_nothing(self):
        days = [date(2025, 12, d) for d in (26, 29, 30, 31)]
        full, one = {d: ("Stock", 1.0) for d in days}, [self.listing("AAA", "common", "A Inc. Common Stock")]
        rest = {"ZZZ": full}
        kind = lambda seen, as_of: stock_list.settle(one, {**rest, "AAA": seen}, as_of)[0]["kind"]
        self.assertEqual(kind(full, days[-1]), "common")
        self.assertEqual(kind({d: full[d] for d in days[2:]}, days[-1]), "common")                 # A new listing.
        self.assertEqual(kind(full, days[-1]+timedelta(days=100)), "common")
        for seen, as_of in ((full, days[-1]+timedelta(days=101)), (full, None), (full, days[-1]-timedelta(days=3)),
                            ({d: full[d] for d in days[:-1]}, days[-1]),                            # Gone by the end.
                            ({d: full[d] for d in (days[0], days[-1])}, days[-1]),                  # Gone, then back. It may be a reused ticker.
                            ({**full, days[1]: ("ETF", 1.0)}, days[-1])):
            with self.subTest(seen=seen, as_of=as_of):
                self.assertEqual(kind(seen, as_of), "unknown")

    def test_notes_describe_one_company_at_one_time(self):
        rows = [self.listing("AAA", "unknown", "Example Holdings, Inc. Common Stock")]
        good = dict(kind="common", listed="2025-02-13", evidence="invented filing", checked="2025-12-30", name="Example Holdings", id="CIK-1-COMMON")
        got, problems = stock_list.apply_notes(rows, {"AAA": good}, self.END)
        self.assertEqual((got[0]["kind"], got[0]["likely"], got[0]["id"], got[0]["listed"], got[0]["checked"], problems),
                         ("common", "common", "CIK-1-COMMON", "2025-02-13", "2025-12-30", []))
        self.assertEqual(stock_list.apply_notes(rows, {"AAA": dict(good, id=None)}, self.END)[0][0]["id"], "SYMBOL-AAA")
        reused = [dict(rows[0], name="Another Company Common Stock", kind="fund")]
        for listing, note, as_of, text in ((reused, good, self.END, "another name"), (rows, dict(good, checked="2025-08-01"), self.END, "out of date"),
                                           (rows, good, None, "out of date")):
            got, problems = stock_list.apply_notes(listing, {"AAA": note}, as_of)
            self.assertEqual((got[0]["kind"], got[0]["evidence"]), ("unknown", ""))
            self.assertIn(text, problems[0])
        self.assertEqual(stock_list.apply_notes(rows, {"ZZZ": good}, self.END), (rows, ["ZZZ is no longer listed"]))
        for bad in (dict(good, evidence=" "), dict(good, listed="soon"), {"kind": "common"}, dict(good, name=""), dict(good, checked="x")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                stock_list.apply_notes(rows, {"AAA": bad}, self.END)

    def test_only_the_right_sec_file_is_accepted_before_keys_are_asked_for(self):
        with TemporaryDirectory() as folder:
            old = sec_file(folder, [("AAA", "Stock")], ("2025-07-01", "2025-09-30"))
            new = sec_file(folder, [("AAA", "Stock")], ("2025-12-31", "2026-01-02"), "new.zip")
            for path, message in ((old, "Expected the SEC file"), (new, "2026 data stays closed"), (Path(folder)/"none.zip", "cannot read")):
                with patch("market.paper_credentials", side_effect=AssertionError("asked for keys")), redirect_stderr(StringIO()) as err:
                    self.assertEqual(dry.main(["--run", "--midas", str(path)]), 1)
                self.assertIn(message, err.getvalue())

    def test_a_settled_market_ranks_in_full(self):
        world, _, _ = dry.fake()
        with TemporaryDirectory() as folder:
            path = sec_file(folder, [(world.symbol(i), "Stock") for i in range(520) if i not in (3, 4, 5, 6)])
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(dry.main(["--demo", "--midas", str(path)]), 2)
            self.assertIn("516 common stocks have no company ID", out.getvalue())
            self.assertIn("BLOCKED · 517 unresolved", out.getvalue())
            notes = Path(folder)/"notes.json"
            note = dict(evidence="invented", checked="2025-12-31", name="Invented", id=None)
            known = {world.symbol(i): dict(note, kind="common", listed=None, id=f"CIK-{i}-COMMON") for i in range(520) if i not in (3, 4, 5, 6)}
            known.update({world.symbol(5): dict(note, kind="foreign", listed=None),
                          world.symbol(7): dict(note, kind="common", listed="2025-06-05", id="CIK-7-COMMON")})
            notes.write_text(json.dumps(known))
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(dry.main(["--demo", "--midas", str(path), "--notes", str(notes)]), 0)
        self.assertIn("STRICT RESULT · complete, 500 stocks", out.getvalue())
        self.assertNotIn("DIAGNOSTIC", out.getvalue())

    def test_an_old_sec_file_only_helps_the_diagnostic(self):
        world, one, two = dry.fake()
        late = [x.replace(b"1231202522:01", b"1222202622:01") for x in (one, two)]
        with TemporaryDirectory() as folder:
            path = sec_file(folder, [(world.symbol(i), "Stock") for i in range(520) if i not in (3, 4, 5, 6)])
            listed, info = dry.settle(*stock_list.build(*late), path)
        doc = dry.run(world, listed, lambda: NOW)
        self.assertEqual((doc["strict"]["ranked"], len(doc["strict"]["untyped"]), doc["guess"]["untyped"], doc["rest"]["ranked"]), (0, 517, [], 500))
        self.assertIn("356 days before", info["remarks"][0])

    def test_the_real_notes_are_complete(self):
        notes = json.loads(Path(dry.__file__).with_name("paper_notes.json").read_text())
        listings = [self.listing(s, "unknown", n["name"].upper()+" Common Stock") for s, n in notes.items()]
        rows, problems = stock_list.apply_notes(listings, notes, date(2026, 12, 22))
        self.assertEqual((len(rows), problems), (29, []))
        self.assertEqual(len({r["id"] for r in rows}), 29)
        for row in rows:
            with self.subTest(symbol=row["symbol"]):
                self.assertIn(row["kind"], ("common", "reit", "depositary", "foreign"))
                self.assertIn("https://", row["evidence"])
                self.assertTrue(row["listed"] is None or "2025-01-01" < row["listed"] <= "2025-12-31")
        self.assertEqual(len(stock_list.apply_notes(listings, notes, date(2027, 4, 30))[1]), 29)   # They expire.


class Limits(unittest.TestCase):
    def test_every_date_is_in_2024_or_2025(self):
        self.assertEqual([(r.adjustment, str(r.first), str(r.last)) for r in dry.plan()],
                         [("raw", "2025-10-07", "2025-12-31"), ("all", "2024-12-27", "2024-12-27"), ("all", "2025-12-01", "2025-12-01")])

    def test_a_2026_request_never_leaves(self):
        with patch("feeds.download", side_effect=AssertionError("network")):
            send = dry.PastOnly(KEYS, pause=lambda s: None)
            for day in (date(2026, 1, 2), date(2026, 4, 29), date(2026, 12, 1)):
                with self.assertRaisesRegex(ValueError, "2026"):
                    send(inputs.Request("raw", dry.DAY, day), ["AAA"], None)
            self.assertEqual(send.calls, 0)
            self.assertFalse(inputs.ACTIVE)
            with self.assertRaisesRegex(ValueError, "Locked"):
                inputs.Alpaca(KEYS)
            with self.assertRaises(ValueError):
                dry.PastOnly(None)

    def test_temporary_problems_are_tried_again_but_refusals_are_not(self):
        waits = []
        for errors, calls, ok in (([feeds.FeedError("timeout"), feeds.RateLimit("rate limited"), b"{}"], 3, True), ([feeds.FeedError("timeout")]*3, 3, False),
                                  ([feeds.FeedError("HTTP 400")], 1, False), ([feeds.ProviderUnavailable("denied")], 1, False)):
            send = dry.PastOnly(KEYS, pause=waits.append)
            with self.subTest(errors=errors), patch("feeds.download", side_effect=errors):
                if ok:
                    self.assertEqual(send(dry.plan()[0], ["AAA"], None), b"{}")
                else:
                    with self.assertRaises(feeds.FeedError):
                        send(dry.plan()[0], ["AAA"], None)
                self.assertEqual(send.calls, calls)
        self.assertIn(65, waits)

    def test_listing_download_is_limited_to_two_files_without_keys(self):
        for path, keys in (("/dynamic/SymDir/other.txt", None), (feeds.LISTING_PATHS[0], KEYS), (feeds.LISTING_PATHS[0]+"?x=1", None)):
            with patch("http.client.HTTPSConnection", side_effect=AssertionError("network")), self.assertRaises(feeds.ProviderUnavailable):
                feeds.download(feeds.LISTING_HOST, path, paper=keys)
        with patch("http.client.HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status, response.length = 200, 0
            response.getheader.return_value = "identity"
            response.read.return_value = b"x"*600_000
            self.assertEqual(len(feeds.download(feeds.LISTING_HOST, feeds.LISTING_PATHS[1])), 600_000)
            headers = conn.return_value.request.call_args.kwargs["headers"]
            self.assertEqual(set(headers), {"User-Agent", "Accept-Encoding"})


class Runs(unittest.TestCase):
    def setUp(self):
        self.world, one, two = dry.fake()
        self.listed, _ = stock_list.build(one, two)

    def run_it(self):
        return dry.run(self.world, self.listed, lambda: NOW)

    def test_clean_market(self):
        doc = self.run_it()
        self.assertEqual((doc["asked"], doc["answered"], doc["strict"]["complete"]), (517, 517, 0))
        self.assertEqual((doc["strict"]["ranked"], doc["guess"]["untyped"], doc["guess"]["ranked"], doc["rest"]["ranked"]), (0, ["AAF"], 0, 500))
        for r in self.listed:
            if r["kind"] == "unknown":
                r.update(kind="common", likely="common")
        doc = self.run_it()
        self.assertEqual((doc["strict"]["ranked"], doc["strict"]["blocked"], doc["strict"]["stop"]), (500, None, set()))

    def test_gaps_new_listings_and_silence_are_told_apart(self):
        busy = max((r["symbol"] for r in self.listed if r["likely"] == "common"), key=lambda s: 7*sum(map(ord, s))*ord(s[-1])+self.world.value(s, dry.DAY)*10**7)
        self.world.halted[busy] = {dry.window()["liquid"][9]}
        quiet = next(r["symbol"] for r in self.listed[200:] if r["likely"] == "common" and r["symbol"] != busy)
        self.world.gone[quiet] = date(2024, 1, 2)
        doc = self.run_it()
        self.assertEqual((doc["guess"]["gaps"], doc["guess"]["silent"], doc["answered"], doc["rest"]["ranked"]), ([busy], [quiet], 516, 500))
        for r in self.listed:
            if r["symbol"] in ("AAF", quiet):
                r.update(kind="foreign", likely="foreign")
            elif r["kind"] == "unknown":
                r.update(kind="common")
        self.assertIn(busy, self.run_it()["strict"]["blocked"])        # One gap in one large stock is enough.

    def test_output_has_no_scores_or_picks(self):
        for args, text, code in ((["--demo"], "INVENTED MARKET", 2), (["--plan"], "Nothing was requested", 0)):
            with patch("socket.socket", side_effect=AssertionError("network")), redirect_stdout(StringIO()) as out:
                self.assertEqual(dry.main(args), code)
            self.assertIn(text, out.getvalue())
            self.assertNotIn("%", out.getvalue())

    def test_real_run_from_start_to_finish_with_fake_answers(self):
        _, one, two = dry.fake()
        def answer(host, path, paper=None):
            if host == feeds.LISTING_HOST:
                self.assertIsNone(paper)
                return one if path == feeds.LISTING_PATHS[0] else two
            query = dict(p.split("=") for p in path.split("?")[1].split("&"))
            first, last = (date.fromisoformat(query[k][:10]) for k in ("start", "end"))
            self.assertLess(last, date(2026, 1, 1))
            return self.world(inputs.Request(query["adjustment"], first, last), query["symbols"].split("%2C"), query.get("page_token"))
        with patch("feeds.download", side_effect=answer), patch("market.paper_credentials", return_value=KEYS), patch("time.sleep"), \
                patch.object(dry.PastOnly.__init__, "__defaults__", (lambda s: None,)), redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            self.assertEqual(dry.main(["--run"]), 2)
        for text in ("Dry run as if on 2025-12-31", "STRICT RESULT · BLOCKED · 517 unresolved", "DIAGNOSTIC ONLY · not a usable ranking", "Type unclear · 1 · AAF"):
            self.assertIn(text, out.getvalue())
        self.assertNotIn("made-up", out.getvalue())
        with patch("feeds.download", side_effect=feeds.ProviderUnavailable("denied")), patch("market.paper_credentials", return_value=KEYS), \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
            self.assertEqual(dry.main(["--run"]), 1)
        self.assertIn("Nothing was saved", err.getvalue())

    def test_bad_bars_are_explained(self):
        faults = iter((dict(v=0), dict(h=0.02), dict(o="x"), dict(v=1.5)))
        def edit(doc):
            for bars in doc["bars"].values():
                for b in bars:
                    b.update(next(faults, {}))
        self.world.edit = edit
        self.assertEqual(self.run_it()["why"], {"no volume": 1, "open or close outside the day's range": 1, "invalid number": 1,
                                                "fractional volume": 1})

    def test_adjusted_volume_may_be_fractional_but_raw_may_not(self):
        world = Market(dry.DAY)
        def edit(doc):
            for bars in doc["bars"].values():
                for b in bars:
                    b["v"] = 10.5
        world.edit = edit
        for request, size in ((dry.plan()[0], 0), (dry.plan()[1], 1)):
            reader = inputs.Reader(dry.plan(), world, dry.window()["ready"], lambda: NOW)
            self.assertEqual(len(reader.fetch(request, {"AAB"})["AAB"]), size)


if __name__ == "__main__":
    unittest.main()
