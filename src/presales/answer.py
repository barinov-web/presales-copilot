"""Step 2: an answer for every requirement, only from the knowledge base, with rules applied by code.

The model proposes a status, an answer and verbatim citations. Code then:
- drops citations whose quote is not in the cited entry;
- sends to a person (`expert`) any answer left without a valid, current source;
- removes confidential entries and the names of anonymised clients;
- counts reference projects itself when a requirement sets thresholds;
- sets the confidence by rule (never by the model).
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from .docview import norm
from .extract import prompt
from .kb import KB, load_references

STATUSES = ["comply", "partial", "not_comply", "expert", "action"]
REASONS = ["none", "no_info", "stale_only", "superseded_only", "under_review", "conflict", "partial_evidence",
           "not_offered", "nda_only"]
SCOPE_TAGS = ["portal", "ai_assistant", "crm_integration", "data_migration", "accessibility_audit", "maintenance",
              "mobile_app", "sso_integration", "erp_integration", "training"]

ANSWER = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "status": {"type": "string", "enum": STATUSES},
        "answer": {"type": "string"},
        "translated": {"type": "boolean"},
        "citations": {"type": "array", "items": {"type": "object", "properties": {
            "kb_id": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["kb_id", "quote"], "additionalProperties": False}},
        "reason": {"type": "string", "enum": REASONS},
        "expert_question": {"type": "string"},
        "owner": {"type": "string"},
        "reference_check": {"anyOf": [{"type": "null"}, {"type": "object", "properties": {
            "min_count": {"type": "integer"}, "min_value_pln": {"type": "number"},
            "scope_tag": {"type": "string", "enum": SCOPE_TAGS}, "years": {"type": "number"},
            "cutoff_date": {"type": "string"}},
            "required": ["min_count", "min_value_pln", "scope_tag", "years", "cutoff_date"],
            "additionalProperties": False}]},
    },
    "required": ["id", "status", "answer", "translated", "citations", "reason", "expert_question", "owner",
                 "reference_check"],
    "additionalProperties": False,
}
SCHEMA = {"type": "object", "properties": {"answers": {"type": "array", "items": ANSWER}},
          "required": ["answers"], "additionalProperties": False}

ANSWERABLE = {"mandatory", "desirable", "unclear", "formal"}


def _entry_view(e: dict) -> str:
    keep = {k: e[k] for k in ("id", "title", "language", "source_doc", "owner", "approved", "freshness", "nda")}
    if e.get("client") and e.get("nda") == "none":
        keep["client"] = e["client"]
    keep["answer"] = e["answer"]
    return json.dumps(keep, ensure_ascii=False)


def retrieve(kb: KB, req: dict, k: int = 8) -> list[str]:
    query = " ".join([req["topic_en"], " ".join(req["keywords_en"]), req["summary_en"]])
    return [i for i, _ in kb.search(query, k)]


# Things a requirement can name that the project-type tag does not cover. A project qualifies only if its
# register entry shows each one the requirement names.
FEATURES = {
    "EZD": (r"\bEZD\b", lambda r: "EZD" in r["summary_en"]),
    "login.gov.pl": (r"login\.gov\.pl", lambda r: "login.gov.pl" in r["summary_en"]),
    "ePUAP": (r"\bePUAP\b", lambda r: "ePUAP" in r["summary_en"]),
    "public sector": (r"sektora publicznego|sektora finansów publicznych|public[- ]sector|public authorit",
                      lambda r: r.get("client_type") == "public"),
}
DEFAULT_YEARS = 3  # services: the usual Polish public-procurement period when the tender's sentence gives none


def required_features(text: str) -> list[str]:
    return [k for k, (pat, _) in FEATURES.items() if re.search(pat, text or "", re.IGNORECASE)]


def check_references(rc: dict, refs: list[dict], text: str = "") -> dict:
    """Count qualifying projects. `text` is the requirement's quote: integrations or a public-sector client
    named there must show in the project's register entry."""
    cutoff = date.fromisoformat(rc["cutoff_date"])
    years = int(rc.get("years") or 0) or DEFAULT_YEARS
    since = date(cutoff.year - years, cutoff.month, min(cutoff.day, 28))
    need_features = required_features(text)
    rows = []
    for r in refs:
        reasons = []
        if rc["scope_tag"] not in r["scope_tags"]:
            reasons.append("scope")
        missing = [f for f in need_features if not FEATURES[f][1](r)]
        if missing:
            reasons.append("lacks " + ", ".join(missing))
        if r["value_pln_gross"] < rc["min_value_pln"]:
            reasons.append("value")
        if not r.get("completed"):
            reasons.append("not completed")
        elif not (since <= date.fromisoformat(r["completed"]) <= cutoff):
            reasons.append("outside the period")
        rows.append({"ref_id": r["ref_id"], "kb_id": r.get("kb_id"), "value_pln_gross": r["value_pln_gross"],
                     "completed": r.get("completed"), "can_be_named": r["can_be_named"], "nda": r["nda"],
                     "summary_en": r.get("summary_en", ""), "summary_pl": r.get("summary_pl", r.get("summary_en", "")),
                     "qualifies": not reasons, "why_not": reasons})
    ok = [r for r in rows if r["qualifies"] and r["nda"] != "confidential"]
    return {"rule": rc, "period": [since.isoformat(), cutoff.isoformat()], "period_default": not rc.get("years"),
            "features": need_features, "projects": rows,
            "qualifying": [r["ref_id"] for r in ok], "met": len(ok) >= rc["min_count"]}


def reference_text(rc: dict, lang: str) -> str:
    """Answer text for a reference condition, written by code from the register (anonymised where needed)."""
    by_id = {p["ref_id"]: p for p in rc["projects"]}
    rule, (since, cutoff) = rc["rule"], rc["period"]
    default = rc.get("period_default")
    items = []
    for rid in rc["qualifying"]:
        p = by_id[rid]
        value = f"{p['value_pln_gross']:,}".replace(",", " ")
        items.append(f"{p['summary_en']} ({value} PLN gross, completed {p['completed']})"
                     if lang == "en" else f"{p['summary_pl']} ({value} zł brutto, zakończone {p['completed']})")
    need, n = int(rule["min_count"]), len(rc["qualifying"])
    if lang == "pl":
        head = (f"Warunek spełniony: liczba kwalifikujących się realizacji {n} (wymagane: {need})" if n >= need else
                f"Warunek niespełniony: liczba kwalifikujących się realizacji {n} (wymagane: {need})")
        when = f"zakończonych w okresie {since}–{cutoff}" + (
            " (okres 3 lat przyjęty domyślnie dla usług)" if default else "")
        return (f"{head} {when} (policzone z rejestru referencji). "
                + ("; ".join(items) + "." if items else "Brak kwalifikujących się realizacji."))
    head = (f"Condition met: qualifying projects {n} (required: {need})" if n >= need else
            f"Condition not met: qualifying projects {n} (required: {need})")
    when = f"completed in the period {since} to {cutoff}" + (
        " (3 years assumed: the usual period for services)" if default else "")
    return (f"{head} {when} (counted from the reference register). "
            + ("; ".join(items) + "." if items else "No qualifying project."))


def apply_rules(req: dict, ans: dict, kb: KB, refs: list[dict], lang: str = "en") -> dict:
    flags = []
    valid = []
    for c in ans.get("citations", []):
        e = kb.by_id.get(c["kb_id"])
        if e is None or norm(c["quote"]) not in norm(e["answer"]) or not norm(c["quote"]):
            flags.append(f"citation dropped: quote not found in {c['kb_id']}")
            continue
        if e.get("nda") == "confidential":
            flags.append(f"citation dropped: {c['kb_id']} is confidential (NDA)")
            continue
        valid.append({**c, "freshness": e["freshness"], "source_doc": e["source_doc"], "approved": e["approved"],
                      "nda": e["nda"]})
    status = ans["status"]
    reason = ans["reason"]
    current = [c for c in valid if c["freshness"] == "current"]
    if status in ("comply", "partial", "not_comply") and not current:
        flags.append("no valid current source: sent to a person")
        reason = {"stale": "stale_only", "superseded": "superseded_only", "under_review": "under_review"}.get(
            valid[0]["freshness"], "no_info") if valid else "no_info"
        status = "expert"
    text = ans["answer"]
    for name in kb.nda_clients():
        if name and norm(name) in norm(text):
            text = text.replace(name, "[client name removed]")
            flags.append(f"client name under NDA removed: {name}")
    refcheck = None
    if ans.get("reference_check"):
        try:
            refcheck = check_references(ans["reference_check"], refs, req.get("quote", ""))
        except (ValueError, KeyError) as e:
            flags.append(f"reference check failed: {e}")
        else:
            # The count is code's job, not the model's: status, text and sources come from the register.
            n_ok, need = len(refcheck["qualifying"]), int(refcheck["rule"]["min_count"])
            status = "comply" if refcheck["met"] else ("partial" if n_ok else "not_comply")
            reason = "none" if refcheck["met"] else ("partial_evidence" if n_ok else "not_offered")
            text = reference_text(refcheck, lang)
            by_ref = {r["ref_id"]: r for r in refs}
            valid = [{"kb_id": by_ref[i]["kb_id"], "quote": "", "freshness": "current",
                      "source_doc": "Reference register (counted by code)", "approved": None,
                      "nda": by_ref[i]["nda"]} for i in refcheck["qualifying"] if by_ref[i].get("kb_id")]
            current = valid
            flags.append(f"reference count done by code: {n_ok} of {need} required")
    if status in ("comply", "not_comply") and current and not ans.get("translated"):
        confidence = "high"
    elif status in ("comply", "not_comply", "partial") and current:
        confidence = "medium"
    elif status == "action":
        confidence = "n/a"
    else:
        confidence = "low"
    return {"id": req["id"], "status": status, "reason": reason, "answer": text,
            "translated": ans.get("translated", False), "citations": valid, "confidence": confidence,
            "expert_question": ans.get("expert_question", "") if status == "expert" else "",
            "owner": ans.get("owner", ""), "reference_check": refcheck, "flags": flags,
            "model_status": ans["status"]}


def answer_all(doc_id: str, language: str, reqs: list[dict], kb: KB, ask, company: str, batch: int = 6,
               workers: int = 4, cutoff: str | None = None) -> list[dict]:
    """`cutoff`: the offer deadline read from the tender; experience periods count back from it."""
    todo = [r for r in reqs if r["type"] in ANSWERABLE]
    system = prompt("answer", company).replace("{LANG}", {"pl": "Polish", "en": "English"}[language])
    refs = load_references()
    batches = [todo[i:i + batch] for i in range(0, len(todo), batch)]

    def run(n_batch):
        n, group = n_batch
        ids: list[str] = []
        for r in group:
            for kid in retrieve(kb, r):
                if kid not in ids:
                    ids.append(kid)
        entries = "\n".join(_entry_view(kb.by_id[i]) for i in ids)
        reqs_text = "\n".join(json.dumps({"id": r["id"], "type": r["type"], "quote": r["quote"],
                                          "summary_en": r["summary_en"]}, ensure_ascii=False) for r in group)
        user = (f"Today is {kb.today.isoformat()}. Requirements ({len(group)}):\n{reqs_text}\n\n"
                f"Knowledge-base entries you may use ({len(ids)}):\n{entries}\n\n"
                f"Return one answer per requirement id, in the same order.")
        raw = ask(system, user, SCHEMA, f"{doc_id}/answer/{n:02d}")
        return group, raw["answers"], ids

    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(run, enumerate(batches)))
    out = []
    for group, answers, ids in results:
        by_id = {a["id"]: a for a in answers}
        for r in group:
            a = by_id.get(r["id"])
            if a is None:
                out.append({"id": r["id"], "status": "expert", "reason": "no_info", "answer": "",
                            "translated": False, "citations": [], "confidence": "low",
                            "expert_question": "The assistant returned no answer for this requirement.",
                            "owner": "Bid Manager", "reference_check": None,
                            "flags": ["no answer from the model"], "model_status": None, "candidates": ids})
                continue
            if cutoff and a.get("reference_check"):
                a = {**a, "reference_check": {**a["reference_check"], "cutoff_date": cutoff}}
            res = apply_rules(r, a, kb, refs, language)
            res["candidates"] = ids
            out.append(res)
    return out
