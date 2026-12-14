"""Build every synthetic input from the sources in data/source/ (seeded, so the result is always the same).

Outputs:
  data/rfps/<doc>.pdf        the tender documents
  data/truth/<doc>.json      what is really in each tender (requirements, types, expected answers, traps)
  data/parsed/<doc>.json     the PDF read back into blocks (what the pipeline works on)
  data/kb/kb.jsonl, references.json, data/calls/<call>.json   with the fictional names filled in
  data/deals/deals.csv       past deals, generated from config/pricing.json

`presales generate --check` rebuilds everything in a temporary folder and compares it with the committed
files, so CI proves the data is exactly what the generator makes.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

from . import CONFIG_DIR, DATA_DIR
from .parse import parse_pdf
from .render import fill, render, scenario_names

SOURCE = DATA_DIR / "source"


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def _fill_obj(obj, names):
    if isinstance(obj, str):
        return fill(obj, names)
    if isinstance(obj, list):
        return [_fill_obj(x, names) for x in obj]
    if isinstance(obj, dict):
        return {k: _fill_obj(v, names) for k, v in obj.items()}
    return obj


def make_deals() -> str:
    cfg = json.loads((CONFIG_DIR / "pricing.json").read_text("utf-8"))
    gen = cfg["deal_generator"]
    rnd = random.Random(gen["seed"])
    sectors = {"public": ["city office", "county office", "regional transport authority", "water utility",
                          "public library network"],
               "private": ["logistics", "insurance", "retail", "housing developer", "credit union",
                           "energy distributor"]}
    rows = []
    start, end = date(2022, 1, 10), date(2026, 11, 28)
    span = (end - start).days
    for comp in cfg["components"]:
        g = gen[comp]
        n_won = g["deals"]
        n_lost = 1 if n_won >= 5 else 0
        for i in range(n_won + n_lost):
            closed = start + timedelta(days=rnd.randrange(span))
            lo, hi = g["qty"]
            qty = lo if lo == hi else rnd.randint(lo, hi)
            years_back = (date(2026, 6, 30) - closed).days / 365.25
            unit = g["price"] * (1 - 0.04) ** max(0.0, years_back) * (1 + rnd.uniform(-g["spread"], g["spread"]))
            ctype = rnd.choice(["public", "private"])
            currency = "EUR" if ctype == "private" and rnd.random() < 0.25 else "PLN"
            price = unit * qty / (4.25 if currency == "EUR" else 1.0)
            hours = g["hours"] * qty * (1 + rnd.uniform(-0.12, 0.12))
            rows.append({"closed": closed.isoformat(), "outcome": "lost" if i >= n_won else "won",
                         "client_type": ctype, "sector": rnd.choice(sectors[ctype]), "component": comp,
                         "quantity": qty, "price_net": round(price, -2), "currency": currency,
                         "hours": round(hours)})
    rows.sort(key=lambda r: (r["closed"], r["component"]))
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["row", "deal_id", "closed", "outcome", "client_type", "sector", "component", "quantity",
                "price_net", "currency", "hours"])
    deal_no, last_key = 0, None
    for i, r in enumerate(rows, 1):
        key = (r["closed"][:7], r["client_type"], r["sector"])
        if key != last_key:
            deal_no += 1
            last_key = key
        w.writerow([i, f"D-{deal_no:03d}", r["closed"], r["outcome"], r["client_type"], r["sector"],
                    r["component"], r["quantity"], int(r["price_net"]), r["currency"], r["hours"]])
    return out.getvalue()


def build(out_dir: Path) -> list[Path]:
    names = scenario_names()
    written: list[Path] = []

    def write(rel: str, text: str | bytes) -> None:
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, "utf-8")
        written.append(p)

    for src_path in sorted((SOURCE / "rfps").glob("*.json")):
        source = json.loads(src_path.read_text("utf-8"))
        doc = source["doc_id"]
        pdf = out_dir / "rfps" / f"{doc}.pdf"
        truth = render(source, pdf)
        written.append(pdf)
        parsed = parse_pdf(pdf)
        truth["pages"] = parsed["pages"]
        write(f"truth/{doc}.json", _dump(truth))
        write(f"parsed/{doc}.json", _dump({"doc_id": doc, **parsed}))

    kb_lines = [json.dumps(_fill_obj(json.loads(line), names), ensure_ascii=False)
                for line in (SOURCE / "kb.jsonl").read_text("utf-8").splitlines() if line.strip()]
    write("kb/kb.jsonl", "\n".join(kb_lines) + "\n")
    write("kb/references.json", _dump(_fill_obj(json.loads((SOURCE / "references.json").read_text("utf-8")),
                                                names)))
    for call in sorted((SOURCE / "calls").glob("*.json")):
        write(f"calls/{call.name}", _dump(_fill_obj(json.loads(call.read_text("utf-8")), names)))
    write("deals/deals.csv", make_deals())
    return written


def generate(check: bool = False) -> int:
    if not check:
        for sub in ("rfps", "truth", "parsed", "kb", "calls", "deals"):
            shutil.rmtree(DATA_DIR / sub, ignore_errors=True)
        files = build(DATA_DIR)
        print(f"wrote {len(files)} files under {DATA_DIR}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        files = build(Path(tmp))
        bad = []
        for f in files:
            rel = f.relative_to(tmp)
            committed = DATA_DIR / rel
            if f.suffix == ".pdf":
                # PDF bytes depend on the platform's zlib; the PDF's content is compared through parsed/<doc>.json
                if not committed.exists():
                    bad.append(str(rel))
                continue
            if not committed.exists() or _sha(committed) != _sha(f):
                bad.append(str(rel))
        expected = {str(f.relative_to(tmp)) for f in files}
        for sub in ("rfps", "truth", "parsed", "kb", "calls", "deals"):
            for f in (DATA_DIR / sub).rglob("*"):
                if f.is_file() and str(f.relative_to(DATA_DIR)) not in expected:
                    bad.append(f"extra: {f.relative_to(DATA_DIR)}")
    if bad:
        print("committed data differs from the generator:\n  " + "\n  ".join(bad))
        return 1
    print(f"ok: {len(files)} files match the generator")
    return 0


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()
