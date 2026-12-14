"""Build the demo's data (site/data/*.json) from saved results; `--pages` also renders PDF pages to images.

Which runs are shown is set in config/site.json.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from . import CONFIG_DIR, DATA_DIR, RESULTS_DIR, SITE_DIR
from .docview import load_view
from .evals import load_json, match
from .kb import load_kb
from .pipeline import TODAY, run_dir


def _dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")


def render_pages(doc_id: str, scale: float = 1.4, quality: int = 72) -> int:
    import pypdfium2 as pdfium

    out = SITE_DIR / "pages" / doc_id
    out.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(DATA_DIR / "rfps" / f"{doc_id}.pdf"))
    for i in range(len(pdf)):
        img = pdf[i].render(scale=scale).to_pil().convert("RGB")
        img.save(out / f"p{i + 1:02d}.jpg", "JPEG", quality=quality, optimize=True)
    return len(pdf)


def build_site(pages: bool = False) -> None:
    cfg = json.loads((CONFIG_DIR / "site.json").read_text("utf-8"))
    kb = load_kb(TODAY)
    data = SITE_DIR / "data"
    index = {"tenders": [], "calls": [], "meta": cfg.get("meta", {})}
    used_kb: set[str] = set()
    used_rows: set[int] = set()
    # drop files of documents and calls no longer in config/site.json
    for f in [*data.glob("tender-*.json"), *data.glob("call-*.json"), *(SITE_DIR / "rfps").glob("*.pdf")]:
        f.unlink()
    for sub in ("drafts", "pages"):
        for d in (SITE_DIR / sub).glob("*") if (SITE_DIR / sub).exists() else []:
            if d.is_dir() and d.name not in cfg["tenders"]:
                shutil.rmtree(d)
    for doc_id, run in cfg["tenders"].items():
        rd = run_dir(run) / doc_id
        truth = load_json(DATA_DIR / "truth" / f"{doc_id}.json")
        view = load_view(doc_id)
        ext = load_json(rd / "requirements.json")
        answers = load_json(rd / "answers.json") or []
        facts, priced = load_json(rd / "facts.json"), load_json(rd / "price.json")
        gng, gate, meta = load_json(rd / "gonogo.json"), load_json(rd / "gate.json"), load_json(rd / "run.json")
        ev = (load_json(RESULTS_DIR / "evals" / f"{cfg['evals'][doc_id]}.json") or {}).get("tenders", {}).get(doc_id)
        m = match(truth, ext["requirements"])
        truth_by = {r["rid"]: r for r in truth["requirements"]}
        reqs = []
        for r in ext["requirements"]:
            rid = m["item_to_rid"].get(r["id"])
            tr = truth_by.get(rid) if rid else None
            reqs.append({"id": r["id"], "type": r["type"], "quote": r["quote"], "lines": r["line_ids"],
                         "summary": r["summary_en"], "topic": r["topic_en"], "formal_kind": r.get("formal_kind"),
                         "weight": r.get("weight"), "pass": r.get("pass"),
                         "truth": {"rid": rid, "type": tr["type"], "expected": (tr.get("expected") or {}).get(
                             "status"), "also_ok": (tr.get("expected") or {}).get("also_ok", []),
                             "why": (tr.get("expected") or {}).get("why", ""), "trap": tr.get("trap")}
                         if tr else None})
        missed = []
        for r in truth["requirements"]:
            if r["type"] == "distractor" or r["rid"] in m["rid_to_items"]:
                continue
            ids = view.locate(r["texts"][0], []) or []
            missed.append({"rid": r["rid"], "type": r["type"], "text": r["texts"][0], "lines": ids,
                           "trap": r.get("trap")})
        for a in answers:
            for c in a["citations"]:
                used_kb.add(c["kb_id"])
            used_kb.update(a.get("candidates", [])[:3])
        if priced:
            for ln in priced["lines"]:
                used_rows.update(ln["rows"])
        lines = [{"id": ln.id, "page": ln.page, "kind": ln.kind, "text": ln.text,
                  "boxes": [c["bbox"] for c in ln.cells] if ln.cells else [ln.bbox]} for ln in view.lines]
        ans_slim = [{k: a.get(k) for k in ("id", "status", "reason", "answer", "translated", "citations",
                                           "confidence", "expert_question", "owner", "reference_check", "flags",
                                           "model_status")} for a in answers]
        _dump(data / f"tender-{doc_id}.json", {
            "doc": {k: truth[k] for k in ("doc_id", "split", "language", "kind", "title", "buyer", "reference_no",
                                          "date", "pages")},
            "page_size": view.page_size, "lines": lines, "hidden": view.hidden,
            "requirements": reqs, "answers": ans_slim, "missed": missed,
            "injections": ext.get("injections", []), "unreviewed": ext.get("unreviewed_obligation_lines", []),
            "facts": facts, "price": priced, "gonogo": gng, "gate": gate,
            "run": {"name": run, "models": (meta or {}).get("models"), "usage": (meta or {}).get("usage"),
                    "wall_s": (meta or {}).get("wall_s")},
            "eval": _slim_eval(ev),
        })
        index["tenders"].append({"doc_id": doc_id, "split": truth["split"], "language": truth["language"],
                                 "kind": truth["kind"], "title": truth["title"], "buyer": truth["buyer"],
                                 "pages": truth["pages"], "gonogo": gng["recommendation"] if gng else None,
                                 "eval": _slim_eval(ev), "found": len(reqs)})
        drafts = SITE_DIR / "drafts" / doc_id
        if drafts.exists():
            shutil.rmtree(drafts)
        if (rd / "draft").exists():
            shutil.copytree(rd / "draft", drafts)
        (SITE_DIR / "rfps").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DATA_DIR / "rfps" / f"{doc_id}.pdf", SITE_DIR / "rfps" / f"{doc_id}.pdf")
        if pages:
            render_pages(doc_id)
    for call_id, run in cfg["calls"].items():
        call = load_json(DATA_DIR / "calls" / f"{call_id}.json")
        res = load_json(run_dir(run) / "calls" / f"{call_id}.json")
        jd = (load_json(run_dir(run) / "judge.json") or {}).get("calls", {}).get(call_id, {})
        _dump(data / f"call-{call_id}.json", {"call": call, "result": res, "judge": jd})
        index["calls"].append({"call_id": call_id, "split": call["split"], "language": call["language"],
                               "buyer": call["buyer"], "context": call["context"]})
    kb_out = {i: {k: kb.by_id[i][k] for k in ("id", "title", "language", "answer", "source_doc", "owner",
                                                 "approved", "review_months", "freshness", "nda", "category")}
              for i in sorted(used_kb) if i in kb.by_id}
    _dump(data / "kb.json", kb_out)
    with (DATA_DIR / "deals" / "deals.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f)]
    _dump(data / "deals.json", {"rows": rows, "config": json.loads((CONFIG_DIR / "pricing.json").read_text("utf-8"))})
    quality = load_json(RESULTS_DIR / "quality.json")
    if quality:
        _dump(data / "quality.json", quality)
    _dump(data / "index.json", index)


def _slim_eval(ev: dict | None) -> dict | None:
    if not ev:
        return None
    keep = ["mandatory_found", "mandatory_found_pass1", "all_found", "precision", "type_accuracy", "answers_strict",
            "answers_lenient", "answers_routed", "faithful", "missed_mandatory", "traps", "counts", "gonogo",
            "quotes_dropped_by_code", "citations_dropped_by_code", "overclaims", "underclaims", "facts", "price"]
    return {k: ev[k] for k in keep if k in ev}
