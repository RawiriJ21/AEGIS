"""Conservative headline checks for the small US watchlist. Never establish causality."""
import re

from feeds import UNIVERSE

# A provider tag alone is not an instrument identifier. Require extra context for ETFs.
NAMES = {
    "NVDA": r"nvidia",
    "AMD": r"advanced micro devices",
    "AAPL": r"apple",
    "JPM": r"j\.?\s*p\.?\s*morgan(?: chase)?",
    "CLF": r"cleveland[- ]cliffs",
    "SOFI": r"sofi",
    "LMT": r"lockheed martin",
    "SPY": r"spdr s&p 500(?: etf)? trust|spdr spy",
    "QQQ": r"invesco qqq",
    "IWM": r"ishares russell 2000",
}
INDEX = {"SPY": r"s&p[- ]?500", "QQQ": r"nasdaq[- ]?100", "IWM": r"russell[- ]?2000"}


def mentions(pattern, headline):
    return re.search(r"\b(?:" + pattern + r")\b", headline, re.I) is not None


def relevance(symbol, headline):
    if symbol not in UNIVERSE or symbol not in NAMES:
        return "tag_only"
    if symbol == "QQQ" and mentions(r"questcorp|cse\s*:\s*qqq|qqq\.cn", headline):
        return "symbol_conflict"
    if mentions(NAMES[symbol], headline):
        return "named"
    if symbol in INDEX:
        if mentions(rf"{symbol} (?:etf|trust)|(?:etf|nasdaq:|nyse arca:)\s*{symbol}", headline):
            return "named"
        if mentions(INDEX[symbol], headline):
            return "index_context"
    elif re.search(rf"\b{symbol}\b", headline):
        return "named"
    return "tag_only"


# Rank the event described, not a person's title or the direction of the price move.
# A reported proposal is not evidence that the action took effect.
ROLE = r"(?:ceo|cfo|chief executive|chief financial officer)"
REINSTATE = r"reinstat(?:e|es|ed|ing|ement)"
TOPICS = (
    ("split", r"(?:stock|share|reverse) split|split ratio",
     "Check the split ratio and effective date before interpreting the raw price move."),
    ("leadership", rf"leadership (?:change|transition)|{ROLE} .{{0,60}}{REINSTATE}|"
                   rf"(?:{REINSTATE}|appoints?|names?|returns? as|steps? down as|resigns? as|ousts?) .{{0,80}}{ROLE}|"
                   rf"{ROLE} .{{0,40}}(?:resigns?|steps? down)",
     "A leadership decision could change expectations. Check whether it was proposed, approved or denied "
     "and when it took effect."),
    ("results", r"earnings|eps|guidance|revenue|profits?|margins?",
     "An outlook change could shift expected cash flows. Compare guidance and margins with the prior filing."),
    ("regulation", r"export controls?|regulatory|sanctions?|investigation",
     "Check the scope and effective date of any restriction before estimating its impact on sales."),
    ("analyst", r"price targets?|upgrades?|downgrades?",
     "Compare the analyst's assumptions with company guidance. A target revision does not change reported results."),
    ("energy", r"oil|crude|brent|shipping|tanker",
     "Higher input costs could squeeze margins, while producers may benefit. Check actual fuel exposure and oil prices."),
    ("rates", r"yields?|fed|interest rates?|inflation|gold",
     "A rate shock could change valuations. Check Treasury yields and the dollar against the timing of the move."),
)
PROMPTS = {topic: prompt for topic, _, prompt in TOPICS}


def classify(symbol, headline):
    link = relevance(symbol, headline)
    if link == "named":
        for topic, pattern, _ in TOPICS:
            if mentions(pattern, headline):
                return link, topic
    return link, None


def priority(story):
    # First prefer material captured by the cutoff. Use recency only to break ties.
    return (story["timing"] == "observed", story["relevance"] == "named",
            story["topic"] is not None, story["updated_at"], story["id"])
