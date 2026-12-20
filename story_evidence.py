"""Order selected evidence by its own clock. Preserve provenance and uncertainty."""
from datetime import datetime

from aegis import NY
from news_relevance import mentions


def local_time(value):
    return datetime.fromisoformat(value).astimezone(NY).strftime("%d %b %H:%M %Z")


def news_source(n):
    basis = "headline and summary" if n.get("summary") else "headline"
    return dict(label=f"{n['source']} #{n['id']} · {n['timing']} · {basis} · updated {local_time(n['updated_at'])}",
                url=n["url"])


def _news(n):
    headline = n["headline"]
    summary = n.get("summary", "")
    content = headline + " " + summary
    timing = " (retrieved later)" if n["timing"] == "retrospective" else ""
    index = " on the underlying index" if n["relevance"] == "index_context" else ""
    revised = "revised an earlier story" if n["revision"] else "reported"
    text = f"{n['source']} {revised}{index}{timing} — “{headline}”"
    # Quote only a complete, short abstract. Never cut away a qualification.
    extra = summary if summary.casefold().rstrip(".") != headline.casefold().rstrip(".") else ""
    if extra and len(extra) <= 240:
        text += f" Provider summary — “{extra}”"
        extra = ""
    if mentions(r"den(?:y|ies|ied|ial)|refut(?:es?|ed)|disput(?:es?|ed)|unconfirmed|"
                r"no (?:deal|agreement|decision)|has not confirmed", content):
        qualifier = "contested"
        text += " This account includes a denial or qualification."
    elif mentions(r"push(?:es|ing)? for|propos(?:es?|als?|ed)|in talks|consider(?:s|ing)|"
                  r"pending approval|seeking approval|subject to approval|could|may (?:be|have|face|need)", content):
        qualifier = "tentative"
        text += " The wording signals a possibility. The outcome needs separate evidence."
    else:
        qualifier = "reported"
    return dict(at=n["updated_at"], kind="news", label="News update", text=text,
                qualifier=qualifier, sources=[news_source(n)], summary_used=bool(summary),
                extended_summary=extra)


def _research(event, after):
    sources = sorted(event["sources"], key=lambda s: datetime.fromisoformat(s["available_at"]))
    first = sources[0]
    status = event["status"]
    claim = event["claim"]
    if status == "disputed":
        # A later dispute must not appear to have been known at first publication.
        first = next(s for s in sources if s["stance"] == "disputes")
        label = "Disputed research"
        text = f"The claim remains unresolved. “{claim}”"
    elif event["link"] == "thematic":
        label = "Broader context"
        text = f"{claim} The link is thematic."
    elif status == "primary":
        first = next(s for s in sources if s["kind"] == "primary")
        label, text = "Primary source", claim
    elif status == "multiple_origins":
        label = "First report"
        text = f"{claim} By the cutoff, the research file cited {event['origins']} reporting groups."
    else:
        label, text = "Single report", f"{first['origin']} reported the following. “{claim}”"
    if datetime.fromisoformat(first["available_at"]) <= after:
        # An older claim can reappear when another source arrives in this window.
        first = next(s for s in sources if datetime.fromisoformat(s["available_at"]) > after)
        label = "Research update"
        text = "A new source covers an earlier claim. " + text
    links = [dict(label=f"{s['origin']} · {s['stance']} · {local_time(s['available_at'])}",
                  url=s["url"]) for s in sources]
    return dict(at=first["available_at"], kind="research", label=label, text=text,
                qualifier=status, sources=links)


def _filing(f):
    items = ", ".join(f["item_labels"])
    text = f"EDGAR accepted Form {f['form']}."
    if items:
        text += f" It lists {items}."
    if "5.02" in f["items"]:
        text += " The item code alone cannot establish who changed roles or when."
    return dict(at=f["accepted"], kind="sec", label="SEC acceptance", text=text,
                qualifier="metadata", sources=[dict(label=f"{f['form']} · {f['accession']}", url=f["url"])])


def timeline(row, morning, topic, classify, after):
    """Select within the already filtered window, then sequence across time zones."""
    start = datetime.fromisoformat(after)
    entries = [_research(m, start) for m in row.get("research", [])[:2]]
    stories = row.get("news", {}).get("stories", [])
    if topic:
        stories = sorted(stories, key=lambda n: classify(n) != topic)
    entries.extend(_news(n) for n in stories[:1 if morning and entries else 2])
    filings = row.get("sec", {}).get("events", [])
    item = {"leadership": "5.02", "results": "2.02"}.get(topic)
    if filings:
        filing = next((f for f in filings if item in f["items"]), filings[0])
        entries.append(_filing(filing))
    entries.sort(key=lambda e: datetime.fromisoformat(e["at"]))
    for entry in entries:
        entry["local"] = local_time(entry["at"])
    return entries
