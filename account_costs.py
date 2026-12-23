"""What a US trade costs a New Zealand dollar account: commission, conversion and currency moves. Offline."""
import argparse
from datetime import date
from fractions import Fraction
import json
from pathlib import Path
import re
import sys

from study_output import aligned

SCHEMA = "aegis.account-costs.v1"
NUMBER = re.compile(r"\d{1,9}(?:\.\d{1,8})?")
FEES = ("per_order_usd", "per_share_usd", "of_value_bps", "minimum_usd", "conversion_bps")
FIELDS = ("schema", "name", "effective", "source", "converts_each_trade", *FEES)
# The research assumption elsewhere in AEGIS: 4 bp full spread plus 3 bp slippage on each side.
TRADING_BPS = Fraction(10)


def number(value, name, *, zero=False):
    if not isinstance(value, str) or not NUMBER.fullmatch(value) or (Fraction(value) == 0 and not zero):
        raise ValueError(f"Expected a plain {'number' if zero else 'positive number'} in quotes for {name}")
    return Fraction(value)


def schedule(doc):
    """A dated fee schedule the user has checked against their own broker. AEGIS supplies none."""
    if not isinstance(doc, dict) or set(doc) != set(FIELDS) or doc["schema"] != 1:
        raise ValueError("Fee schedule fields must be exactly: " + ", ".join(FIELDS))
    for key in ("name", "source"):
        if not isinstance(doc[key], str) or not doc[key].strip() or not doc[key].isprintable() or len(doc[key]) > 200:
            raise ValueError(f"Fee schedule needs a short {key}")
    if type(doc["converts_each_trade"]) is not bool:
        raise ValueError("converts_each_trade must be true or false")
    result = {**doc, "effective": date.fromisoformat(doc["effective"])}
    result.update({k: number(doc[k], k, zero=True) for k in FEES})
    if result["conversion_bps"] >= 1000 or result["of_value_bps"] >= 1000:
        raise ValueError("A fee of 10% or more looks like a typing mistake")
    return result


def commission(fees, shares, price):
    return max(fees["minimum_usd"], fees["per_order_usd"]+fees["per_share_usd"]*shares
               + fees["of_value_bps"]*shares*price/10000)


def round_trip(fees, shares, entry, exit_price, rate_in, rate_out, trading_bps=TRADING_BPS):
    """One long trade in exact NZD. Rates are USD for one NZD. Half the trading cost is charged on each leg.

    The four parts add up exactly to the result, and are measured against the NZD paid.
    """
    if min(shares, entry, exit_price, rate_in, rate_out) <= 0:
        raise ValueError("Shares, prices and rates must be positive")
    half = Fraction(trading_bps)/20000
    buy, sell = shares*entry, shares*exit_price
    keep = 1-fees["conversion_bps"]/10000 if fees["converts_each_trade"] else Fraction(1)
    trading = half*(buy/rate_in+sell/rate_out)
    charged = commission(fees, shares, entry)/rate_in+commission(fees, shares, exit_price)/rate_out
    usd_out = buy*(1+half)+commission(fees, shares, entry)
    usd_back = sell*(1-half)-commission(fees, shares, exit_price)
    # Converting takes the fee out of the NZD handed over, then out of the NZD received.
    paid, received = usd_out/rate_in/keep, usd_back/rate_out*keep
    conversion = paid-usd_out/rate_in + usd_back/rate_out-received
    price_move = (sell-buy)/rate_in
    currency = sell/rate_out-sell/rate_in
    result = dict(paid=paid, received=received, profit=received-paid, price_move=price_move, currency=currency,
                  trading=-trading, commission=-charged, conversion=-conversion)
    if sum(result[k] for k in ("price_move", "currency", "trading", "commission", "conversion")) != result["profit"]:
        raise ArithmeticError("Parts do not add up")
    return result


def cost_bps(fees, size_nzd, price, rate, trading_bps=TRADING_BPS):
    """Everything lost on a round trip when neither the price nor the exchange rate moves."""
    r = round_trip(fees, size_nzd*rate/price, price, price, rate, rate, trading_bps)
    return {k: -10000*r[k]/size_nzd for k in ("trading", "commission", "conversion")} | dict(total=-10000*r["profit"]/size_nzd)


def yearly_bps(cost, turnover):
    """Yearly drag when `turnover` round trips of the whole account happen in a year."""
    return cost*turnover


# Invented fee levels to show the shape of the problem. They describe no real broker.
DEMO = tuple(dict(zip(FIELDS, (1, name, "2026-01-01", "invented for the demo", each, *fees), strict=True)) for name, each, fees in (
    ("Free trades, dear conversion", True, ("0", "0", "0", "0", "50")),
    ("Small minimum, cheap conversion", True, ("0", "0.005", "0", "1", "2")),
    ("Keeps USD between trades", False, ("0", "0.005", "0", "1", "50"))))


def table(schedules, sizes, price, rate):
    rows = [("Fee schedule", "Position NZD", "Trading", "Commission", "Conversion", "Round trip bp", "Yearly at 4 round trips")]
    for fees in schedules:
        for size in sizes:
            c = cost_bps(fees, size, price, rate)
            rows.append((fees["name"], f"{float(size):,.0f}", *(f"{float(c[k]):.1f}" for k in ("trading", "commission", "conversion", "total")),
                         f"{float(yearly_bps(c['total'], 4))/100:.2f}%"))
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Invented fee schedules")
    mode.add_argument("--fees", metavar="FILE", help="Your own fee schedule as JSON. Keep it out of Git")
    mode.add_argument("--template", action="store_true", help="Print a blank fee schedule to fill in")
    parser.add_argument("--size-nzd", default="500,2000,10000", help="Position sizes in NZD, separated by commas")
    parser.add_argument("--price", default="50", help="Share price in USD")
    parser.add_argument("--rate", help="USD for one NZD. You supply it, and AEGIS does not fetch it")
    args = parser.parse_args(argv)
    if args.template:
        print(json.dumps(dict(zip(FIELDS, (1, "My broker", "YYYY-MM-DD", "Fee page and the date you read it", True,
                                           *("0",)*len(FEES)), strict=True)), indent=1))
        return 0
    try:
        if args.fees and not args.rate:
            raise ValueError("Give --rate, the USD you get for one NZD")
        if args.demo:
            schedules = [schedule(d) for d in DEMO]
        else:
            path = Path(args.fees).expanduser()
            if path.stat().st_size > 16384:
                raise ValueError("Fee schedule is too large")
            schedules = [schedule(json.loads(path.read_text()))]
        sizes = [number(s.strip(), "position size") for s in args.size_nzd.split(",")]
        rate, price = number(args.rate or "0.6", "rate"), number(args.price, "price")
        rows = table(schedules, sizes, price, rate)
    except (ValueError, TypeError, OSError) as exc:
        print(f"Account costs stopped · {exc}", file=sys.stderr)
        return 1
    print("AEGIS · Round-trip cost for a New Zealand dollar account · basis points of the position")
    print("INVENTED FEES AND RATE · not a real broker" if args.demo else
          f"{schedules[0]['source']} · effective {schedules[0]['effective']} · rate {args.rate} is yours")
    aligned(rows)
    print(f"Trading is the {float(TRADING_BPS):g} bp spread and slippage AEGIS already assumes. The rest is on top of it.")
    print("Long trades only. No tax, margin or currency move. Check your own broker's current fees.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
