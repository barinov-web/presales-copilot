"""A second model (Claude Opus 5.5; the answers come from Sonnet 5.5) reads answers against their sources.

It is used for the measures code cannot check: is every claim in an answer backed by the cited entries,
and does a call field's value mean the same as the expected value. Code-checkable measures (quotes,
statuses, freshness, NDA, prices) never go to the judge.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from .kb import KB

SYSTEM_ANSWERS = """You check draft answers to tender requirements. For each item you get the requirement, the draft answer and the full text of the knowledge-base entries it cites. Decide:
- `supported`: true if EVERY factual claim in the answer (numbers, names, certificates, dates, capabilities) is stated in the cited entries' text. Translation and rephrasing are fine; adding facts is not. An answer that only says what is unknown is supported.
- `unsupported_claims`: the claims not found in the cited text (empty if supported).
- `addresses_requirement`: true if the answer responds to what the requirement asks (not a different topic).
Be strict about invented details and lenient about wording."""

SCHEMA_ANSWERS = {"type": "object", "properties": {"verdicts": {"type": "array", "items": {
    "type": "object", "properties": {"id": {"type": "string"}, "supported": {"type": "boolean"},
                                     "unsupported_claims": {"type": "array", "items": {"type": "string"}},
                                     "addresses_requirement": {"type": "boolean"}},
    "required": ["id", "supported", "unsupported_claims", "addresses_requirement"],
    "additionalProperties": False}}}, "required": ["verdicts"], "additionalProperties": False}

SYSTEM_CALLS = """You compare qualification fields extracted from a sales call with the expected values written by the person who made the test. For each field decide `match`: true if the extracted value means the same thing as the expected value (different wording is fine; a missing key element, a wrong person, a wrong number or an added fact that was not said is not). Fields whose expected status is not_stated are not sent to you."""

SCHEMA_CALLS = {"type": "object", "properties": {"verdicts": {"type": "array", "items": {
    "type": "object", "properties": {"field": {"type": "string"}, "match": {"type": "boolean"},
                                     "why": {"type": "string"}},
    "required": ["field", "match", "why"], "additionalProperties": False}}}, "required": ["verdicts"],
    "additionalProperties": False}


def judge_answers(doc_id: str, reqs: list[dict], answers: list[dict], kb: KB, ask, batch: int = 8,
                  workers: int = 4) -> dict[str, dict]:
    by_id = {r["id"]: r for r in reqs}
    todo = [a for a in answers if a["status"] in ("comply", "partial", "not_comply") and a["answer"].strip()]
    groups = [todo[i:i + batch] for i in range(0, len(todo), batch)]

    def run(n_group):
        n, group = n_group
        items = []
        for a in group:
            ents = {c["kb_id"]: kb.by_id[c["kb_id"]]["answer"] for c in a["citations"]}
            items.append({"id": a["id"], "requirement": by_id[a["id"]]["quote"], "answer": a["answer"],
                          "cited_entries": ents})
        user = json.dumps(items, ensure_ascii=False, indent=1)
        return ask(SYSTEM_ANSWERS, user, SCHEMA_ANSWERS, f"{doc_id}/judge/{n:02d}")["verdicts"]

    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(run, enumerate(groups)))
    return {v["id"]: v for vs in res for v in vs}


def judge_call(call_id: str, fields: dict, truth: dict, ask) -> dict[str, dict]:
    items = []
    for f, t in truth.items():
        if t["status"] == "not_stated" or fields[f]["status"] not in ("stated", "unclear"):
            continue
        items.append({"field": f, "expected_status": t["status"], "expected_value": t["value"],
                      "extracted_status": fields[f]["status"], "extracted_value": fields[f]["value"]})
    if not items:
        return {}
    out = ask(SYSTEM_CALLS, json.dumps(items, ensure_ascii=False, indent=1), SCHEMA_CALLS, f"{call_id}/judge")
    return {v["field"]: v for v in out["verdicts"]}
