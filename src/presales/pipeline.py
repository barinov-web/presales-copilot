"""Run the whole path for one tender: read -> requirements -> answers -> facts and price -> go/no-go -> draft -> gate.

Results go to results/runs/<run>/<doc>/: one JSON per step, the draft package, and model_calls.jsonl with
every model output (the replay file). Calls go to results/runs/<run>/calls/.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import DATA_DIR, RESULTS_DIR
from .answer import answer_all
from .bid import go_no_go, price, tender_facts
from .brain import CacheBrain, Recorder, load_calls, make_brain
from .calls import analyse
from .docview import load_view
from .draft import build_draft
from .extract import extract
from .gate import check_package
from .kb import load_kb
from .render import scenario_names

TODAY = "2026-12-14"


def run_dir(run: str) -> Path:
    return RESULTS_DIR / "runs" / run


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", "utf-8")


def _brains(kind: str, models: dict[str, str], replay_dir: Path | None, out: Path,
            fresh: bool) -> dict[str, Recorder]:
    replay = load_calls(replay_dir / "model_calls.jsonl") if replay_dir else None
    log = out / "model_calls.partial.jsonl"
    cache = {} if fresh or kind == "replay" else {**load_calls(out / "model_calls.jsonl"), **load_calls(log)}
    if fresh and log.exists():
        log.unlink()
    out_brains = {}
    for role, model in models.items():
        brain = make_brain(kind, model, replay)
        if cache:
            brain = CacheBrain(brain, cache)
        out_brains[role] = Recorder(brain, role, None if kind == "replay" else log)
    return out_brains


def run_tender(doc_id: str, run: str, kind: str, models: dict[str, str], replay_from: str | None = None,
               workers: int = 4, sweep: bool = True, fresh: bool = False) -> dict:
    truth_meta = json.loads((DATA_DIR / "truth" / f"{doc_id}.json").read_text("utf-8"))
    doc = {k: truth_meta[k] for k in ("doc_id", "language", "kind", "title", "buyer", "reference_no", "date")}
    replay_dir = run_dir(replay_from) / doc_id if replay_from else None
    out = run_dir(run) / doc_id
    b = _brains(kind, models, replay_dir, out, fresh)
    company = scenario_names()["COMPANY"]
    view = load_view(doc_id)
    kb = load_kb(TODAY)
    t0 = time.monotonic()

    ext = extract(view, b["extract"], company, workers=workers, sweep=sweep)
    _write(out / "requirements.json", ext)
    reqs = ext["requirements"]
    facts = tender_facts(doc_id, reqs, b["facts"], company)
    _write(out / "facts.json", facts)
    deadline = ((facts.get("deadline") or {}).get("date") or "")[:10]
    answers = answer_all(doc_id, doc["language"], reqs, kb, b["answer"], company, workers=workers,
                         cutoff=deadline if re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline) else None)
    _write(out / "answers.json", answers)
    priced = price(facts, public=doc["kind"] == "public")
    _write(out / "price.json", priced)
    gng = go_no_go({**doc, "hidden_text": ext["hidden_text"], "injections": ext["injections"],
                    "unreviewed": len(ext["unreviewed_obligation_lines"])}, reqs, answers, facts, priced)
    _write(out / "gonogo.json", gng)
    package = build_draft(doc, reqs, answers, facts, priced, gng, kb, out)
    gate = check_package(package, reqs, answers, priced, kb, ext)
    _write(out / "gate.json", gate)
    wall = time.monotonic() - t0

    records = [r for rec in b.values() for r in rec.records]
    records.sort(key=lambda r: r["key"])
    (out / "model_calls.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), "utf-8")
    (out / "model_calls.partial.jsonl").unlink(missing_ok=True)
    usage = {"calls": len(records), "input_tokens": sum(r["usage"]["input_tokens"] for r in records),
             "output_tokens": sum(r["usage"]["output_tokens"] for r in records),
             "cost_usd": round(sum(r["usage"]["cost_usd"] for r in records), 4),
             "by_step": {}}
    for r in records:
        step = r["key"].split("/")[1]
        s = usage["by_step"].setdefault(step, {"calls": 0, "cost_usd": 0.0, "model": r["model"]})
        s["calls"] += 1
        s["cost_usd"] = round(s["cost_usd"] + r["usage"]["cost_usd"], 4)
    meta = {"run": run, "doc_id": doc_id, "brain": kind, "models": models, "replay_from": replay_from,
            "sweep": sweep, "today": TODAY, "usage": usage,
            "wall_s": round(wall, 1) if kind != "replay" else None}
    if kind == "replay":
        saved = json.loads((replay_dir / "run.json").read_text("utf-8"))
        meta["wall_s"] = saved.get("wall_s")
        meta["usage"] = saved.get("usage", usage)
    _write(out / "run.json", meta)
    return meta


def run_call(call_id: str, run: str, kind: str, model: str, replay_from: str | None = None) -> dict:
    call = json.loads((DATA_DIR / "calls" / f"{call_id}.json").read_text("utf-8"))
    replay = load_calls(run_dir(replay_from) / "calls" / f"{call_id}.model_calls.jsonl") if replay_from else None
    rec = Recorder(make_brain(kind, model, replay), "call")
    res = analyse(call, rec, scenario_names()["COMPANY"])
    out = run_dir(run) / "calls"
    _write(out / f"{call_id}.json", {"call_id": call_id, "model": model, "fields": res,
                                     "usage": rec.records[0]["usage"] if rec.records else {}})
    (out / f"{call_id}.model_calls.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rec.records), "utf-8")
    return res
