"""Fictional USD only. Existing swing rules, a dated candidate census and one screen control."""
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction as F
from math import exp
from random import Random

import adaptive_risk as risk
import pair_study
import risk_rehearsal as rr
import sessions
from aegis import Bar
from backtest.execution import simulate
from screening import build_report
from swing.entry import minimum_rr
from swing.levels import cents
from swing.report import evaluate
from swing.scoring import regime
from trade_ledger import candidate_id

FIRST = date(2025,2,3)
HOLD = 5
VERSION = "generated.single-account.v1"
NAMES = ("AAPL","AMD","CLF","IWM","JPM","LMT","NVDA","QQQ","SOFI","SPY")
GROUPS = ("Technology","Technology","Materials","Index","Finance","Industrial",
          "Technology","Index","Finance","Index")


@dataclass(frozen=True)
class Scan:
    tape: rr.Tape
    census: tuple
    receipt: str


def generated(days=40, seed=3, *, settle=False, market="neutral"):
    """Independent random streams keep every prefix identical when the horizon changes."""
    rr.require(type(days) is int and 1 <= days <= 180, "Use 1 to 180 decisions")
    start = sessions.DAYS.index(FIRST)
    dates = sessions.DAYS[start-219:start+days+(HOLD if settle else 0)]
    drift_shift = {"neutral":0, "up":.002, "down":-.002}.get(market)
    rr.require(drift_shift is not None, "Unknown generated path")
    rng = Random(seed)
    factors = []
    drift = 0
    for _ in dates:
        if rng.random() < .04:
            drift = rng.gauss(0,.003)
        factors.append(drift_shift+drift+rng.gauss(0,.008))
    bars = {}
    for name in NAMES:
        rng = Random(f"{seed}/{name}")
        price = rng.randrange(4000,16000)
        rows = []
        for day, market in zip(dates,factors,strict=True):
            opening = round(price*exp(rng.gauss(0,.006)))
            close = round(opening*exp(market+(0 if name=="SPY" else rng.gauss(0,.013))))
            high = round(max(opening,close)*exp(abs(rng.gauss(0,.005))))
            low = round(min(opening,close)*exp(-abs(rng.gauss(0,.005))))
            volume = int(3_000_000*exp(rng.gauss(0,.5)))
            rows.append([str(day),opening,high,low,close,volume])
            price = close
        bars[name] = rows
    return bars


def screen(record, day, now, *, relax_volume):
    """Retain all rows. The optional comparison changes only the first RVOL gate."""
    doc = build_report(1,record,now,day,details=True)
    market = regime(next(r for r in doc["rows"] if r["symbol"]=="SPY"))
    for row in sorted(doc["rows"],key=lambda r:r["symbol"]):
        reasons = row["reasons"]
        allow = relax_volume and row["state"]=="filtered" and reasons==["low relative volume"]
        view = dict(row,state="qualified",reasons=[]) if allow else row
        both = [evaluate(view,market,None,minimum_rr("1.5"),record,None,side)
                for side in ("long","short")]
        rr.require(all(r["state"] in ("filtered","ranked","no_setup") for r in both),
                   "Missing scan inputs for "+row["symbol"])
        ranked = [r for r in both if r["state"]=="ranked"]
        rr.require(len(ranked)<=1,"Multiple sides for one security")
        base = dict(security=row["symbol"],screen=reasons,volume_exception=allow,trend=market)
        if not ranked:
            yield dict(base,action="filtered" if view["state"]=="filtered" else "no setup",
                       reasons=list(dict.fromkeys(x for r in both for x in r["reasons"])))
            continue
        r = ranked[0]
        side, levels = r.get("direction","long"), r["levels"]
        if levels["setup"]=="breakout_retest" or r["entry"]["group"]=="invalidated":
            yield dict(base,action="excluded",reasons=["parked breakout" if
                       levels["setup"]=="breakout_retest" else "already invalidated"])
            continue
        rr.require((side,levels["setup"]) in (("long","pullback"),("short","breakdown_retest")),
                   "Unrecognised setup")
        failed = [label for fail,label in ((r["score"]<60,"score below 60"),
                  (not r["entry"]["passes_min_rr"],"target below 1.5R")) if fail]
        identity = dict(experiment="INVENTED-SWING",rule="swing.daily.v1",stage="generated",
                        security_id=row["symbol"],side=side,decided=now.isoformat())
        yield dict(base,action="abstain" if failed else "enter",reasons=failed,
                   key=candidate_id(identity),side=side,score=r["score"],components=r["components"],
                   setup=levels["setup"],low=F(cents(levels["entry_low"]),100),
                   high=F(cents(levels["entry_high"]),100),stop=F(cents(levels["invalidation"]),100),
                   target=F(cents(levels["target1"]),100))


def running(row, prices, i, first):
    if i-first >= HOLD:
        return False
    levels = dict(entry_low=int(row["low"]*100),entry_high=int(row["high"]*100),
                  invalidation=int(row["stop"]*100),target1=int(row["target"]*100),direction=row["side"])
    seen = [Bar(date.fromisoformat(d),*values) for d,*values in prices[first:i+1]]
    result,_ = simulate(levels,seen[0],[b.session for b in seen[1:]],
                        {b.session:b for b in seen[1:]},HOLD,5)
    return result["outcome"] in ("pending","unavailable")


def scan(bars, count, *, settle=False, relax_volume=False):
    """Only generated fixtures. A 220-close market label and 100-bar scan both end today."""
    rr.require(type(count) is int and 1<=count<=180 and set(bars)==set(NAMES),"Unexpected horizon or roster")
    start = sessions.DAYS.index(FIRST)
    dates = sessions.DAYS[start-219:start+count+(HOLD if settle else 0)]
    assets = tuple(rr.Asset(k,"fixture-"+k,group,dates[0],sessions.close(dates[0]),"invented roster")
                   for k,group in zip(NAMES,GROUPS,strict=True))
    chain = risk.digest([VERSION,relax_volume,NAMES,GROUPS])
    days, census, active = [], [], {}
    for i,day in enumerate(dates):
        daily = []
        for k in NAMES:
            rows = bars[k]
            rr.require(i<len(rows) and len(rows[i])==6 and rows[i][0]==str(day),"Missing dated bar for "+k)
            _,o,h,l,c,v = rows[i]
            rr.require(all(type(x) is int and x>0 for x in (o,h,l,c,v)) and
                       l<=min(o,c)<=max(o,c)<=h,"Bad OHLCV for "+k)
            if i:
                previous = rows[i-1][4]
                # A bad high or low would otherwise look like a real target or stop.
                rr.require(4*max(abs(x-previous) for x in (o,h,l,c)) < previous,"Unresolved large move for "+k)
            daily.append(rr.Bar(k,F(o,100),F(h,100),F(l,100),F(c,100),v))
        chain = risk.digest([chain,[bars[k][i] for k in NAMES]])
        if i<159:
            continue
        offers = []
        if 219<=i<219+count:
            ready = sessions.close(day)+sessions.BUFFER
            now = ready+timedelta(minutes=5)
            record = dict(schema=1,source="market-history",started=ready.isoformat(),symbols=list(NAMES),
                          bars={k:bars[k][i-99:i+1] for k in NAMES},errors={})
            trend = pair_study.regime([b[4] for b in bars["SPY"][i-219:i+1]])
            rows = []
            for r in screen(record,day,now,relax_volume=relax_volume):
                name = r["security"]
                if r["action"] in ("enter","abstain"):
                    for status in ("enter",r["action"]):
                        old = active.get((name,status))
                        if old and running(old[0],bars[name],i,old[1]):
                            r = dict(r,action="occupied",reasons=["earlier "+status+" plan still open"])
                            break
                    else:
                        active[name,r["action"]] = (r,i)
                        if r["side"]=="long" and r["action"]=="enter":
                            offers.append(rr.Signal(r["key"],name,now,r["low"],r["high"],r["stop"],
                                                    r["target"],HOLD,r["score"],trend))
                rows.append(r)
            chain = risk.digest([chain,str(day),now,trend,rows])
            census.append(dict(day=day,decided=now,regime=trend,rows=rows,receipt=chain))
        days.append(rr.Day(day,tuple(daily),tuple(offers)))
    return Scan(rr.Tape(VERSION+("/volume-control" if relax_volume else "/baseline"),assets,tuple(days)),
                tuple(census),chain)
