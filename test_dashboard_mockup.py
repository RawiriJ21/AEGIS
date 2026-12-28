"""The dashboard mockup says nothing that its own invented numbers do not support. Thena's list of 28 December 2026.

The page runs in a JavaScript engine. All amounts are worked out again here in whole cents, from the same invented trades.
"""
from fractions import Fraction
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

HERE = Path(__file__).parent/"mockup"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
ENGINE = shutil.which("node") or (JSC if Path(JSC).exists() else None)
START = """const window={};class DCLogic{constructor(){this.props={}}setState(x){Object.assign(this.state,x)}}
%s
const out=(x)=>(typeof print==='function'?print:console.log)(JSON.stringify(x));
const c=new Component();const put=(x)=>{Object.assign(c.state,x);return c.renderVals()};
"""


def script(body):
    """What the page's own program answers. A missing engine is a failure, never a silent pass."""
    if ENGINE is None:
        raise AssertionError("Needs node, or the JavaScript engine of macOS")
    code = START % (HERE/"logic.js").read_text()+body
    r = subprocess.run([ENGINE, "-e", code], capture_output=True, text=True, timeout=60)
    if r.returncode or not r.stdout.strip():
        raise AssertionError(r.stdout+r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


def cents(x):
    return int(Fraction(str(x))*100)


def half_up(x):
    return int(x+Fraction(1, 2))


def net(t, out, inn=None):
    a, b = cents(t["inn"] if inn is None else inn), cents(out)
    return (1 if t["side"] == "Long" else -1)*(b-a)*t["n"]-half_up(Fraction((a+b)*t["n"], 1000))


def shown(text):
    """'−$1,234.56' in cents."""
    sign = -1 if text.startswith("−") else 1
    return sign*cents(re.search(r"[\d,.]*\d", text)[0].replace(",", ""))


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = script("""
const pages={};for(const page of ['home','trades','chances','calendar','news','money'])pages[page]=put({page});
const stocks={};for(const sym of Object.keys(c.stocks)){const v=put({page:'stock',sym,span:'3 months'});stocks[sym]={stock:v.stock,levels:v.k.levels,quoteAge:v.quoteAge}}
const months={};for(const [month,day] of [[11,'11-30'],[12,'12-23']]){const v=put({page:'calendar',month,day});months[month]={grid:v.grid,sum:v.monthSum,rounded:v.rounded,day:v.daySum}}
const trades=put({page:'trades',trades:'ended'});
out({pages,stocks,months,ended:trades.ended,rows:trades.done,raw:{open:c.open,next:c.next,gone:c.gone,done:c.done,stocks:c.stocks,book:c.book},days:Object.fromEntries(Object.keys(c.stocks).map(s=>[s,c.days(s).list]))});""")
        cls.raw, cls.money = cls.d["raw"], cls.d["pages"]["money"]
        cls.html = (HERE/"Main.dc.html").read_text()
        cls.page = cls.html[:cls.html.index("<script type=")]

    # 1 · status and states
    def test_the_page_is_built_from_its_sources(self):
        spec = importlib.util.spec_from_file_location("mockup_build", HERE/"build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(self.html, build.html)

    def test_the_status_stands_on_every_page(self):
        head = self.page[self.page.index("<header"):self.page.index("</header>")]
        for words in ("SIMULATED", "{{ quoteAge }}", "US session Mon 28 Dec", "NZ Tue 29 Dec, 4.42 am"):
            self.assertIn(words, head)
        self.assertNotIn("sc-if", head)

    def test_nothing_simulated_says_enter(self):
        for text in (self.page, json.dumps([self.d["pages"], self.d["stocks"]])):
            self.assertIsNone(re.search(r"(?i)get in between|where to get in|enter at|\bready\b|\"Enter\"", text.replace('"ready"', "")))
        self.assertEqual({r["sym"]: r["verdict"] for r in self.d["pages"]["chances"]["next"]},
                         {"PNMU": "Watch", "BLFN": "Watch, second in line", "SCWR": "Skip", "MRDF": "Skip"})

    def test_only_a_real_fresh_price_inside_the_zone_can_say_enter(self):
        got = script("""const t={zone:[10,11],ready:true},r=[];for(const real of [false,true])for(const [p,age] of [[10.5,1],[10,15],[10.5,16],[9.99,1],[11.01,1]]){c.quotes.real=real;r.push(c.judge(t,p,age).verdict)}
c.quotes.real=true;r.push(c.judge({...t,second:true},10.5,1).verdict,c.judge({...t,skip:true},10.5,1).verdict);out(r)""")
        inside = "Watch, price in the zone"
        self.assertEqual(got, [inside, inside, inside, "Watch", "Watch", "Enter", "Enter", inside, "Watch", "Watch", "Watch, second in line", "Skip"])

    def test_freshness_and_readiness_are_explicit(self):
        got = script("""
const t=c.next[0], check=(x,p=52.4,a=0)=>c.judge(x,p,a).verdict;
c.quotes.real=true;
const r=[check(t),check({...t,ready:false}),check({...t,ready:undefined}),
 check(t,'52.4'),check(t,52.4,null),check(t,52.4,-1),check(t,52.4,NaN)];
c.quotes.real='false';r.push(check(t));c.quotes.real=true;
c.quotes.fresh=Infinity;r.push(check(t));out(r)""")
        self.assertEqual(got[0], "Enter")
        self.assertNotIn("Enter", got[1:])

    def test_clock_boundaries_on_all_views(self):
        rows = script("""
c.clock=()=>100000;c.quotes.real=true;c.stocks.PNMU[2]=52.4;
out([85000,84999,100001,null,'99999',NaN].map(s=>{
 c.seen=s;const v=put({page:'stock',sym:'PNMU'});
 return [v.lead.verdict,v.tape.find(x=>x.sym==='PNMU').verdict,v.stock.head,v.quoteAge,v.liveInk]
}))""")
        self.assertEqual(rows[0][:3], ["Enter"]*3)
        for i, row in enumerate(rows[1:]):
            self.assertEqual(row[:3], ["Watch, price in the zone"]*3)
            self.assertIn("unknown" if i else "delayed", row[3])
            self.assertEqual(row[4], "var(--soft)")

    def test_zero_after_costs_is_flat(self):
        got = script("""
c.done=[{...c.done[0],side:'Long',n:1,inn:5,out:5.01,day:'12-23'}];
const v=put({page:'calendar',month:12,day:'12-23'});
out([v.ended,v.monthSum,v.daySum].map(x=>[x.won,x.lost,x.flat]))""")
        self.assertEqual(got, [[0, 0, 1]]*3)

    def test_a_flat_day_looks_flat(self):
        """No plus, no green and no red. The count said flat while the amount was green and its day was red."""
        got = script("""
c.done=[{...c.done[0],side:'Long',n:1,inn:5,out:5.01,day:'12-23'}];
const v=put({page:'calendar',month:12,day:'12-23'}),d=v.grid.find(x=>x.d===23);
out([v.ended.total,v.ended.ink,v.daySum.total,v.daySum.ink,v.done[0].result,v.done[0].ink,d.money,d.fill,d.ink])""")
        self.assertEqual(got, ["$0.00", "var(--ink)"]*3+["$0", "var(--lift2)", "var(--ink)"])

    def test_a_small_nonzero_day_never_shows_signed_zero(self):
        got = script("""
out([5,5.01,5.02,5.50].map(out=>{
 c.done=[{...c.done[0],side:'Long',n:1,inn:5,out,day:'12-23'}];
 const v=put({page:'calendar',month:12,day:'12-23'});
 return [v.grid.find(x=>x.d===23).money,v.strip.find(x=>x.d===23).money,v.rounded]
}))""")
        self.assertEqual(got, [[s]*3 for s in ("−$0.01", "$0", "+$0.01", "+$0.49")])

    def test_a_percentage_that_shows_as_zero_has_no_sign(self):
        """A move of the price has only its percentage, so it has no colour either. A trade shows its money beside it, to the cent."""
        got = script("""
const t=c.open[0],q=c.stocks[t.sym];c.noise={};q[1]=1000;
const moves=[1000.4,1000.6,999.6,999.4,1000].map(p=>{q[2]=p;const s=put({page:'stock',sym:t.sym}).stock;return [s.move,s.moveInk]});
Object.assign(t,{side:'Long',n:1,inn:998.00});
const trades=[1000.01,999.99,1003].map(p=>{q[2]=p;const o=put({page:'trades'}).open[0];return [o.result,o.pct,o.ink]});
out([moves,trades])""")
        plain, up, down = "var(--ink)", "var(--up)", "var(--down)"
        self.assertEqual(got[0], [["0.0% today", plain], ["+0.1% today", up], ["0.0% today", plain], ["−0.1% today", down], ["0.0% today", plain]])
        self.assertEqual(got[1], [["+$0.01", "0.0%", up], ["−$0.01", "0.0%", down], ["+$3.00", "+0.3%", up]])

    def test_a_small_year_keeps_its_cents(self):
        """The year used to say +$0 while the account was a cent above its start."""
        got = script("""
const now=()=>{const v=put({page:'money'});return Math.round(c.cents(Number(v.ledger[v.ledger.length-1].value.replace(/[$,]/g,''))))};
const gap=now()-1000000,first=c.cents(c.book.earlier);
out([1,-1,0,49,-49,50,12345].map(x=>{c.book.earlier=(first-gap+x)/100;return put({page:'money'}).yearGain}))""")
        self.assertEqual(got, ["+$0.01", "−$0.01", "$0", "+$0.49", "−$0.49", "+$1", "+$123"])

    def test_mixed_rounding_matches_the_tiles_to_the_cent(self):
        got = script("""
c.done=[["12-23",5.02],["12-22",6.23]].map(([day,out])=>({...c.done[0],side:'Long',n:1,inn:5,out,day}));
const v=put({page:'calendar',month:12,day:'12-23'});
out([v.rounded,v.monthSum.total])""")
        self.assertEqual(got, ["+$1.01", "+$1.23"])

    def test_the_ticker_the_card_and_the_share_agree(self):
        cards = {r["sym"]: r for r in self.d["pages"]["chances"]["next"]}
        tape = [x for x in self.d["pages"]["home"]["tape"] if not x["isNews"]]
        self.assertTrue(tape)
        for x in tape:
            self.assertEqual((x["verdict"], x["zone"]), (cards[x["sym"]]["verdict"], cards[x["sym"]]["zone"]))
        self.assertIn("{{ x.verdict }}, zone {{ x.zone }}", self.page)
        for sym, r in cards.items():
            self.assertEqual(self.d["stocks"][sym]["stock"]["head"], r["verdict"])
            words = {x["word"] for x in self.d["stocks"][sym]["levels"]}
            self.assertEqual("Reference" in words, r["verdict"] == "Skip")
            self.assertEqual(r["zoneWord"], "Reference zone" if r["verdict"] == "Skip" else "Entry zone")

    def test_an_old_price_says_so(self):
        got = script("""const r=[];for(const s of [0,14,15,16,300]){c.seen=0;c.clock=()=>s*1000;const v=put({page:'home'});r.push([v.quoteAge,v.liveInk])}out(r)""")
        self.assertEqual([a for a, _ in got], ["Prices just now", "Prices 14 seconds old", "Prices 15 seconds old", "Prices 16 seconds old, delayed", "Prices 5 minutes old, delayed"])
        self.assertEqual([b for _, b in got], ["var(--up)"]*3+["var(--soft)"]*2)

    # 2 · ideas that were not traded
    def test_only_what_could_be_filled_has_an_amount(self):
        rows, raw = self.d["pages"]["chances"]["missed"], {t["sym"]: t for t in self.raw["gone"]}
        amounts = {}
        for r in rows:
            t = raw[r["sym"]]
            if t["group"] == "skip":
                amounts[r["sym"]] = net(t, t["end"], t["zone"][1] if t["side"] == "Long" else t["zone"][0])
                self.assertEqual(shown(r["would"]), amounts[r["sym"]])
            else:
                self.assertEqual((r["would"], r["r"]), ("No amount", None))
                self.assertNotIn("end", t)
        self.assertEqual({t["group"] for t in raw.values()}, {"skip", "nofill", "unknown", "capacity"})
        self.assertEqual(raw["RIMU"]["group"], "nofill")
        up, down = sum(max(0, x) for x in amounts.values()), -sum(min(0, x) for x in amounts.values())
        self.assertTrue(up and down)                                          # Gains given up and losses avoided, side by side.
        s = self.d["pages"]["chances"]["skips"]
        self.assertEqual((shown(s["gaveUp"]), shown(s["spared"]), shown(s["net"]), s["word"]), (up, down, up-down, "given up"))
        self.assertNotIn("90.59", self.html)
        self.assertNotIn("Taking all three", self.html)

    def test_the_charts_show_the_same_story(self):
        """An idea that could not be filled stays outside its zone. One that could be filled is seen inside it."""
        for t in self.raw["gone"]+self.raw["next"]:
            low, high = t["zone"]
            bars = self.d["days"][t["sym"]]
            touches = [i for i, b in enumerate(bars) if b["l"] <= high and b["h"] >= low]
            if t.get("group") == "nofill":
                self.assertFalse([i for i in touches if i > 58-t["k"]], t["sym"])
            elif t.get("group") == "skip":
                self.assertTrue([i for i in touches if i >= 59-t["k"]], t["sym"])
            elif t.get("ready"):
                self.assertFalse([i for i in touches if i > 26], t["sym"])

    # 3 · one book
    def test_trades_days_months_and_the_account_are_one_book(self):
        each = [(t["day"], net(t, t["out"])) for t in self.raw["done"]]
        december = [x for x in each if x[0] >= "12-01"]
        self.assertEqual([shown(r["result"]) for r in self.d["rows"]], [x for _, x in december])
        self.assertEqual(sum(shown(r["result"]) for r in self.d["rows"]), shown(self.d["ended"]["total"]))
        self.assertEqual(shown(self.d["ended"]["total"]), 18331)
        self.assertEqual(shown(self.d["months"]["12"]["day"]["total"]), -2839)
        whole = lambda x: (1 if x > 0 else -1)*half_up(Fraction(abs(x), 100))
        for month in ("11", "12"):
            days = {}
            for day, x in each:
                if day[:2] == month:
                    days[int(day[3:])] = days.get(int(day[3:]), 0)+x
            m = self.d["months"][month]
            self.assertEqual(shown(m["sum"]["total"]), sum(days.values()))
            self.assertEqual({g["d"]: shown(g["money"])//100 for g in m["grid"] if g["count"]}, {d: whole(x) for d, x in days.items()})
            self.assertEqual({g["d"]: shown(g["say"].split(", ")[1]) for g in m["grid"] if g["count"]}, days)       # Said aloud to the cent.
            self.assertEqual(shown(m["rounded"])//100, sum(map(whole, days.values())))
        lines = [shown(x["value"]) for x in self.money["ledger"]]
        self.assertEqual(sum(lines[:-1]), lines[-1])
        self.assertEqual(lines[2:4], [sum(x for d, x in each if d[:2] == m) for m in ("11", "12")])
        # The account from what it holds, a second way: cash, monthly winners and open trades.
        cash = 1_000_000+cents(self.raw["book"]["earlier"])+sum(x for _, x in each)-cents(self.raw["book"]["coreCost"])
        value = 542_100
        for t in self.raw["open"]:
            inn, now = cents(t["inn"]), cents(self.raw["stocks"][t["sym"]][2])
            cash -= t["n"]*inn+half_up(Fraction(t["n"]*inn, 1000))
            value += t["n"]*(now if t["side"] == "Long" else 2*inn-now)
        self.assertEqual(cash+value, lines[-1])
        self.assertEqual(shown(self.money["total"]), 100*half_up(Fraction(lines[-1], 100)))
        self.assertEqual(shown(self.money["yearGain"]), 100*half_up(Fraction(lines[-1]-1_000_000, 100)))

    def test_moving_prices_keep_the_book_exact(self):
        got = script("""const r=[];for(let k=0;k<300;k++){Object.keys(c.stocks).forEach((s,i)=>{c.noise[s]=0.02*Math.sin(k*7.3+i)});const v=put({page:'money'});r.push([v.ledger.map(x=>x.value),v.stress.rows.map(x=>x.value),v.stress.total,v.open.map(x=>[x.sym,x.now,x.result])])}out(r)""")
        trades = {t["sym"]: t for t in self.raw["open"]}
        for ledger, rows, total, now in got:
            for sym, price, result in now:                                    # The price a person sees gives the result a person sees.
                self.assertEqual(shown(result), net(trades[sym], price[1:].replace(",", "")))
            lines = list(map(shown, ledger))
            self.assertEqual(sum(lines[:-1]), lines[-1])
            self.assertEqual(sum(map(shown, rows)), shown(total))

    # 4 · what could be lost
    def test_the_stress_leg_by_leg(self):
        price = lambda s: cents(self.raw["stocks"][s][2])
        want, longs, shorts = {"Monthly winners": -108_420}, 542_100, 0
        for t in self.raw["open"]:
            v = t["n"]*price(t["sym"])
            long = t["side"] == "Long"
            want[t["sym"]+(", long" if long else ", short, earns")] = (-1 if long else 1)*half_up(Fraction(v, 5))
            longs, shorts = longs+v*long, shorts+v*(not long)
        want["Costs of getting out"] = -half_up(Fraction(4*(longs+shorts), 5000))
        s = self.money["stress"]
        self.assertEqual({r["word"]: shown(r["value"]) for r in s["rows"]}, want)
        self.assertEqual(shown(s["total"]), sum(want.values()))
        total = shown(self.money["ledger"][-1]["value"])
        for text, amount in ((s["gross"], longs+shorts), (s["net"], longs-shorts)):
            money, part = text.split(", ")
            self.assertEqual((shown(money)//100, int(part[:-1])), (half_up(Fraction(amount, 100)), half_up(Fraction(100*amount, total))))
        short = next(t for t in self.raw["open"] if t["side"] == "Short")
        jump = half_up(Fraction(price(short["sym"])*6, 5))
        self.assertEqual((s["sym"], shown(s["at"]), shown(s["jump"]), shown(s["planned"])), (short["sym"], jump, net(short, Fraction(jump, 100)), net(short, short["stop"])))
        self.assertLess(shown(s["jump"]), shown(s["planned"]))

    def test_words_that_promise_too_much_are_gone(self):
        for words in ("more sellers than buyers", "every stop is hit", "Loss if stopped", "Profit if it works", "Your limit is", "saved you money"):
            self.assertNotIn(words, self.html)
        self.assertIn("It is never the most you can lose", self.page)
        self.assertIn("Limit for the whole account</span><strong>Not chosen yet", self.page)
        self.assertEqual(self.page.count("Stop budget for swing trades"), 2)

    def test_every_name_on_the_page_exists_and_no_number_is_broken(self):
        self.assertIsNone(re.search(r"NaN|undefined|Infinity", json.dumps(self.d)))
        v, loops = self.d["pages"], {}
        for m in re.finditer(r'<sc-for list="\{\{ ([\w.]+) \}\}" as="(\w+)"|\{\{ ([\w.]+) \}\}', self.page):
            if m[2]:
                loops[m[2]] = m[1]
        functions = {"go", "see", "read", "pick", "open", "show", "clear"}
        for name in set(re.findall(r"\{\{ ([\w.]+) \}\}", self.page))-{"true", "false"}:
            root, *rest = name.split(".")
            if rest and rest[-1] in functions or root in loops and rest and rest[0] == "m":
                continue
            if root in loops:
                continue
            if not rest and (root.startswith(("go", "flip", "prev", "next")) or root in functions):
                continue
            with self.subTest(name=name):
                at = [v[p] for p in v]
                for k in (root, *rest):
                    at = [x[k] for x in at if isinstance(x, dict) and k in x]
                self.assertTrue(at)


if __name__ == "__main__":
    unittest.main()
