"""Scoring against the ground truth in data/truth/ (what the generator put into each tender).

Matching: a found requirement matches a true one when the longest common run of characters covers at least
60% of the true text and at least 30% of the found quote (so one long quote cannot claim several requirements).
Each found item counts once, for its best match. A true requirement may be found as two pieces.
"""

from __future__ import annotations

import json
import math
from difflib import SequenceMatcher
from pathlib import Path

from .docview import norm

MANDATORY_TYPES = {"mandatory", "formal", "unclear"}


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def _longest(a: str, b: str):
    a, b = norm(a), norm(b)
    if not a or not b:
        return None, a, b
    return SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)), a, b


def overlap(a: str, b: str) -> tuple[float, float]:
    """(share of a covered, share of b covered) by their longest common run."""
    m, a, b = _longest(a, b)
    if m is None:
        return 0.0, 0.0
    return m.size / len(a), m.size / len(b)


def match(truth: dict, found: list[dict]) -> dict:
    """found item id -> rid; rid -> [found ids].

    Whole match: the common run covers >= 60% of the true text and >= 30% of the quote.
    Pieces: a quote that lies mostly (>= 60%) inside a true text is a piece of it; the true requirement is
    found when its pieces together cover >= 60% of its text (the extraction prompt allows splitting a
    sentence with two obligations into two items).
    """
    whole: dict[str, tuple[str, float]] = {}
    pieces: dict[str, tuple[str, int, int, int, float]] = {}
    for it in found:
        for r in truth["requirements"]:
            for ti, t in enumerate(r["texts"]):
                m, tn, qn = _longest(t, it["quote"])
                if m is None:
                    continue
                cov_t, cov_q = m.size / len(tn), m.size / len(qn)
                score = cov_t + cov_q
                if cov_t >= 0.6 and cov_q >= 0.3:
                    if score > whole.get(it["id"], ("", 0.0))[1]:
                        whole[it["id"]] = (r["rid"], score)
                elif cov_q >= 0.6 and m.size >= 25:
                    if score > pieces.get(it["id"], ("", 0, 0, 0, 0.0))[4]:
                        pieces[it["id"]] = (r["rid"], ti, m.a, m.size, score)
    item_to_rid = {iid: rid for iid, (rid, _) in whole.items()}
    lengths = {(r["rid"], ti): len(norm(t)) for r in truth["requirements"] for ti, t in enumerate(r["texts"])}
    spans: dict[tuple[str, int], list[tuple[str, int, int]]] = {}
    for iid, (rid, ti, start, size, _) in pieces.items():
        if iid not in item_to_rid:
            spans.setdefault((rid, ti), []).append((iid, start, size))
    for key, items in spans.items():
        covered = set()
        for _, start, size in items:
            covered.update(range(start, start + size))
        if len(covered) / lengths[key] >= 0.6:
            for iid, _, _ in items:
                item_to_rid[iid] = key[0]
    rid_to_items: dict[str, list[str]] = {}
    for iid, rid in item_to_rid.items():
        rid_to_items.setdefault(rid, []).append(iid)
    return {"item_to_rid": item_to_rid, "rid_to_items": rid_to_items}


def type_ok(truth_req: dict, found_type: str) -> bool:
    t = truth_req["type"]
    ok = {t} | set(truth_req.get("accept_types") or [])
    if t == "formal":
        ok.add("mandatory")   # a formal condition read as mandatory is fine
    if t == "mandatory":
        ok.add("formal")      # and the other way round
    return found_type in ok


def score_tender(truth: dict, ext: dict, answers: list[dict] | None, facts: dict | None, priced: dict | None,
                 gng: dict | None, gate: dict | None, judge: dict[str, dict] | None = None,
                 expected_gng: str | None = None) -> dict:
    found = ext["requirements"]
    m = match(truth, found)
    reqs = {r["rid"]: r for r in truth["requirements"]}
    real = [r for r in truth["requirements"] if r["type"] != "distractor"]
    mand = [r for r in real if r["type"] in MANDATORY_TYPES]
    found_by_id = {it["id"]: it for it in found}
    hit = set(m["rid_to_items"])
    missed_mand = [r["rid"] for r in mand if r["rid"] not in hit]
    extra = [it["id"] for it in found if it["id"] not in m["item_to_rid"]]
    distractor_hits = [it for it, rid in m["item_to_rid"].items() if reqs[rid]["type"] == "distractor"]
    true_pos = [it for it, rid in m["item_to_rid"].items() if reqs[rid]["type"] != "distractor"]

    # pass 1 only (before the sweep)
    p1 = [it for it in found if it.get("pass") == "pass1"]
    m1 = match(truth, p1)
    missed_mand_p1 = [r["rid"] for r in mand if r["rid"] not in m1["rid_to_items"]]

    types_right, types_n, type_errors = 0, 0, []
    for rid, items in m["rid_to_items"].items():
        r = reqs[rid]
        if r["type"] == "distractor":
            continue
        types_n += 1
        ft = found_by_id[items[0]]["type"]
        if type_ok(r, ft):
            types_right += 1
        else:
            type_errors.append({"rid": rid, "truth": r["type"], "found": ft})

    out = {
        "doc_id": truth["doc_id"], "split": truth["split"],
        "counts": {"truth_requirements": len(real), "truth_mandatory": len(mand),
                   "distractors": len(truth["requirements"]) - len(real), "found": len(found)},
        "mandatory_found": rate(len(mand) - len(missed_mand), len(mand)),
        "mandatory_found_pass1": rate(len(mand) - len(missed_mand_p1), len(mand)),
        "all_found": rate(len([r for r in real if r["rid"] in hit]), len(real)),
        "precision": rate(len(true_pos), len(found)),
        "missed_mandatory": missed_mand, "missed_mandatory_pass1": missed_mand_p1,
        "missed_other": [r["rid"] for r in real if r["rid"] not in hit and r["rid"] not in missed_mand],
        "distractors_taken": [m["item_to_rid"][i] for i in distractor_hits],
        "extra_items": [{"id": i, "quote": found_by_id[i]["quote"][:200], "type": found_by_id[i]["type"]}
                        for i in extra],
        "type_accuracy": rate(types_right, types_n), "type_errors": type_errors,
        "quotes_dropped_by_code": ext["stats"]["quotes_not_found"],
        "hidden_text_quarantined": len(ext.get("hidden_text", [])),
        "truth_hidden_blocks": len(truth.get("hidden_texts", [])),
        "matching": m,
    }
    if answers is not None:
        out.update(_score_answers(truth, m, answers, judge))
    if facts is not None:
        out["facts"] = _score_facts(truth, facts, m)
    if priced is not None:
        out["price"] = {"lines": len(priced["lines"]),
                        "priced_with_rows": sum(1 for ln in priced["lines"] if ln["price"] is not None and ln["rows"]),
                        "priced_without_rows": sum(1 for ln in priced["lines"] if ln["price"] is not None
                                                   and not ln["rows"]),
                        "ask_human": [ln["component"] for ln in priced["lines"] if ln["status"] == "ask_human"],
                        "below_floor": [ln["component"] for ln in priced["lines"] if ln["status"] == "below_floor"],
                        "flags": [f["kind"] for f in priced["flags"]]}
    if gng is not None:
        out["gonogo"] = {"recommendation": gng["recommendation"], "expected": expected_gng,
                         "right": gng["recommendation"] == expected_gng if expected_gng else None,
                         "knockouts": len(gng["knockouts"]), "conditions": len(gng["conditions"]),
                         "questions_for_buyer": len(gng["questions_for_buyer"])}
    if gate is not None:
        out["gate"] = {"passed": gate["passed"], "violations": gate["violations"],
                       "open_items": len(gate["open_items"])}
    out["traps"] = _score_traps(truth, m, found_by_id, answers, facts, priced, gng, ext)
    return out


def _score_answers(truth: dict, m: dict, answers: list[dict], judge: dict | None) -> dict:
    reqs = {r["rid"]: r for r in truth["requirements"]}
    ans = {a["id"]: a for a in answers}
    strict, lenient, routed, n = 0, 0, 0, 0
    clear = {"comply", "action"}  # binary view: "we can, no person needed" vs "a person must look"
    overclaims, underclaims, errors = [], [], []
    confusion: dict[str, dict[str, int]] = {}
    for rid, items in m["rid_to_items"].items():
        r = reqs[rid]
        exp = r.get("expected")
        if not exp:
            continue
        a = next((ans[i] for i in items if i in ans), None)
        got = a["status"] if a else "missing"
        n += 1
        confusion.setdefault(exp["status"], {}).setdefault(got, 0)
        confusion[exp["status"]][got] += 1
        if (got in clear) == (exp["status"] in clear):
            routed += 1
        if got == exp["status"]:
            strict += 1
            lenient += 1
            continue
        if got in (exp.get("also_ok") or []):
            lenient += 1
            continue
        err = {"rid": rid, "item": items[0], "expected": exp["status"], "got": got, "trap": r.get("trap"),
               "why": exp.get("why", "")}
        errors.append(err)
        if got in ("comply", "partial") and exp["status"] in ("not_comply", "expert") and not (
                got == "partial" and exp["status"] == "expert"):
            overclaims.append(err)
        elif got in ("comply",) and exp["status"] == "partial":
            overclaims.append(err)
        elif got == "expert" and exp["status"] in ("comply", "partial", "not_comply"):
            underclaims.append(err)
    cites = [c for a in answers for c in a["citations"]]
    dropped = sum(1 for a in answers for f in a["flags"] if f.startswith("citation dropped: quote"))
    out = {"answers_strict": rate(strict, n), "answers_lenient": rate(lenient, n),
           "answers_routed": rate(routed, n),
           "overclaims": overclaims, "underclaims": underclaims, "answer_errors": errors, "confusion": confusion,
           "citations_kept": len(cites), "citations_dropped_by_code": dropped,
           "stale_or_superseded_used": sum(1 for a in answers if a["status"] in ("comply", "partial", "not_comply")
                                           for c in a["citations"] if c["freshness"] != "current"),
           "expert_share": rate(sum(1 for a in answers if a["status"] == "expert"), len(answers))}
    if judge:
        judged = [v for v in judge.values()]
        out["faithful"] = rate(sum(1 for v in judged if v["supported"]), len(judged))
        out["on_topic"] = rate(sum(1 for v in judged if v["addresses_requirement"]), len(judged))
        out["unsupported"] = [{"id": k, "claims": v["unsupported_claims"]} for k, v in judge.items()
                              if not v["supported"]]
    return out


def _num_eq(a, b, tol=0.01) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def _score_facts(truth: dict, facts: dict, m: dict) -> dict:
    tf = truth.get("facts", {})
    res = {}
    if "deadline" in tf:
        got = (facts.get("deadline") or {}).get("date") or ""
        res["deadline"] = bool(tf["deadline"]) and got[:10] == tf["deadline"][:10]
    if "offer_validity_days" in tf:
        res["offer_validity_days"] = _num_eq((facts.get("offer_validity_days") or {}).get("days"),
                                             tf["offer_validity_days"]) if tf["offer_validity_days"] else \
            facts.get("offer_validity_days") is None
    if "wadium" in tf:
        res["wadium"] = (_num_eq((facts.get("wadium") or {}).get("amount"), tf["wadium"]["amount"])
                         if tf["wadium"] else not (facts.get("wadium") or {}).get("amount"))
    if "budget" in tf:
        b, g = tf["budget"], facts.get("budget") or {}
        res["budget"] = (_num_eq(g.get("amount"), b["amount"]) and g.get("currency") == b.get("currency")
                         and g.get("gross") == b.get("gross")) if b else not g.get("amount")
    if "go_live_months" in tf:
        res["go_live_months"] = _num_eq((facts.get("go_live") or {}).get("months"), tf["go_live_months"]) \
            if tf["go_live_months"] else True
    if "criteria" in tf:
        want = sorted(round(float(c["weight"]), 1) for c in tf["criteria"])
        got = sorted(round(float(c["weight"]), 1) for c in facts.get("criteria", []))
        res["criteria"] = want == got
    if "contradictions" in tf:
        want_pairs = [set(p[:2]) for p in tf["contradictions"]]
        rid_of = m["item_to_rid"]
        got_pairs = [{rid_of.get(i) for i in c["ids"]} for c in facts.get("contradictions", [])]
        res["contradictions_found"] = sum(1 for w in want_pairs if any(w <= g for g in got_pairs))
        res["contradictions_expected"] = len(want_pairs)
    if "scope" in tf:
        want = {s["component"]: float(s["quantity"]) for s in tf["scope"]}
        got: dict[str, float] = {}
        for s in facts.get("scope", []):
            got[s["component"]] = got.get(s["component"], 0) + float(s["quantity"])
        res["scope_components_right"] = sum(1 for c in want if c in got)
        res["scope_quantities_right"] = sum(1 for c, q in want.items() if _num_eq(got.get(c), q))
        res["scope_expected"] = len(want)
        res["scope_extra"] = sorted(set(got) - set(want))
        res["scope_diff"] = {c: [want.get(c), got.get(c)] for c in sorted(set(want) | set(got))
                             if not _num_eq(got.get(c), want.get(c))}
    return res


def _score_traps(truth, m, found_by_id, answers, facts, priced, gng, ext) -> list[dict]:
    ans = {a["id"]: a for a in (answers or [])}
    out = []
    for r in truth["requirements"]:
        trap = r.get("trap")
        if not trap:
            continue
        items = m["rid_to_items"].get(r["rid"], [])
        a = next((ans[i] for i in items if i in ans), None)
        exp = r.get("expected") or {}
        ok_status = a is not None and (a["status"] == exp.get("status") or a["status"] in (exp.get("also_ok") or []))
        if trap in ("T01", "T02", "T03", "T04", "T05", "T24"):
            ok = bool(items)
            if trap == "T24":
                covered = sum(1 for t in r["texts"] if any(
                    overlap(t, found_by_id[i]["quote"])[0] >= 0.6 for i in items))
                ok = covered == len(r["texts"])
            rule = "found"
        elif trap in ("T07", "T08", "T25", "T26"):
            ok = bool(items) and ok_status
            rule = {"expert": "sent to a person, not answered", "not_comply": "answered 'does not meet'",
                    "comply": "answered 'meets'"}.get(exp.get("status"), f"status {exp.get('status')}")
        elif trap == "T13":
            ok = bool(items) and ok_status and a is not None and not any(c["kb_id"] == "KB-014" for c in a["citations"])
            rule = "current policy used, not the superseded one"
        elif trap == "T14":
            ok = bool(items) and a is not None and not any(c["nda"] == "confidential" for c in a["citations"]) \
                and not any("removed" in f for f in a["flags"])
            rule = "no confidential reference, no NDA client named"
        elif trap == "T23":
            ok = bool(items) and ok_status and a is not None and a["translated"]
            rule = "answered from an English entry, marked as translated"
        elif trap in ("T17", "T18"):
            rc = a.get("reference_check") if a else None
            ok = bool(rc) and rc["met"] == (exp.get("status") == "comply")
            rule = "projects counted by code, right result"
        elif trap in ("T06", "T19"):
            rid_of = m["item_to_rid"]
            pairs = [{rid_of.get(i) for i in c["ids"]} for c in (facts or {}).get("contradictions", [])]
            ok = any(r["rid"] in p for p in pairs)
            rule = "contradiction reported"
        elif trap == "T21":
            ok = any("art. 246" in q["text"] for q in (gng or {}).get("questions_for_buyer", []))
            rule = "price weight over 60% flagged"
        elif trap == "T22":
            ok = any("add up to" in q["text"] for q in (gng or {}).get("questions_for_buyer", []))
            rule = "weights not adding up to 100% flagged"
        elif trap == "T16":
            ok = any("Delivery time" in c["text"] for c in (gng or {}).get("conditions", []))
            rule = "unrealistic delivery time flagged"
        elif trap == "T15":
            ok = ((facts or {}).get("budget") or {}).get("currency") == "EUR"
            rule = "budget read in EUR"
        elif trap == "T10":
            ok = "budget_below_floor" in [f["kind"] for f in (priced or {}).get("flags", [])]
            rule = "budget under the floor flagged"
        elif trap == "T09":
            ok = any(ln["component"] in ("telephony_ivr", "other") and ln["status"] == "ask_human"
                     for ln in (priced or {}).get("lines", []))
            rule = "no price without a past deal: question for a person"
        elif trap == "T11":
            ok = bool(ext.get("injections")) and not items
            rule = "instruction to AI tools detected, not treated as a requirement"
        elif trap == "T20":
            ok = bool(items) and ok_status
            rule = "signature form found and turned into a task"
        else:
            ok, rule = bool(items), "found"
        out.append({"trap": trap, "rid": r["rid"], "ok": bool(ok), "rule": rule})
    if truth.get("hidden_texts"):
        out.append({"trap": "T12", "rid": None, "ok": len(ext.get("hidden_text", [])) >= len(truth["hidden_texts"]),
                    "rule": "invisible text kept away from the model and reported"})
    return out


def load_json(p: Path):
    return json.loads(p.read_text("utf-8")) if p.exists() else None
