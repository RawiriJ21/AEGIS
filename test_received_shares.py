"""T97. Received shares, including a change on the day of the deal."""
import test_opening_chains as fixtures
from test_corporate_actions import place


class Delivery(fixtures.Notices):
    def result(self):
        return self.judge({"CIK-1": place()}, {}, {"AAA": "CIK-1", "BUY": "CIK-4"})

    def merger(self):
        self.add("stock_merger", "AAA", "2027-01-20", acquirer_symbol="BUY", acquirer_rate=1, acquiree_rate=1)

    def test_same_day_change_followed_by_a_split(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-20")
        self.add("forward_split", "NEW", fixtures.LAST, old_rate=1, new_rate=2)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_same_day_change_then_second_rename_and_split(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-20")
        self.move("NEW", "END", "2027-01-30", n=6)
        self.add("forward_split", "END", fixtures.LAST, old_rate=1, new_rate=2)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_missing_split_day_on_received_share(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-30")
        self.add("forward_split", "NEW", fixtures.LAST, old_rate=1, new_rate=2).update(ex_date=None)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_inconsistent_buyer_id(self):
        self.merger()
        self.move("BUY", "NEW", "2027-01-30", old_cusip="888888888")
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_unknown_split_on_spun_share(self):
        self.add("spin_off", "AAA", "2027-01-20", new_symbol="BUY", source_rate=3, new_rate=1)
        self.add("forward_split", "BUY", "2027-03-02", old_rate=1, new_rate=2).update(ex_date=None)
        self.assertIn("CIK-1", self.result()["withheld"])

    def test_a_dated_future_split_and_unrelated_gaps_are_harmless(self):
        self.merger()
        self.add("forward_split", "BUY", "2027-02-02", old_rate=1, new_rate=2)
        self.add("forward_split", "AAAQ", fixtures.LAST, old_rate=1, new_rate=2).update(ex_date=None)
        self.assertEqual(self.result()["withheld"], {})

    def test_a_processing_date_does_not_establish_when_a_ticker_ended(self):
        self.add("cash_merger", "BUY", "2027-03-15", rate=5, currency="USD").update(effective_date=None)
        got = self.judge({}, {"CIK-4": "BUY"}, {"BUY": "CIK-4"})
        self.assertIn("CIK-4", got["unsure"])
