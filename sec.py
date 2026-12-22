"""Explicit SEC EDGAR imports. Join recent submissions to USD facts by exact accession."""
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
import re
import time

import feeds
from news import stamp
import snapshots

SOURCE = "sec-edgar"
CIKS = {"NVDA": 1045810, "AMD": 2488, "AAPL": 320193, "SOFI": 1818874,
        "CLF": 764065, "JPM": 19617, "LMT": 936468}
FORMS = {"8-K", "10-Q", "10-K", "8-K/A", "10-Q/A", "10-K/A", "NT 10-Q", "NT 10-K"}
COLUMNS = ("form", "accessionNumber", "filingDate", "reportDate", "acceptanceDateTime", "items")
TAGS = {
    "revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss",),
}


def symbols(selection):
    names = [s.strip().upper() for s in (selection or "").split(",")]
    if not set(names) <= CIKS.keys() or len(names) != len(set(names)):
        raise ValueError("SEC refresh needs unique company symbols from " + ", ".join(CIKS))
    return names


def _issuer(data, symbol):
    cik = data["cik"]
    if not re.fullmatch("[0-9]{1,10}", str(cik)) or int(cik) != CIKS[symbol]:
        raise ValueError("CIK mismatch")


def _date(value):
    day = date.fromisoformat(value)
    if str(day) != value:
        raise ValueError
    return day


def submissions(data, symbol):
    _issuer(data, symbol)
    if not isinstance(data["tickers"], list) or symbol not in data["tickers"]:
        raise ValueError("Ticker mismatch")
    recent = data["filings"]["recent"]
    columns = [recent[k] for k in COLUMNS]
    if not all(isinstance(col, list) and 0 < len(col) <= 10000 for col in columns):
        raise ValueError("Invalid SEC columns")
    filings = {}
    for form, accession, filed, period, accepted, items in zip(*columns, strict=True):
        if form not in FORMS:
            continue
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession) or accession in filings:
            raise ValueError("Invalid accession")
        _date(filed)
        if period:
            if _date(period) > _date(filed) and form.startswith("10-"):
                raise ValueError("Report period ends after filing")
        elif form.startswith("10-"):
            raise ValueError("Missing financial period")
        when = stamp(accepted)
        codes = [part.strip() for part in (items or "").split(",") if part.strip()]
        if not all(re.fullmatch(r"[0-9]{1,2}\.[0-9]{2}", part) for part in codes):
            raise ValueError("Invalid item code")
        filings[accession] = dict(accession=accession, form=form, filed=filed, period=period or None,
                                  accepted=when.isoformat(), items=codes, metrics={})
    if not filings:
        raise ValueError("No supported forms")
    return filings


def _period_values(rows, filing):
    """Exclude YTD totals from quarterly reports and suppress ambiguous periods or values."""
    end = _date(filing["period"])
    low, high = (350, 380) if filing["form"].startswith("10-K") else (80, 100)
    candidates = set()
    for row in rows:
        if not row.get("start") or row.get("form") != filing["form"] or row.get("filed") != filing["filed"]:
            continue
        start, finish = _date(row["start"]), _date(row["end"])
        value = row["val"]
        if type(value) not in (int, Decimal) or abs(value) > 10**18 or int(value) != value:
            continue
        if low <= (finish - start).days + 1 <= high:
            candidates.add((start, finish, int(value)))
    current = [c for c in candidates if c[1] == end]
    if len(current) != 1:
        return None
    start, _, value = current[0]
    result = dict(start=str(start), end=str(end), value=value, unit="USD")
    prior = [c for c in candidates if 350 <= (end - c[1]).days <= 380
             and 350 <= (start - c[0]).days <= 380 and abs((end-start).days - (c[1]-c[0]).days) <= 7]
    if len(prior) == 1:
        a, b, previous = prior[0]
        result.update(prior_start=str(a), prior_end=str(b), prior_value=previous)
        if previous > 0:
            result["yoy_pct"] = round(100 * (value - previous) / previous, 2)
    return result


def add_facts(filings, data, symbol):
    _issuer(data, symbol)
    taxonomy = data["facts"]["us-gaap"]
    for label, names in TAGS.items():
        for tag in names:
            by_accession = defaultdict(list)
            for row in taxonomy.get(tag, {}).get("units", {}).get("USD", []):
                accession = row["accn"]
                if accession in filings and filings[accession]["form"].startswith("10-"):
                    by_accession[accession].append(row)
            for accession, rows in by_accession.items():
                filing = filings[accession]
                if label not in filing["metrics"] and (metric := _period_values(rows, filing)):
                    filing["metrics"][label] = dict(metric, tag=tag)


def collect(names, contact, *, now=None, pause=time.sleep):
    """All requests must succeed before saving. Delay between requests, including across issuers."""
    if not names or not set(names) <= CIKS.keys() or not feeds.CONTACT.fullmatch(contact):
        raise ValueError("Expected company symbols and a contact email for the SEC")
    issuers = {}
    for symbol in names:
        cik = CIKS[symbol]
        def request(endpoint):
            path = f"/{endpoint}/CIK{cik:010d}.json"
            return feeds.decode(feeds.download(feeds.SEC_HOST, path, sec_contact=contact))

        try:
            if issuers:
                pause(0.25)
            records = submissions(request("submissions"), symbol)
            pause(0.25)
            add_facts(records, request("api/xbrl/companyfacts"), symbol)
        except feeds.FeedError as exc:
            raise feeds.FeedError(f"SEC {symbol} refresh stopped. No run saved. {exc}") from None
        except (TypeError, ValueError, KeyError, AttributeError, ArithmeticError, RecursionError):
            raise feeds.FeedError(f"Invalid SEC data for {symbol}. No run saved.") from None
        issuers[symbol] = dict(cik=cik, filings=sorted(records.values(), key=lambda f: stamp(f["accepted"])))
    captured = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    if any(stamp(f["accepted"]) > captured for issuer in issuers.values() for f in issuer["filings"]):
        raise ValueError("SEC acceptance after snapshot time. Check clock. No run saved.")
    return dict(schema=1, source=SOURCE, captured=captured.isoformat(), issuers=issuers,
                includes_late_notices=True)


def load(root, run, now):
    try:
        number, saved = snapshots.load(SOURCE, None if run == "latest" else int(run), root)
        if stamp(saved["captured"]) > now or not saved["issuers"]:
            raise ValueError
        for symbol, issuer in saved["issuers"].items():
            _issuer(issuer, symbol)
            for f in issuer["filings"]:
                if (f["form"] not in FORMS or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", f["accession"])
                        or stamp(f["accepted"]) > stamp(saved["captured"])):
                    raise ValueError
                _date(f["filed"])
                if f["period"]:
                    _date(f["period"])
                if not all(re.fullmatch(r"[0-9]{1,2}\.[0-9]{2}", k) for k in f["items"]):
                    raise ValueError
                for label, metric in f["metrics"].items():
                    if (metric["tag"] not in TAGS[label] or metric["unit"] != "USD"
                            or metric["end"] != f["period"] or type(metric["value"]) is not int):
                        raise ValueError
                    _date(metric["start"])
                    if "prior_value" in metric:
                        _date(metric["prior_start"])
                        _date(metric["prior_end"])
                        if type(metric["prior_value"]) is not int:
                            raise ValueError
        return dict(saved, run=number)
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        raise ValueError("No valid SEC snapshot. Check --sec ID or run sec-refresh.") from None
