"""Optional loopback-only editorial selection. Never render model-generated text."""
from http.client import HTTPConnection, HTTPException
import json
import re


def _post(path, payload):
    client = HTTPConnection("127.0.0.1", 11434, timeout=30)
    try:
        client.request("POST", path, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError
        raw = response.read(1024*1024+1)
        if len(raw) > 1024*1024:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict) or "error" in data:
            raise ValueError
        return data
    finally:
        client.close()


def _angles(story):
    angles = {"market": "How much of the next move is shared by the broader market? Compare the stock with SPY over the same hours.",
              "history": "How often did similar sessions occur? Check the sample size before drawing a conclusion."}
    kinds = {item["kind"] for item in story["timeline"]}
    if "news" in kinds:
        angles["news"] = "What did the issuer confirm, and what remains a report? Compare the timestamps before interpreting the move."
    if story["topic"] == "leadership":
        angles["leadership"] = "Did management change its guidance or capital spending plans? Those would speak to earnings beyond the initial reaction."
    if story["topic"] == "security":
        angles["security"] = "Is there a disclosed loss or disruption? Separate direct operating costs from broader sector volatility."
    questions = {
        "results": "Did operating income keep pace with sales? Check the margin bridge and management’s guidance.",
        "partnership": "Which milestones turn this agreement into revenue? Look for delivery dates, cancellation terms and payment commitments.",
        "energy": "Who absorbs higher input costs? Check hedges and the timing of customer price resets.",
        "rates": "How much debt needs refinancing in the next year, and what rate did the company pay before?",
        "regulation": "Which products and geographic markets fall within the rule, and when does it take effect?",
        "analyst": "Which assumption changed in the analyst’s estimate? Check volume, margin and valuation separately.",
        "split": "Which share count and ex-date apply to each price in the comparison?",
    }
    if story["topic"] in questions:
        angles[story["topic"]] = questions[story["topic"]]
    return angles


def choose(model, stories):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}(?::[A-Za-z0-9._-]{1,64})?", model) or "cloud" in model.lower():
        raise ValueError("Use a local Ollama model name, optionally followed by its tag")
    if not stories:
        return dict(status="no story")
    story = stories[0]
    angles = _angles(story)
    try:
        info = _post("/api/show", {"model": model})
        if (info.get("remote_host") or info.get("remote_model") or not isinstance(info.get("model_info"), dict)
                or not info["model_info"].get("general.architecture")):
            raise ValueError
        # Explicit allowlist. No position information, private notes, URLs or raw article text.
        context = dict(headline=story["headline"], topic=story["topic"],
                       evidence=[entry["kind"] for entry in story["timeline"]],
                       history=story["tendency"], questions=angles)
        schema = dict(type="object", properties={"angle": dict(type="string", enum=list(angles))},
                      required=["angle"], additionalProperties=False)
        result = _post("/api/generate", dict(model=model, stream=False, format=schema,
                       prompt="Pick the most useful follow-up question for the lead story. Return its key as angle. "
                       + json.dumps(context), options=dict(temperature=0, num_predict=64)))
        choice = json.loads(result["response"])
        if (result.get("done") is not True or not isinstance(choice, dict) or set(choice) != {"angle"}
                or choice["angle"] not in angles):
            raise ValueError
        return dict(status="selected", symbol=story["symbol"], angle=choice["angle"], question=angles[choice["angle"]])
    except (OSError, HTTPException, KeyError, ValueError, TypeError, RecursionError, OverflowError):
        return dict(status="unavailable")
