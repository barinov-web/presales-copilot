"""Command line: `presales <command>`. Run `presales -h` for the list."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import DATA_DIR, RESULTS_DIR
from .brain import CacheBrain, Recorder, load_calls, make_brain
from .evals import load_json, rate, score_tender
from .judge import judge_answers, judge_call
from .kb import load_kb
from .pipeline import TODAY, run_call, run_dir, run_tender

SONNET, HAIKU, OPUS = "claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5"


def docs_for(split: str | None, docs: str | None) -> list[str]:
    if docs:
        return docs.split(",")
    out = []
    for p in sorted((DATA_DIR / "truth").glob("*.json")):
        t = json.loads(p.read_text("utf-8"))
        if split in (None, "all", t["split"]):
            out.append(t["doc_id"])
    return out


def calls_for(split: str | None) -> list[str]:
    out = []
    for p in sorted((DATA_DIR / "calls").glob("*.json")):
        c = json.loads(p.read_text("utf-8"))
        if split in (None, "all", c["split"]):
            out.append(c["call_id"])
    return out


def expected_gonogo(truth: dict) -> str:
    """The go/no-go checklist applied to the true labels (what a careful bid team would conclude)."""
    reqs = truth["requirements"]
    mand = [r for r in reqs if r["type"] in ("mandatory", "formal", "unclear") and r.get("expected")]
    if any(r["expected"]["status"] == "not_comply" for r in mand) or truth.get("facts", {}).get("expect_no_go"):
        return "NO-GO"
    return "GO WITH CONDITIONS" if any(r["expected"]["status"] in ("expert", "partial") for r in mand) else "GO"


def cmd_generate(a) -> int:
    from .generate import generate
    return generate(check=a.check)


def cmd_run(a) -> int:
    models = {"extract": a.extract_model, "answer": a.answer_model, "facts": a.answer_model}
    docs = docs_for(a.split, a.docs)
    for d in docs:
        meta = run_tender(d, a.run, a.brain, models, a.replay_from, workers=a.workers, sweep=not a.no_sweep,
                          fresh=a.fresh)
        print(f"{d}: {meta['usage']['calls']} model calls, ${meta['usage']['cost_usd']:.3f}, {meta['wall_s']} s")
    if not a.no_calls:
        calls = calls_for(a.split) if not a.docs else []
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            list(ex.map(lambda c: run_call(c, a.run, a.brain, a.answer_model, a.replay_from), calls))
        if calls:
            print(f"calls: {', '.join(calls)}")
    return 0


def cmd_baseline(a) -> int:
    from .baseline import answer_baseline, extract_baseline
    from .docview import load_view
    kb = load_kb(TODAY)
    for d in docs_for(a.split, a.docs):
        out = run_dir(a.run) / d
        out.mkdir(parents=True, exist_ok=True)
        ext = extract_baseline(load_view(d))
        ans = answer_baseline(ext["requirements"], kb, a.threshold)
        (out / "requirements.json").write_text(json.dumps(ext, ensure_ascii=False, indent=1) + "\n", "utf-8")
        (out / "answers.json").write_text(json.dumps(ans, ensure_ascii=False, indent=1) + "\n", "utf-8")
        (out / "run.json").write_text(json.dumps({"run": a.run, "doc_id": d, "brain": "baseline",
                                                  "threshold": a.threshold}, indent=1) + "\n", "utf-8")
        print(f"{d}: {len(ext['requirements'])} items")
    return 0


def cmd_judge(a) -> int:
    kb = load_kb(TODAY)
    rd = run_dir(a.run)
    saved = load_calls(rd / "judge_calls.jsonl") if (rd / "judge_calls.jsonl").exists() else {}
    brain = make_brain(a.brain, a.model, saved if a.brain == "replay" else None)
    if a.brain != "replay" and saved:  # re-judge only what changed since the last judge run
        brain = CacheBrain(brain, saved)
    rec = Recorder(brain, "judge")
    verdicts: dict = {"model": a.model, "tenders": {}, "calls": {}}
    for d in docs_for(a.split, a.docs):
        if not (rd / d / "answers.json").exists():
            continue
        ext = load_json(rd / d / "requirements.json")
        verdicts["tenders"][d] = judge_answers(d, ext["requirements"], load_json(rd / d / "answers.json"), kb, rec)
    for p in sorted((rd / "calls").glob("C??.json")) if (rd / "calls").exists() else []:
        res = load_json(p)
        call = load_json(DATA_DIR / "calls" / p.name)
        verdicts["calls"][res["call_id"]] = judge_call(res["call_id"], res["fields"], call["truth"], rec)
    (rd / "judge.json").write_text(json.dumps(verdicts, ensure_ascii=False, indent=1) + "\n", "utf-8")
    recs = sorted(rec.records, key=lambda r: r["key"])
    if a.brain != "replay":
        (rd / "judge_calls.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs),
                                              "utf-8")
    print(f"judged {sum(len(v) for v in verdicts['tenders'].values())} answers, "
          f"{len(verdicts['calls'])} calls; ${sum(r['usage']['cost_usd'] for r in recs):.3f}")
    return 0


def score_calls(rd: Path, judge: dict | None) -> dict | None:
    if not (rd / "calls").exists():
        return None
    per, n_fields, status_ok, invented, value_ok, value_n = {}, 0, 0, [], 0, 0
    for p in sorted((rd / "calls").glob("C??.json")):
        res = load_json(p)
        truth = load_json(DATA_DIR / "calls" / p.name)["truth"]
        jv = (judge or {}).get(res["call_id"], {})
        rows = []
        for f, t in truth.items():
            got = res["fields"][f]
            n_fields += 1
            ok_status = got["status"] == t["status"]
            status_ok += ok_status
            if t["status"] == "not_stated" and got["status"] in ("stated", "unclear"):
                invented.append(f"{res['call_id']}.{f}")
            v = None
            if t["status"] != "not_stated" and got["status"] in ("stated", "unclear") and f in jv:
                v = jv[f]["match"]
                value_n += 1
                value_ok += bool(v)
            rows.append({"field": f, "truth": t["status"], "got": got["status"], "status_ok": ok_status,
                         "value_ok": v})
        per[res["call_id"]] = rows
    return {"fields": n_fields, "status_right": rate(status_ok, n_fields), "invented_when_not_said": invented,
            "values_right": rate(value_ok, value_n) if judge else None, "per_call": per}


def cmd_eval(a) -> int:
    rd = run_dir(a.run)
    jd = load_json(rd / "judge.json") if not a.no_judge else None
    summary = {"run": a.run, "tenders": {}, "calls": None}
    for d in docs_for(a.split, a.docs):
        if not (rd / d / "requirements.json").exists():
            continue
        truth = load_json(DATA_DIR / "truth" / f"{d}.json")
        s = score_tender(truth, load_json(rd / d / "requirements.json"), load_json(rd / d / "answers.json"),
                         load_json(rd / d / "facts.json"), load_json(rd / d / "price.json"),
                         load_json(rd / d / "gonogo.json"), load_json(rd / d / "gate.json"),
                         (jd or {}).get("tenders", {}).get(d), expected_gonogo(truth))
        s["run_meta"] = load_json(rd / d / "run.json")
        summary["tenders"][d] = s
        print(_line(d, s))
    summary["calls"] = score_calls(rd, (jd or {}).get("calls"))
    if summary["calls"]:
        c = summary["calls"]
        print(f"calls: status right {c['status_right']['k']}/{c['status_right']['n']}, invented "
              f"{len(c['invented_when_not_said'])}" + (f", values right {c['values_right']['k']}/"
                                                      f"{c['values_right']['n']}" if c["values_right"] else ""))
    out = RESULTS_DIR / "evals" / f"{a.name or a.run}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", "utf-8")
    if a.min_mandatory is not None:
        k = sum(s["mandatory_found"]["k"] for s in summary["tenders"].values())
        n = sum(s["mandatory_found"]["n"] for s in summary["tenders"].values())
        if n and k / n < a.min_mandatory:
            print(f"FAIL: mandatory requirements found {k}/{n} < {a.min_mandatory}")
            return 1
    return 0


def _line(d: str, s: dict) -> str:
    parts = [f"{d}: mandatory {s['mandatory_found']['k']}/{s['mandatory_found']['n']}",
             f"precision {s['precision']['k']}/{s['precision']['n']}",
             f"types {s['type_accuracy']['k']}/{s['type_accuracy']['n']}"]
    if "answers_strict" in s:
        parts.append(f"answers {s['answers_strict']['k']}/{s['answers_strict']['n']} "
                     f"(lenient {s['answers_lenient']['k']}, routed {s['answers_routed']['k']}), "
                     f"overclaims {len(s['overclaims'])}")
    traps = s.get("traps", [])
    if traps:
        parts.append(f"traps {sum(t['ok'] for t in traps)}/{len(traps)}")
    if s.get("gonogo"):
        parts.append(f"go/no-go {s['gonogo']['recommendation']} (expected {s['gonogo']['expected']})")
    return ", ".join(parts)


def cmd_quality(a) -> int:
    from .quality import write_quality
    q = write_quality()
    for k in q["headline"]:
        print(f"{k['value']:>12}  {k['label']}")
    return 0


def cmd_show(a) -> int:
    rd = run_dir(a.run) / a.doc
    ext, ans = load_json(rd / "requirements.json"), {x["id"]: x for x in load_json(rd / "answers.json") or []}
    for r in ext["requirements"]:
        x = ans.get(r["id"], {})
        print(f"{r['id']} [{r['type']}] {x.get('status', '-'):10} {r['quote'][:110]}")
        if x.get("answer"):
            print(f"      -> {x['answer'][:200]}  {[c['kb_id'] for c in x.get('citations', [])]}")
    return 0


def cmd_build_site(a) -> int:
    from .site_build import build_site
    build_site(pages=a.pages)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="presales", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="build the synthetic tenders, truth, knowledge base, deals and calls")
    g.add_argument("--check", action="store_true", help="only check the committed data matches the generator")
    g.set_defaults(fn=cmd_generate)

    r = sub.add_parser("run", help="run the pipeline on tenders (and calls)")
    r.add_argument("--run", required=True)
    r.add_argument("--split", default=None, help="calibration | test | all")
    r.add_argument("--docs", default=None, help="comma-separated tender ids")
    r.add_argument("--brain", default="replay", help="cli | api | replay")
    r.add_argument("--replay-from", default=None)
    r.add_argument("--extract-model", default=SONNET)
    r.add_argument("--answer-model", default=SONNET)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--no-sweep", action="store_true")
    r.add_argument("--no-calls", action="store_true")
    r.add_argument("--fresh", action="store_true", help="ignore saved outputs of an interrupted run")
    r.set_defaults(fn=cmd_run)

    b = sub.add_parser("baseline", help="keyword checklist + nearest entry, no model")
    b.add_argument("--run", required=True)
    b.add_argument("--split", default=None)
    b.add_argument("--docs", default=None)
    b.add_argument("--threshold", type=float, default=8.0)
    b.set_defaults(fn=cmd_baseline)

    j = sub.add_parser("judge", help="second-model check of answers and call fields")
    j.add_argument("--run", required=True)
    j.add_argument("--split", default=None)
    j.add_argument("--docs", default=None)
    j.add_argument("--brain", default="replay")
    j.add_argument("--model", default=OPUS)
    j.set_defaults(fn=cmd_judge)

    e = sub.add_parser("eval", help="score a run against the ground truth")
    e.add_argument("--run", required=True)
    e.add_argument("--split", default=None)
    e.add_argument("--docs", default=None)
    e.add_argument("--name", default=None)
    e.add_argument("--no-judge", action="store_true")
    e.add_argument("--min-mandatory", type=float, default=None)
    e.set_defaults(fn=cmd_eval)

    s = sub.add_parser("show", help="print one tender's requirements and answers")
    s.add_argument("doc")
    s.add_argument("--run", required=True)
    s.set_defaults(fn=cmd_show)

    q = sub.add_parser("quality", help="collect the published scores into results/quality.json")
    q.set_defaults(fn=cmd_quality)

    bs = sub.add_parser("build-site", help="rebuild the demo data from saved results")
    bs.add_argument("--pages", action="store_true", help="also render the tender pages to images")
    bs.set_defaults(fn=cmd_build_site)

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
