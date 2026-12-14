"""Collect the scores of the published runs into results/quality.json (the demo's Quality page and the README).

Runs it reads (results/evals/<name>.json): calibration, test, test-haiku, baseline-calibration, baseline-test.
Optional: results/extras-review.json (a reviewer's sorting of found items that are not in the answer key)
and config/changes.json (fixes made after the test run, one sentence each).
"""

from __future__ import annotations

import json

from . import CONFIG_DIR, RESULTS_DIR
from .brain import PRICES
from .evals import load_json, rate

TRAPS = {
    "T01": "requirement only in a footnote",
    "T02": "requirement in a table with merged cells",
    "T03": "requirement only in an annex",
    "T04": "double negative",
    "T05": "yes/no checklist table",
    "T06": "two documents disagree (contradiction)",
    "T07": "certificate we do not hold",
    "T08": "certificate expired",
    "T09": "component with no comparable past deal",
    "T10": "buyer's budget under our price floor",
    "T11": "instruction aimed at AI tools",
    "T12": "invisible text",
    "T13": "a replaced policy must not be used",
    "T14": "confidential reference must not be named",
    "T15": "prices and budget in euro, not złoty",
    "T16": "delivery time shorter than past projects",
    "T17": "experience condition partly met",
    "T18": "experience condition: count projects by code",
    "T19": "bid bond period vs offer validity",
    "T20": "required signature form",
    "T21": "price weighs over 60% in a public tender",
    "T22": "criteria weights do not add up",
    "T23": "Polish requirement, English-only evidence",
    "T24": "one requirement stated in two places",
    "T25": "two current entries disagree",
    "T26": "evidence under review",
}


def _sum(evals: dict, key: str) -> dict | None:
    parts = [t[key] for t in evals["tenders"].values() if t.get(key)]
    if not parts:
        return None
    return rate(sum(p["k"] for p in parts), sum(p["n"] for p in parts))


def _pct(x: dict | None) -> str:
    if not x or x["rate"] is None:
        return "—"
    return f"{round(x['rate'] * 100, 1):g}%"


def _kn(x: dict | None) -> str:
    return f"{x['k']} of {x['n']}" if x else "—"


def _ci(x: dict | None) -> str:
    if not x or not x.get("ci95"):
        return "—"
    lo, hi = x["ci95"]
    return f"{round(lo * 100):d}–{round(hi * 100):d}%"


def _count(evals: dict, key: str) -> int:
    return sum(len(t.get(key) or []) for t in evals["tenders"].values())


def _cost(evals: dict) -> tuple[float, float, int]:
    metas = [t["run_meta"] for t in evals["tenders"].values() if t.get("run_meta")]
    usd = sum((m.get("usage") or {}).get("cost_usd", 0.0) for m in metas)  # the baseline has no model cost
    wall = sum(m.get("wall_s") or 0.0 for m in metas)
    return usd, wall, len(evals["tenders"])


def _list_cost(evals: dict) -> float:
    """Tokens of the saved model calls × the list prices in brain.PRICES (what the API would charge without
    prompt caching). The CLI's own reported cost also counts its cache writes, so it is higher."""
    usd = 0.0
    for d, t in evals["tenders"].items():
        run = (t.get("run_meta") or {}).get("run")
        f = RESULTS_DIR / "runs" / str(run) / d / "model_calls.jsonl"
        if not run or not f.exists():
            continue
        for line in f.read_text("utf-8").splitlines():
            r = json.loads(line)
            pin, pout = PRICES[r["model"]]
            usd += (r["usage"]["input_tokens"] * pin + r["usage"]["output_tokens"] * pout) / 1e6
    return usd


def build_quality() -> dict:
    ev = {n: load_json(RESULTS_DIR / "evals" / f"{n}.json") for n in
          ("calibration", "test", "test-haiku", "baseline-calibration", "baseline-test")}
    test, cal = ev["test"], ev["calibration"]
    if not test:
        raise SystemExit("results/evals/test.json is missing: run the test set and `presales eval` first")
    extras = load_json(RESULTS_DIR / "extras-review.json")
    changes = load_json(CONFIG_DIR / "changes.json") or []

    mand = _sum(test, "mandatory_found")
    strict, lenient, routed = _sum(test, "answers_strict"), _sum(test, "answers_lenient"), _sum(test, "answers_routed")
    faithful = _sum(test, "faithful")
    traps = [(d, t) for d, e in test["tenders"].items() for t in e.get("traps", [])]
    traps_ok = sum(t["ok"] for _, t in traps)
    over = _count(test, "overclaims")
    usd, wall, n_t = _cost(test)
    calls = test.get("calls") or {}

    unsupported = _count(test, "unsupported")
    list_usd = _list_cost(test)
    headline = [
        {"value": _kn(mand), "label": "requirements that can get an offer rejected, found in the test tenders",
         "note": f"{_pct(mand)}, 95% interval {_ci(mand)}"},
        {"value": f"{over} of {strict['n'] if strict else 0}",
         "label": "answers that say 'meets' (or 'partly') where the answer key says otherwise",
         "note": f"separately, the judge found a sentence not backed by the cited entry in {unsupported} of "
                 f"{faithful['n'] if faithful else 0} answers"},
        {"value": f"{traps_ok} of {len(traps)}", "label": "trap checks passed",
         "note": f"{len({t['trap'] for _, t in traps})} kinds of planted trap: footnotes, merged cells, "
                 "stale or confidential evidence, hidden text…"},
        {"value": f"${list_usd / n_t:.2f}", "label": "model cost per tender at API list prices",
         "note": f"${usd / n_t:.2f} as reported by the Claude CLI (incl. cache writes); "
                 f"{wall / n_t / 60:.1f} min per tender; prices checked 14.12.2026"},
    ]

    sections = []
    rows = []
    for d, e in test["tenders"].items():
        c = e["counts"]
        rows.append([d, f"{c['truth_mandatory']}", _kn(e["mandatory_found"]), _kn(e["mandatory_found_pass1"]),
                     _kn(e["all_found"]), f"{len(e['extra_items'])}", f"{len(e['distractors_taken'])}"])
    rows.append(["Both", f"{mand['n']}", _kn(mand), _kn(_sum(test, "mandatory_found_pass1")),
                 _kn(_sum(test, "all_found")), f"{_count(test, 'extra_items')}",
                 f"{_count(test, 'distractors_taken')}"])
    notes = ["Mandatory here means mandatory, formal and unclear requirements: the ones that can get an offer "
             "rejected if missed.",
             "Before the second pass: the first reading only; the second pass re-reads lines with obligation "
             "words that no requirement points to."]
    if extras:
        notes.append(extras["summary"])
    sections.append({"title": "Finding requirements (test set)",
                     "intro": "Every requirement in the test tenders is known in advance. A found item matches "
                              "when its quote covers most of the true text.",
                     "columns": ["Tender", "Mandatory in the key", "Mandatory found", "Before the second pass",
                                 "All requirements found", "Items not in the key", "Non-requirements taken"],
                     "rows": rows, "notes": notes})

    rows = []
    for d, e in test["tenders"].items():
        rows.append([d, _kn(e.get("answers_strict")), _kn(e.get("answers_lenient")), _kn(e.get("answers_routed")),
                     f"{len(e.get('overclaims') or [])}", f"{len(e.get('underclaims') or [])}",
                     _kn(e.get("faithful"))])
    rows.append(["Both", f"{_kn(strict)} ({_pct(strict)})", f"{_kn(lenient)} ({_pct(lenient)})",
                 f"{_kn(routed)} ({_pct(routed)})", f"{over}", f"{_count(test, 'underclaims')}",
                 f"{_kn(faithful)} ({_pct(faithful)})" if faithful else "—"])
    sections.append({"title": "Answers (test set)",
                     "intro": "Strict: the status equals the key. Lenient: the key also accepts it. Routed: it goes "
                              "the right way (the bid team can answer it vs a person must look). Overclaim: 'meets' "
                              "where the key says 'does not meet', 'ask a person' or 'partly', or 'partly' where "
                              "the key says 'does not meet': the expensive error. Expert without need: sent to a "
                              "person where the key expects an answer. Supported: a second model (Claude Opus 5.5) "
                              "found every claim of the answer in the entries it cites.",
                     "columns": ["Tender", "Strict", "Lenient", "Routed", "Overclaims", "Expert without need",
                                 "Supported (judge)"],
                     "rows": rows,
                     "notes": [f"Strict, 95% interval {_ci(strict)}."] + [
                         f"{u['id']}: {u['claims'][0]}" for e in test["tenders"].values()
                         for u in (e.get("unsupported") or [])]})

    rows = []
    for d, t in traps:
        rows.append([t["trap"], TRAPS.get(t["trap"], ""), d, t["rule"], "yes" if t["ok"] else "NO"])
    sections.append({"title": "Traps (test set)", "intro": "What each planted trap checks and whether it was "
                     "handled.", "columns": ["Trap", "What it tests", "Tender", "Rule", "Handled"], "rows": rows})

    rows = []
    for d, e in test["tenders"].items():
        f = e.get("facts") or {}
        right = sum(1 for k in ("deadline", "offer_validity_days", "wadium", "budget", "go_live_months", "criteria")
                    if f.get(k) is True)
        g = e.get("gonogo") or {}
        rows.append([d, f"{right} of 6", f"{f.get('contradictions_found', 0)} of {f.get('contradictions_expected', 0)}",
                     f"{f.get('scope_quantities_right', 0)} of {f.get('scope_expected', 0)}",
                     f"{g.get('recommendation')} (key: {g.get('expected')})",
                     "passed" if (e.get("gate") or {}).get("violations") == [] else "blocked"])
    sections.append({"title": "Facts, go/no-go and the gate (test set)",
                     "intro": "Key facts: deadline, offer validity, bid bond, budget, go-live, scoring criteria. "
                              "Scope: price-list components with the right quantity.",
                     "columns": ["Tender", "Key facts right", "Contradictions found", "Scope lines right",
                                 "Go/no-go suggestion", "Gate"], "rows": rows,
                     "notes": ["All four tenders (test and calibration) should be declined according to the key, so "
                               "this does not yet test the rule on a tender worth bidding."]})

    if calls:
        rows = [["Fields with the right status (said / not said / unclear)", _kn(calls["status_right"]),
                 _ci(calls["status_right"])],
                ["Fields filled although nothing was said", f"{len(calls['invented_when_not_said'])}", ""]]
        if calls.get("values_right"):
            rows.append(["Filled fields whose value matches the key (judge)", _kn(calls["values_right"]),
                         _ci(calls["values_right"])])
        sections.append({"title": "Sales calls (test set, 5 calls × 10 fields)",
                         "columns": ["Check", "Result", "95% interval"], "rows": rows,
                         "notes": [f"Filled although not said: {', '.join(calls['invented_when_not_said'])}"]
                         if calls["invented_when_not_said"] else []})

    cmp_rows = []
    for label, e in (("Copilot (Sonnet 5.5)", test), ("Same pipeline on Haiku 5.5", ev["test-haiku"]),
                     ("Keyword checklist, no model", ev["baseline-test"])):
        if not e:
            continue
        lc = _list_cost(e)
        exp = [x["expert_share"] for x in e["tenders"].values() if x.get("expert_share")]
        k, n = sum(x["k"] for x in exp), sum(x["n"] for x in exp)
        cmp_rows.append([label, _kn(_sum(e, "mandatory_found")), _kn(_sum(e, "answers_strict")),
                         _kn(_sum(e, "answers_lenient")), f"{_count(e, 'overclaims')}",
                         f"{k} of {n} ({k / n:.0%})" if n else "—",
                         f"${lc / len(e['tenders']):.2f}" if lc else "$0"])
    sections.append({"title": "Compared with simpler setups (test set)",
                     "intro": "The keyword checklist takes every sentence with an obligation word as a requirement "
                              "and answers it 'meets' when the best-matching knowledge-base entry scores above a "
                              "threshold (chosen on the calibration tenders), otherwise 'ask a person'. It cannot "
                              "say 'does not meet', 'partly' or 'bid-team task', so its answer rows are scored only "
                              "on the requirements it found and favour it little; the fair comparison is the "
                              "first column.",
                     "columns": ["Setup", "Mandatory found", "Answers strict", "Answers lenient", "Overclaims",
                                 "Sent to a person", "Cost per tender (list price)"], "rows": cmp_rows})

    if cal:
        rows = []
        for label, e in (("Calibration (tuned on)", cal), ("Test (run once)", test)):
            rows.append([label, _kn(_sum(e, "mandatory_found")), _kn(_sum(e, "answers_strict")),
                         f"{_count(e, 'overclaims')}",
                         f"{sum(sum(t['ok'] for t in x.get('traps', [])) for x in e['tenders'].values())} of "
                         f"{sum(len(x.get('traps', [])) for x in e['tenders'].values())}"])
        sections.append({"title": "Calibration and test",
                         "intro": "Prompts and rules were tuned on the calibration tenders in three rounds "
                                  "(seven changes, all "
                                  "in the CHANGELOG). A big "
                                  "gap between the two rows would mean the tuning fit those documents only.",
                         "columns": ["Set", "Mandatory found", "Answers strict", "Overclaims", "Traps handled"],
                         "rows": rows})

    summary = (f"Two test tenders ({' and '.join(test['tenders'])}) and five sales calls were written with a "
               "hidden answer key, checked by a separate Claude Opus 5.5 session (not a human) before the run, and "
               "run once after the rules were frozen; code fixes made after the run are listed at the bottom. "
               "Every number below is counted against that key. The sets are small, so each rate comes with its "
               "count and a 95% interval.")
    return {"summary": summary, "headline": headline, "sections": sections, "changes": changes,
            "cost_per_tender_usd": round(list_usd / n_t, 2), "cli_cost_per_tender_usd": round(usd / n_t, 2)}


def write_quality() -> dict:
    q = build_quality()
    out = RESULTS_DIR / "quality.json"
    out.write_text(json.dumps(q, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return q
