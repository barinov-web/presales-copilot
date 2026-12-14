"""Step 5: the draft package for the bid team. Built by code from the checked results; the model writes none of it.

Files in results/runs/<run>/<doc>/draft/:
  matrix.csv, matrix.xlsx   compliance matrix (one row per requirement)
  proposal.html, proposal.docx   the proposal draft as the buyer would read it: answers, price in the
                            tender's currency (lines still to be priced are marked, so is the total),
                            references that may be named, what is not included. No floor, no deal rows,
                            no internal questions.
  review.html               the bid team's internal sheet: counts, go/no-go, price in PLN with the floor and
                            the deals.csv rows behind every line, questions for owners and for the buyer,
                            assumptions
  crm.json                  deal fields for a CRM (mock; nothing is sent)
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from html import escape
from pathlib import Path

from docx import Document
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .kb import KB, load_references
from .pricing import load_config

L = {
    "pl": {"draft": "PROJEKT — do weryfikacji przez zespół ofertowy, nie do wysłania",
           "summary": "Podsumowanie", "matrix": "Macierz zgodności", "price": "Cena",
           "refs": "Referencje", "excl": "Czego oferta nie obejmuje", "open": "Otwarte kwestie",
           "assump": "Założenia", "req": "Wymaganie", "status": "Status", "answer": "Odpowiedź",
           "source": "Źródło", "item": "Pozycja", "qty": "Ilość", "net": "Cena netto (PLN)",
           "floor": "Próg minimalny (PLN)", "rows": "Wiersze w deals.csv", "total": "Razem netto",
           "gross": "Razem brutto", "none": "brak",
           "st": {"comply": "spełnia", "partial": "częściowo", "not_comply": "nie spełnia",
                  "expert": "pytanie do eksperta", "action": "zadanie zespołu"},
           "ask": "brak porównywalnej transakcji — cenę ustala człowiek",
           "below": "poniżej progu — decyzja człowieka",
           "anon": "polska gmina (nazwa zamawiającego nie może być ujawniona)",
           "review": "ARKUSZ WEWNĘTRZNY zespołu ofertowego — nie dla zamawiającego",
           "netc": "Cena netto ({c})", "todo": "do wyceny", "total_part": "Razem netto za wycenione pozycje",
           "incomplete": "Cena nie jest kompletna: {n} poz. czeka na wycenę.",
           "pending": "[do uzupełnienia — pytanie do: {o}]", "task": "[zadanie zespołu] {a}",
           "buyer_q": "Pytania do zamawiającego", "gng": "Rekomendacja go/no-go", "budget": "Budżet zamawiającego",
           "fxnote": "Kwoty w {c} przeliczone z PLN po kursie {fx} PLN/{c} (przykładowy kurs, do potwierdzenia)."},
    "en": {"draft": "DRAFT — for review by the bid team, not for sending",
           "summary": "Summary", "matrix": "Compliance matrix", "price": "Price",
           "refs": "References", "excl": "Not included in this offer", "open": "Open questions",
           "assump": "Assumptions", "req": "Requirement", "status": "Status", "answer": "Answer",
           "source": "Source", "item": "Item", "qty": "Quantity", "net": "Net price (PLN)",
           "floor": "Floor (PLN)", "rows": "Rows in deals.csv", "total": "Total net", "gross": "Total gross",
           "none": "none",
           "st": {"comply": "complies", "partial": "partly", "not_comply": "does not comply",
                  "expert": "needs an expert", "action": "bid-team task"},
           "ask": "no comparable deal — a person sets the price",
           "below": "under the floor — a person decides",
           "anon": "a Polish municipality (the client may not be named)",
           "review": "INTERNAL SHEET for the bid team — not for the buyer",
           "netc": "Net price ({c})", "todo": "to be priced", "total_part": "Total net for the priced lines",
           "incomplete": "The price is not complete: {n} line(s) are still to be priced.",
           "pending": "[open — question for: {o}]", "task": "[bid-team task] {a}",
           "buyer_q": "Questions for the buyer", "gng": "Go / no-go suggestion", "budget": "Buyer's budget",
           "fxnote": "Amounts in {c} converted from PLN at {fx} PLN/{c} (an example rate, to be confirmed)."},
}
SCOPE_TAG = {"portal_platform": "portal", "e_service": "portal", "ai_assistant": "ai_assistant",
             "crm_integration": "crm_integration", "data_migration": "data_migration",
             "accessibility_audit": "accessibility_audit", "maintenance": "maintenance", "sso": "sso_integration",
             "mobile_app": "mobile_app", "training": "training"}


def money(x: float | None) -> str:
    return "—" if x is None else f"{x:,.0f}".replace(",", " ")


def matrix_rows(reqs: list[dict], answers: list[dict]) -> list[dict]:
    ans = {a["id"]: a for a in answers}
    rows = []
    for r in reqs:
        a = ans.get(r["id"])
        rows.append({
            "id": r["id"], "type": r["type"], "requirement": r["quote"], "pages": r["line_ids"],
            "status": a["status"] if a else ("criterion" if r["type"] == "criterion" else ""),
            "answer": a["answer"] if a else "", "confidence": a["confidence"] if a else "",
            "sources": "; ".join(dict.fromkeys(
                f"{c['kb_id']} ({c['source_doc']}" + (f", {c['approved']})" if c.get("approved") else ")")
                for c in a["citations"]))
            if a else "",
            "owner": a["owner"] if a else "", "expert_question": a["expert_question"] if a else "",
            "flags": "; ".join(a["flags"]) if a else "",
        })
    return rows


def pick_references(facts: dict, lang: str) -> list[dict]:
    tags = {SCOPE_TAG[s["component"]] for s in facts.get("scope", []) if s["component"] in SCOPE_TAG}
    out = []
    for r in load_references():
        if r["nda"] == "confidential" or not r.get("completed"):
            continue
        overlap = sorted(tags & set(r["scope_tags"]))
        if not overlap:
            continue
        name = r["client"] if r["can_be_named"] else L[lang]["anon"]
        out.append({"ref_id": r["ref_id"], "name": name, "summary": r["summary_en"], "completed": r["completed"],
                    "value_pln_gross": r["value_pln_gross"], "matches": overlap, "named": r["can_be_named"]})
    out.sort(key=lambda x: (-len(x["matches"]), x["ref_id"]))
    return out[:3]


def offer_prices(priced: dict, facts: dict) -> dict:
    """The price as the buyer sees it: in the tender's currency, no floor, unpriced lines marked.
    Every amount is a price line (or their sum) converted by the configured example rate."""
    cur = ((facts.get("budget") or {}).get("currency") or "PLN").upper()
    cur = cur if cur in ("PLN", "EUR") else "PLN"
    fx = load_config()["fx"]["EUR_PLN"] if cur == "EUR" else 1.0
    lines, todo = [], 0
    for ln in priced["lines"]:
        ok = ln["status"] == "priced" and ln["price"] is not None
        todo += not ok
        lines.append({"name": ln["name"], "qty": f"{ln['quantity']:g} {ln['unit']}",
                      "price": round(ln["price"] / fx) if ok else None})
    total = sum(x["price"] for x in lines if x["price"] is not None)
    return {"currency": cur, "fx": fx, "lines": lines, "total_net": total, "to_price": todo,
            "total_gross": round(total * (1 + priced["vat_rate"])) if cur == "PLN" else None}


def build_draft(doc: dict, reqs: list[dict], answers: list[dict], facts: dict, priced: dict, gng: dict,
                kb: KB, out: Path) -> dict:
    lang = doc["language"]
    t = L[lang]
    d = out / "draft"
    d.mkdir(parents=True, exist_ok=True)
    rows = matrix_rows(reqs, answers)
    refs = pick_references(facts, lang)
    counts: dict[str, int] = {}
    for a in answers:
        counts[a["status"]] = counts.get(a["status"], 0) + 1
    exclusions = [{"ids": [a["id"]], "text": next(r["summary_en"] for r in reqs if r["id"] == a["id"])}
                  for a in answers if a["status"] == "not_comply"]
    open_q = [{"ids": [a["id"]], "owner": a["owner"], "text": a["expert_question"]}
              for a in answers if a["status"] == "expert"]

    with (d / "matrix.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["id"], lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "pages": " ".join(r["pages"])})
    _xlsx(rows, d / "matrix.xlsx")

    offer = offer_prices(priced, facts)
    package = {"doc": doc, "language": lang, "counts": counts, "matrix": rows, "price": priced, "offer": offer,
               "references": refs, "exclusions": exclusions, "open_questions": open_q,
               "questions_for_buyer": gng["questions_for_buyer"], "gonogo": gng["recommendation"],
               "gonogo_decision": gng["decision"]}
    html = _html(package, t)
    review = _review_html(package, t)
    (d / "proposal.html").write_text(html, "utf-8")
    (d / "review.html").write_text(review, "utf-8")
    _docx(package, t, d / "proposal.docx")
    crm = {"deal_name": f"{doc['buyer']} — {doc['title']}"[:120], "stage": "proposal draft",
           "amount_net_pln": priced["total_net"] if not any(f["kind"] in ("ask_human", "below_floor")
                                                            for f in priced["flags"]) else None,
           "amount_note": "empty while a price line waits for a person" if any(
               f["kind"] in ("ask_human", "below_floor") for f in priced["flags"]) else "",
           "floor_net_pln": priced["floor_net"], "go_no_go": gng["recommendation"],
           "go_no_go_decision": gng["decision"], "deadline": (facts.get("deadline") or {}).get("date"),
           "open_questions": len(open_q), "sent": False}
    (d / "crm.json").write_text(json.dumps(crm, ensure_ascii=False, indent=1) + "\n", "utf-8")
    package["html"] = html
    package["review_html"] = review
    package["crm"] = crm
    return package


def _xlsx(rows: list[dict], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Compliance matrix"
    heads = ["id", "type", "requirement", "status", "answer", "confidence", "sources", "owner", "expert_question",
             "flags"]
    ws.append(heads)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    colors = {"comply": "D9F2E3", "partial": "FFF1C7", "not_comply": "F9D7D3", "expert": "FCE4C4", "action": "E2E8F5"}
    for r in rows:
        ws.append([r[h] for h in heads])
        fill = colors.get(r["status"])
        if fill:
            ws.cell(ws.max_row, 4).fill = PatternFill("solid", fgColor=fill)
    for col, width in zip("ABCDEFGHIJ", [11, 11, 60, 12, 60, 11, 40, 22, 45, 40], strict=True):
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    wb.properties.creator = "presales-copilot"
    wb.properties.created = wb.properties.modified = datetime(2026, 12, 14)
    wb.save(path)


def _price_rows(priced: dict, t: dict) -> list[list[str]]:
    out = []
    for ln in priced["lines"]:
        note = t["ask"] if ln["status"] == "ask_human" else (t["below"] if ln["status"] == "below_floor" else "")
        out.append([ln["name"], f"{ln['quantity']:g} {ln['unit']}", money(ln["price"]), money(ln["floor"]),
                    ", ".join(str(r) for r in ln["rows"]) or "—", note])
    return out


def _html(p: dict, t: dict) -> str:
    doc = p["doc"]
    e = escape
    parts = [f"<!doctype html><html lang='{p['language']}'><meta charset='utf-8'><title>{e(doc['title'])}</title>",
             "<style>body{font:14px/1.5 system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem}"
             "table{border-collapse:collapse;width:100%;font-size:12.5px}td,th{border:1px solid #bbb;padding:4px 6px;"
             "vertical-align:top;text-align:left}.banner{background:#fff3cd;padding:.6rem;border:1px solid #e0c36b}"
             "</style>",
             f"<p class='banner'><b>{e(t['draft'])}</b></p>",
             f"<h1>{e(doc['title'])}</h1><p>{e(doc['buyer'])} · {e(doc['reference_no'])}</p>",
             ]
    parts.append(f"<h2>{t['matrix']}</h2><table><tr><th>ID</th><th>{t['req']}</th><th>{t['status']}</th>"
                 f"<th>{t['answer']}</th></tr>")
    for r in p["matrix"]:
        if r["type"] == "criterion":
            continue
        parts.append(f"<tr><td>{e(r['id'])}</td><td>{e(r['requirement'])}</td>"
                     f"<td>{e(t['st'].get(r['status'], r['status']))}</td><td>{e(_buyer_answer(r, t))}</td></tr>")
    parts.append("</table>")
    parts.append(_offer_price_html(p, t))
    parts.append(f"<h2>{t['refs']}</h2><ul>")
    for r in p["references"]:
        parts.append(f"<li>{e(r['name'])} ({e(r['completed'])}): {e(r['summary'])}</li>")
    parts.append(f"</ul><h2>{t['excl']}</h2><ul>")
    for x in p["exclusions"] or [{"ids": [], "text": t["none"]}]:
        parts.append(f"<li>{e(', '.join(x['ids']))} {e(x['text'])}</li>")
    parts.append("</ul></html>")
    return "\n".join(parts)


def _docx(p: dict, t: dict, path: Path) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)
    doc.add_paragraph(t["draft"]).runs[0].bold = True
    doc.add_heading(p["doc"]["title"], level=1)
    doc.add_paragraph(f"{p['doc']['buyer']} · {p['doc']['reference_no']}")
    doc.add_heading(t["matrix"], level=2)
    rows = [r for r in p["matrix"] if r["type"] != "criterion"]
    tbl = doc.add_table(rows=1, cols=4)
    tbl.style = "Table Grid"
    for c, h in zip(tbl.rows[0].cells, ["ID", t["req"], t["status"], t["answer"]], strict=True):
        c.text = h
    for r in rows:
        cells = tbl.add_row().cells
        cells[0].text, cells[1].text = r["id"], r["requirement"]
        cells[2].text, cells[3].text = t["st"].get(r["status"], r["status"]), _buyer_answer(r, t)
    o = p["offer"]
    doc.add_heading(t["price"], level=2)
    pt = doc.add_table(rows=1, cols=3)
    pt.style = "Table Grid"
    for c, h in zip(pt.rows[0].cells, [t["item"], t["qty"], t["netc"].format(c=o["currency"])], strict=True):
        c.text = h
    for ln in o["lines"]:
        for c, v in zip(pt.add_row().cells, [ln["name"], ln["qty"], money(ln["price"]) if ln["price"] is not None
                                             else t["todo"]], strict=True):
            c.text = v
    total = f"{t['total_part']}: {money(o['total_net'])} {o['currency']}"
    if o["total_gross"] is not None:
        total += f" · {t['gross']}: {money(o['total_gross'])} {o['currency']}"
    doc.add_paragraph(total)
    if o["to_price"]:
        doc.add_paragraph(t["incomplete"].format(n=o["to_price"])).runs[0].bold = True
    if o["currency"] != "PLN":
        doc.add_paragraph(t["fxnote"].format(c=o["currency"], fx=o["fx"]))
    doc.add_heading(t["refs"], level=2)
    for r in p["references"]:
        doc.add_paragraph(f"{r['name']} ({r['completed']}): {r['summary']}", style="List Bullet")
    doc.add_heading(t["excl"], level=2)
    for x in p["exclusions"] or [{"ids": [], "text": t["none"]}]:
        doc.add_paragraph(f"{', '.join(x['ids'])} {x['text']}", style="List Bullet")
    doc.core_properties.author = "presales-copilot"
    doc.save(path)


def _buyer_answer(r: dict, t: dict) -> str:
    if r["status"] == "expert" or not r["answer"].strip():
        return t["pending"].format(o=r["owner"] or "Bid Manager")
    if r["status"] == "action":
        return t["task"].format(a=r["answer"])
    return r["answer"]


def _offer_price_html(p: dict, t: dict) -> str:
    e, o = escape, p["offer"]
    rows = [f"<section id='price'><h2>{t['price']}</h2><table><tr><th>{t['item']}</th><th>{t['qty']}</th>"
            f"<th>{t['netc'].format(c=o['currency'])}</th></tr>"]
    for ln in o["lines"]:
        rows.append(f"<tr><td>{e(ln['name'])}</td><td>{e(ln['qty'])}</td>"
                    f"<td>{money(ln['price']) if ln['price'] is not None else e(t['todo'])}</td></tr>")
    rows.append(f"<tr><th>{t['total_part']}</th><td></td><th>{money(o['total_net'])}</th></tr>")
    if o["total_gross"] is not None:
        rows.append(f"<tr><th>{t['gross']}</th><td></td><th>{money(o['total_gross'])}</th></tr>")
    rows.append("</table>")
    if o["to_price"]:
        rows.append(f"<p><b>{e(t['incomplete'].format(n=o['to_price']))}</b></p>")
    if o["currency"] != "PLN":
        rows.append(f"<p>{e(t['fxnote'].format(c=o['currency'], fx=o['fx']))}</p>")
    rows.append("</section>")
    return "\n".join(rows)


def _review_html(p: dict, t: dict) -> str:
    """The bid team's internal sheet: everything the proposal leaves out on purpose."""
    doc, e, pr = p["doc"], escape, p["price"]
    parts = [f"<!doctype html><html lang='{p['language']}'><meta charset='utf-8'><title>{e(doc['title'])}</title>",
             "<style>body{font:14px/1.5 system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem}"
             "table{border-collapse:collapse;width:100%;font-size:12.5px}td,th{border:1px solid #bbb;padding:4px 6px;"
             "vertical-align:top;text-align:left}.banner{background:#f9d7d3;padding:.6rem;border:1px solid #d98b82}"
             "</style>",
             f"<p class='banner'><b>{e(t['review'])}</b></p>",
             f"<h1>{e(doc['title'])}</h1><p>{e(doc['buyer'])} · {e(doc['reference_no'])}</p>",
             f"<h2>{t['gng']}</h2><p><b>{e(p['gonogo'])}</b> · {e(p['gonogo_decision'])}</p>",
             f"<h2>{t['summary']}</h2><ul>"]
    for k, v in sorted(p["counts"].items()):
        parts.append(f"<li>{e(t['st'].get(k, k))}: {v}</li>")
    parts.append(f"</ul><section id='price'><h2>{t['price']}</h2><table><tr><th>{t['item']}</th>"
                 f"<th>{t['qty']}</th><th>{t['net']}</th><th>{t['floor']}</th><th>{t['rows']}</th><th></th></tr>")
    for row in _price_rows(pr, t):
        parts.append("<tr>" + "".join(f"<td>{e(c)}</td>" for c in row) + "</tr>")
    parts.append(f"<tr><th>{t['total']}</th><td></td><th>{money(pr['total_net'])}</th>"
                 f"<th>{money(pr['floor_net'])}</th><td></td><td></td></tr>")
    if pr.get("budget_net_pln"):
        parts.append(f"<tr><th>{t['budget']}</th><td></td><th>{money(pr['budget_net_pln'])}</th>"
                     "<td></td><td></td><td></td></tr>")
    parts.append("</table>")
    for f in pr["flags"]:
        parts.append(f"<p>⚠ {e(f['text'])}</p>")
    parts.append(f"</section><h2>{t['open']}</h2><ul>")
    for q in p["open_questions"]:
        parts.append(f"<li>{e(q['ids'][0])} → {e(q['owner'])}: {e(q['text'])}</li>")
    parts.append(f"</ul><h2>{t['buyer_q']}</h2><ul>")
    for q in p["questions_for_buyer"]:
        parts.append(f"<li>{e(', '.join(q['ids']))}: {e(q['text'])}</li>")
    a = pr["assumptions"]
    parts.append(f"</ul><h2>{t['assump']}</h2><ul><li>{e(a['indexation'])}</li><li>{e(a['fx'])}</li>"
                 f"<li>{e(a['cost_rate'])}; reserve {a['risk_reserve']:.0%}</li></ul></html>")
    return "\n".join(parts)
