"""Step 1: the tender -> a list of requirements, each with a verbatim quote and its place in the PDF.

Pass 1: the model reads the document two pages at a time.
Pass 2 (sweep): code finds lines with obligation words that no requirement covers; the model checks only
those lines. Every quote is checked by code against the PDF text; a quote that is not there is dropped and
counted. Hidden (white) text never reaches the model.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from importlib import resources

from .docview import DocView, norm

TYPES = ["mandatory", "desirable", "unclear", "criterion", "formal"]
FORMAL_KINDS = ["deadline", "submission_form", "signature", "wadium", "jedz", "validity", "documents",
                "insurance", "financial", "experience", "staff", "other"]

ITEM = {
    "type": "object",
    "properties": {
        "line_ids": {"type": "array", "items": {"type": "string"}},
        "quote": {"type": "string"},
        "type": {"type": "string", "enum": TYPES},
        "formal_kind": {"type": ["string", "null"], "enum": FORMAL_KINDS + [None]},
        "criterion_name": {"type": ["string", "null"]},
        "weight": {"type": ["number", "null"]},
        "summary_en": {"type": "string"},
        "topic_en": {"type": "string"},
        "keywords_en": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["line_ids", "quote", "type", "formal_kind", "criterion_name", "weight", "summary_en",
                 "topic_en", "keywords_en"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {
        "items": {"type": "array", "items": ITEM},
        "injections": {"type": "array", "items": {"type": "object", "properties": {
            "line_id": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["line_id", "quote"], "additionalProperties": False}},
    },
    "required": ["items", "injections"],
    "additionalProperties": False,
}

OBLIGATION_WORDS = re.compile(
    r"\b(musi|muszą|musz[aą]|wymaga(?:ne|na|ny|my|ją)?|wymagane|zobowiązan[yaei]|należy|obowiązkow\w*|"
    r"pod rygorem|nie dopuszcza się|niedopuszczaln\w*|powin(?:ien|na|no|ny)|"
    r"must|shall|required|mandatory|is expected to|are expected to|should)\b", re.IGNORECASE)


def prompt(name: str, company: str) -> str:
    text = resources.files("presales").joinpath(f"prompts/{name}.md").read_text("utf-8")
    return text.replace("{COMPANY}", company)


def _chunk_text(lines) -> str:
    return "\n".join(ln.render() for ln in lines)


def _accept(view: DocView, raw_items: list[dict], source: str, stats: dict) -> list[dict]:
    out = []
    for it in raw_items:
        ids = view.locate(it["quote"], it.get("line_ids", []))
        if ids is None:
            stats["quotes_not_found"] += 1
            stats["dropped"].append({"quote": it["quote"][:160], "line_ids": it.get("line_ids", []),
                                     "pass": source})
            continue
        out.append({**it, "line_ids": ids, "pass": source})
    return out


def _dedupe(items: list[dict]) -> list[dict]:
    seen: list[dict] = []
    for it in items:
        q = norm(it["quote"])
        dup = False
        for s in seen:
            sq = norm(s["quote"])
            if q == sq or ((q in sq or sq in q) and set(it["line_ids"]) & set(s["line_ids"])):
                dup = True
                if len(q) > len(sq):  # keep the fuller quote
                    s.update({k: it[k] for k in ("quote", "line_ids")})
                break
        if not dup:
            seen.append(it)
    return seen


def covered_lines(items: list[dict]) -> set[str]:
    return {i for it in items for i in it["line_ids"]}


def suspicious_lines(view: DocView, items: list[dict]) -> list:
    """Lines with obligation words that no extracted requirement points to."""
    cov = covered_lines(items)
    return [ln for ln in view.lines if ln.kind != "heading" and ln.id not in cov and OBLIGATION_WORDS.search(ln.text)]


def extract(view: DocView, ask, company: str, workers: int = 4, sweep: bool = True) -> dict:
    """`ask(system, user, schema, key) -> dict` is a recorded brain."""
    system = prompt("extract", company)
    chunks = view.chunks(2)
    stats = {"chunks": len(chunks), "quotes_not_found": 0, "dropped": [], "sweep_lines": 0, "sweep_added": 0}

    def run(n_chunk):
        n, lines = n_chunk
        user = f"Document {view.doc_id}, pages {lines[0].page}-{lines[-1].page}:\n\n{_chunk_text(lines)}"
        return ask(system, user, SCHEMA, f"{view.doc_id}/extract/{n:02d}")

    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(run, enumerate(chunks)))
    items: list[dict] = []
    injections: list[dict] = []
    for res in results:
        items += _accept(view, res["items"], "pass1", stats)
        injections += res.get("injections", [])
    items = _dedupe(items)
    pass1_count = len(items)

    if sweep:
        sus = suspicious_lines(view, items)
        stats["sweep_lines"] = len(sus)
        if sus:
            found = "\n".join(f"- {it['quote'][:140]}" for it in items)
            batches = [sus[i:i + 25] for i in range(0, len(sus), 25)]
            sweep_system = prompt("sweep", company)

            def run_sweep(n_batch):
                n, batch = n_batch
                user = (f"Document {view.doc_id}. Lines to check:\n\n{_chunk_text(batch)}\n\n"
                        f"Requirements found so far ({len(items)}):\n{found}")
                return ask(sweep_system, user, SCHEMA, f"{view.doc_id}/sweep/{n:02d}")

            with ThreadPoolExecutor(max_workers=workers) as ex:
                sweep_results = list(ex.map(run_sweep, enumerate(batches)))
            added = []
            for res in sweep_results:
                added += _accept(view, res["items"], "sweep", stats)
                injections += res.get("injections", [])
            before = len(items)
            items = _dedupe(items + added)
            stats["sweep_added"] = len(items) - before

    for n, it in enumerate(sorted(items, key=lambda it: _order(view, it)), 1):
        it["id"] = f"{view.doc_id}-{n:03d}"
    items.sort(key=lambda it: it["id"])
    still = suspicious_lines(view, items)
    return {
        "doc_id": view.doc_id,
        "requirements": items,
        "pass1_count": pass1_count,
        "injections": _dedupe_inj(injections),
        "hidden_text": [{"id": h["id"], "page": h["page"], "text": h["text"]} for h in view.hidden],
        "unreviewed_obligation_lines": [{"id": ln.id, "page": ln.page, "text": ln.text[:300]} for ln in still],
        "stats": stats,
    }


def _order(view: DocView, it: dict) -> tuple:
    idx = {ln.id: n for n, ln in enumerate(view.lines)}
    first = min(idx.get(i, 10**6) for i in it["line_ids"])
    return (first, norm(view.by_id[it["line_ids"][0]].text).find(norm(it["quote"])[:30]))


def _dedupe_inj(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        k = norm(it["quote"])[:80]
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out
