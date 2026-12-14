"""Step 4: a call transcript -> qualification fields (MEDDPICC + budget and timeline), each with quotes.

Code checks every quote against the transcript turn with that timestamp; a field whose quotes are not
there is marked `not_verified` and must be read by a person.
"""

from __future__ import annotations

from .docview import norm
from .extract import prompt

FIELDS = ["metrics", "economic_buyer", "decision_criteria", "decision_process", "paper_process", "pain",
          "champion", "competition", "budget", "timeline"]

FIELD = {"type": "object", "properties": {
    "status": {"type": "string", "enum": ["stated", "not_stated", "unclear"]},
    "value": {"type": ["string", "null"]},
    "quotes": {"type": "array", "items": {"type": "object", "properties": {
        "t": {"type": "string"}, "text": {"type": "string"}}, "required": ["t", "text"],
        "additionalProperties": False}},
    "why": {"type": "string"}},
    "required": ["status", "value", "quotes", "why"], "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {f: FIELD for f in FIELDS}, "required": FIELDS,
          "additionalProperties": False}


def transcript_text(call: dict) -> str:
    who = {p["name"]: f"{p['name']} ({p['role']}, {'buyer' if p['side'] == 'buyer' else 'seller'})"
           for p in call["participants"]}
    return "\n".join(f"[{t['t']}] {who.get(t['speaker'], t['speaker'])}: {t['text']}" for t in call["turns"])


def analyse(call: dict, ask, company: str) -> dict:
    user = (f"Call {call['call_id']}, {call['date']}, buyer: {call['buyer']}.\n"
            f"Participants: " + "; ".join(f"{p['name']} — {p['role']} ({p['side']})" for p in call["participants"])
            + f"\n\nTranscript:\n{transcript_text(call)}")
    raw = ask(prompt("call", company), user, SCHEMA, f"{call['call_id']}/call")
    turns = call["turns"]
    out = {}
    for f in FIELDS:
        v = dict(raw[f])
        ok, bad = [], []
        for q in v["quotes"]:
            nq = norm(q["text"])
            hit = next((t for t in turns if t["t"] == q["t"] and nq and nq in norm(t["text"])), None)
            if hit is None:  # wrong timestamp: accept the quote if it is in exactly one turn
                hits = [t for t in turns if nq and nq in norm(t["text"])]
                hit = hits[0] if len(hits) == 1 else None
            (ok if hit else bad).append({"t": hit["t"] if hit else q["t"], "text": q["text"]})
        v["quotes"] = ok
        v["dropped_quotes"] = bad
        if v["status"] != "not_stated" and not ok:
            v["status_model"] = v["status"]
            v["status"] = "not_verified"
        out[f] = v
    return out
