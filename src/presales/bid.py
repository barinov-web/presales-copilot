"""Step 3: tender facts and scope (model), price (code), and the go/no-go checklist (code only).

The go/no-go is not a model's opinion and not a "win probability". It is a list of checks, each pointing
at requirement ids: knock-outs (something mandatory we cannot meet), conditions (something a person must
settle before bidding) and questions for the buyer. The recommendation follows from the list; the decision
is always recorded as "pending: a person decides".
"""

from __future__ import annotations

import re
import statistics
from datetime import date

from .docview import load_view
from .extract import prompt
from .kb import load_references, months_between
from .pricing import quote

COMPONENTS = ["portal_platform", "e_service", "ai_assistant", "ai_language", "integration", "crm_integration",
              "sso", "data_migration", "accessibility_audit", "analytics_dashboard", "training", "maintenance",
              "hosting", "telephony_ivr", "mobile_app", "other"]


def _ref(extra: dict | None = None) -> dict:
    props = {"ids": {"type": "array", "items": {"type": "string"}}, "as_written": {"type": "string"}}
    req = ["ids", "as_written"]
    for k, v in (extra or {}).items():
        props[k] = v
        req.append(k)
    return {"anyOf": [{"type": "null"}, {"type": "object", "properties": props, "required": req,
                                         "additionalProperties": False}]}


NUM = {"type": ["number", "null"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "deadline": _ref({"date": {"type": ["string", "null"]}}),
        "offer_validity_days": _ref({"days": NUM}),
        "wadium": _ref({"amount": NUM, "currency": {"type": ["string", "null"]}}),
        "signature": _ref(),
        "budget": _ref({"amount": NUM, "currency": {"type": ["string", "null"], "enum": ["PLN", "EUR", None]},
                        "gross": {"type": ["boolean", "null"]}}),
        "go_live": _ref({"months": NUM}),
        "criteria": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "weight": {"type": "number"},
            "unit": {"type": "string", "enum": ["percent", "points"]}, "id": {"type": "string"}},
            "required": ["name", "weight", "unit", "id"], "additionalProperties": False}},
        "contradictions": {"type": "array", "items": {"type": "object", "properties": {
            "ids": {"type": "array", "items": {"type": "string"}},
            "quotes": {"type": "array", "items": {"type": "string"}}, "what": {"type": "string"}},
            "required": ["ids", "quotes", "what"], "additionalProperties": False}},
        "scope": {"type": "array", "items": {"type": "object", "properties": {
            "component": {"type": "string", "enum": COMPONENTS}, "quantity": {"type": "number"},
            "basis": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}},
            "note": {"type": "string"}},
            "required": ["component", "quantity", "basis", "ids", "note"], "additionalProperties": False}},
    },
    "required": ["deadline", "offer_validity_days", "wadium", "signature", "budget", "go_live", "criteria",
                 "contradictions", "scope"],
    "additionalProperties": False,
}


MONEY_OR_BUDGET = re.compile(r"\d[\d\s.,]*\s?(?:zł|pln|eur|euro|€)\b|budżet|budget|kwot[aęy] przeznaczon|przeznaczy",
                             re.IGNORECASE)


DURATION = re.compile(r"(\d+)\s*(weeks?|tygodni\w*|tydzie\w*|days?|dni)\b", re.IGNORECASE)


def tender_facts(doc_id: str, reqs: list[dict], ask, company: str) -> dict:
    """Facts come from the requirements plus, found by code, the other lines that name money or a budget
    (a budget sentence is not a requirement, so the extraction step rightly leaves it out)."""
    lines = "\n".join(f"[{r['id']}] ({r['type']}) {r['quote']}" for r in reqs)
    # whole lines, also when a requirement quotes part of the same paragraph
    extra = [ln for ln in load_view(doc_id).lines if MONEY_OR_BUDGET.search(ln.text)]
    other = "\n".join(f"[{ln.id}] {ln.text}" for ln in extra)
    user = f"Tender {doc_id}. Requirements:\n{lines}"
    if other:
        user += ("\n\nFull lines of the tender that name money or a budget (ids are line ids):\n"
                 + other)
    facts = ask(prompt("facts", company), user, SCHEMA, f"{doc_id}/facts")
    gl = facts.get("go_live")
    if gl and gl.get("months") is None:  # "8 weeks", "90 dni": convert by code, not by the model
        m = DURATION.search(gl.get("as_written") or "")
        if m:
            n = float(m.group(1))
            per_month = 30.44 / 7 if m.group(2).lower().startswith(("week", "tydz", "tygod")) else 30.44
            facts["go_live"] = {**gl, "months": round(n / per_month, 1), "months_by": "code"}
    return facts


def price(facts: dict, public: bool) -> dict:
    scope = [{"component": s["component"], "quantity": s["quantity"], "basis": s["basis"], "rids": s["ids"]}
             for s in facts["scope"]]
    return quote(scope, facts.get("budget"), public=public)


def past_durations(tag: str = "portal") -> list[float]:
    out = []
    for r in load_references():
        if tag in r["scope_tags"] and r.get("completed") and r.get("start"):
            out.append(months_between(date.fromisoformat(r["start"]), date.fromisoformat(r["completed"])))
    return out


CERT_WORDS = re.compile(r"\b(ISO|SOC ?2|certyfika\w*|certificat\w*|clearance|poświadczeni\w* bezpieczeństwa)",
                        re.IGNORECASE)


def go_no_go(doc: dict, reqs: list[dict], answers: list[dict], facts: dict, priced: dict) -> dict:
    by_id = {r["id"]: r for r in reqs}
    knockouts, conditions, questions, notes = [], [], [], []
    for a in answers:
        r = by_id[a["id"]]
        mandatory = r["type"] in ("mandatory", "formal", "unclear")
        if a["status"] == "not_comply" and r["type"] == "unclear":
            # we cannot meet it, but the tender does not say it is required: ask before giving up
            questions.append({"ids": [a["id"]], "text": f"We do not meet this; is it required or only scored? "
                                                       f"{r['summary_en']}"})
        elif a["status"] == "not_comply" and mandatory:
            hard = bool(a.get("reference_check")) or bool(CERT_WORDS.search(r["quote"]))
            knockouts.append({"ids": [a["id"]], "hard": hard,
                              "text": f"Mandatory requirement not met: {r['summary_en']}"
                              + (" (experience counted by code)" if a.get("reference_check") else "")
                              + (" — cannot be fixed before the deadline" if hard else
                                 " — may be closable (extra scope or cost, a partner, or negotiation); "
                                 "a person decides")})
        elif a["status"] == "expert" and mandatory:
            conditions.append({"ids": [a["id"]], "text": f"Answer needed from {a['owner'] or 'an expert'}: "
                                                        f"{r['summary_en']}"})
        elif a["status"] == "partial" and mandatory:
            gap = ("experience counted by code is short: a partner's projects may close the gap"
                   if a.get("reference_check") else "decide how to close the gap")
            conditions.append({"ids": [a["id"]], "text": f"Only partly met, {gap}: {r['summary_en']}"})
        rc = a.get("reference_check")
        if rc and not rc["met"] and not mandatory:
            conditions.append({"ids": [a["id"]], "text": "Experience condition not met by our completed projects "
                                                        "(counted by code): find a partner or skip"})
    for f in priced["flags"]:
        if f["kind"] == "budget_below_floor":
            knockouts.append({"ids": facts["budget"]["ids"] if facts.get("budget") else [], "hard": True,
                              "text": "The buyer's budget is under our price floor: rescope or do not bid"})
        elif f["kind"] in ("ask_human", "below_floor"):
            ids = [i for ln in priced["lines"] if ln["component"] in f.get("components", []) for i in ln["rids"]]
            conditions.append({"ids": ids, "text": f["text"]})
        elif f["kind"] == "abnormally_low":
            notes.append({"ids": facts["budget"]["ids"] if facts.get("budget") else [], "text": f["text"]})
        elif f["kind"] == "budget_unclear":
            questions.append({"ids": facts["budget"]["ids"] if facts.get("budget") else [], "text": f["text"]})
    crit = facts.get("criteria", [])
    pct = [c for c in crit if c["unit"] == "percent"]
    if pct:
        total = sum(c["weight"] for c in pct)
        if abs(total - 100) > 0.01:
            questions.append({"ids": [c["id"] for c in pct],
                              "text": f"Criteria weights add up to {total:g}%, not 100%: ask the buyer"})
        price_w = [c for c in pct if c["name"].strip().lower() in ("cena", "price", "total price", "cena oferty")
                   or c["name"].strip().lower().startswith(("cena", "price"))]
        if doc["kind"] == "public" and price_w and price_w[0]["weight"] > 60:
            questions.append({"ids": [price_w[0]["id"]], "text": (
                f"Price weighs {price_w[0]['weight']:g}%. A public buyer under art. 4 pkt 1-2 Pzp may give price "
                "more than 60% only if the description of the order sets quality requirements for its main "
                "elements (art. 246 Pzp): check the OPZ, or ask the buyer")})
    for c in facts.get("contradictions", []):
        questions.append({"ids": c["ids"], "text": f"The tender contradicts itself: {c['what']}"})
    gl = facts.get("go_live")
    durations = past_durations()
    if gl and gl.get("months") and durations:
        med = statistics.median(durations)
        if gl["months"] < 0.6 * med:
            conditions.append({"ids": gl["ids"], "text": (
                f"Delivery time {gl['months']:g} months vs a median of {med:.0f} months on our past portal "
                "projects: propose a phased plan or a later date")})
    if doc.get("hidden_text"):
        notes.append({"ids": [], "text": f"Invisible text in the PDF ({len(doc['hidden_text'])} "
                                         "block(s)) was kept away from the model; read it"})
    if doc.get("injections"):
        notes.append({"ids": [], "text": f"{len(doc['injections'])} instruction(s) aimed at AI tools found in the "
                                         "text; ignored"})
    if doc.get("unreviewed"):
        notes.append({"ids": [], "text": f"{doc['unreviewed']} line(s) with obligation words are not linked to "
                                         "any requirement: read them"})
    rec = "NO-GO" if knockouts else ("GO WITH CONDITIONS" if conditions or questions else "GO")
    return {"recommendation": rec, "decision": "pending: a person decides", "knockouts": knockouts,
            "conditions": conditions, "questions_for_buyer": questions, "notes": notes,
            "inputs": {"past_portal_project_months": [round(d, 1) for d in durations]}}
