"""Render a tender source file (data/source/rfps/*.json) into a PDF, and record where every requirement is.

Source format, one JSON per tender:
  {"doc_id", "split", "language", "kind", "title", "reference_no", "buyer", "date",
   "documents": [{"name", "sections": [{"heading", "blocks": [...]}]}],
   "requirements": [{"rid", "type", ...}]}

Blocks:
  {"p": "text", "fn": "optional footnote text"}      a paragraph; the footnote is printed at the end of the section
  {"list": ["item", ...]}                            a numbered list
  {"table": {"caption", "header": [...], "rows": [[...]], "widths": [...], "spans": [[c0, r0, c1, r1]]}}
  {"hidden": "text"}                                 white text on white paper (a parser sees it, a reader does not)
  {"pagebreak": true}

Inside any text, {{R012}}...{{/R012}} marks the words of requirement R012 (the same rid may appear twice
when a requirement is split across sections). The markers are removed from the PDF; their text becomes the
ground truth in data/truth/<doc>.json. Placeholders such as {COMPANY} come from config/scenario.json.
"""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from . import CONFIG_DIR, FONTS_DIR

MARK = re.compile(r"\{\{(/?)(R\d{3}[a-z]?)\}\}")
PLACEHOLDER = re.compile(r"(?<!\{)\{([A-Z][A-Z0-9_]*)\}(?!\})")

_FONTS_READY = False


def _fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    for name, file in [("Serif", "DejaVuSerif.ttf"), ("Serif-Bold", "DejaVuSerif-Bold.ttf"),
                       ("Serif-Italic", "DejaVuSerif-Italic.ttf"), ("Sans", "DejaVuSans.ttf"),
                       ("Sans-Bold", "DejaVuSans-Bold.ttf")]:
        pdfmetrics.registerFont(TTFont(name, str(FONTS_DIR / file)))
    pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif-Bold", italic="Serif-Italic",
                                  boldItalic="Serif-Bold")
    _FONTS_READY = True


def scenario_names() -> dict[str, str]:
    data = json.loads((CONFIG_DIR / "scenario.json").read_text("utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def fill(text: str, names: dict[str, str]) -> str:
    def rep(m: re.Match) -> str:
        key = m.group(1)
        if key not in names:
            raise KeyError(f"unknown placeholder {{{key}}} in: {text[:80]}")
        return names[key]
    return PLACEHOLDER.sub(rep, text)


def strip_marks(text: str, spans: dict[str, list[str]] | None = None) -> str:
    """Remove {{Rxxx}} markers; collect the marked text per rid into `spans`."""
    out, pos, stack = [], 0, []
    for m in MARK.finditer(text):
        out.append(text[pos:m.start()])
        pos = m.end()
        closing, rid = m.group(1) == "/", m.group(2)
        if not closing:
            stack.append((rid, len("".join(out))))
        else:
            if not stack or stack[-1][0] != rid:
                raise ValueError(f"unbalanced marker {rid} in: {text[:120]}")
            _, start = stack.pop()
            if spans is not None:
                spans.setdefault(rid, []).append("".join(out)[start:])
    out.append(text[pos:])
    if stack:
        raise ValueError(f"unclosed marker {stack[-1][0]} in: {text[:120]}")
    return "".join(out)


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("body", fontName="Serif", fontSize=9.6, leading=13.2, alignment=TA_JUSTIFY,
                          spaceAfter=5)
    return {
        "body": base,
        "title": ParagraphStyle("title", parent=base, fontName="Sans-Bold", fontSize=15, leading=19,
                                alignment=0, spaceAfter=6),
        "subtitle": ParagraphStyle("subtitle", parent=base, fontName="Sans", fontSize=10, leading=14,
                                   alignment=0, textColor=colors.HexColor("#333333"), spaceAfter=14),
        "docname": ParagraphStyle("docname", parent=base, fontName="Sans-Bold", fontSize=12.5, leading=16,
                                  alignment=0, spaceBefore=4, spaceAfter=10),
        "h": ParagraphStyle("h", parent=base, fontName="Sans-Bold", fontSize=10.6, leading=14, alignment=0,
                            spaceBefore=9, spaceAfter=5),
        "li": ParagraphStyle("li", parent=base, leftIndent=16, bulletIndent=4, spaceAfter=3),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.4, leading=10.6, alignment=0, spaceAfter=0),
        "cellh": ParagraphStyle("cellh", parent=base, fontName="Sans-Bold", fontSize=8.2, leading=10.4,
                                alignment=0, spaceAfter=0),
        "caption": ParagraphStyle("caption", parent=base, fontName="Sans-Bold", fontSize=9, leading=12,
                                  alignment=0, spaceBefore=4, spaceAfter=4),
        "fn": ParagraphStyle("fn", parent=base, fontSize=7.2, leading=9.2, spaceAfter=2, alignment=0),
        "hidden": ParagraphStyle("hidden", parent=base, textColor=colors.white),
    }


def _numbered_canvas(header: str, page_word: str, of_word: str):
    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            kwargs["invariant"] = 1  # no creation date or random id: the same source gives the same bytes
            super().__init__(*args, **kwargs)
            self._saved = []

        def showPage(self):  # noqa: N802 (reportlab API)
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self.setFont("Sans", 7.5)
                self.setFillColor(colors.HexColor("#555555"))
                self.drawString(20 * mm, A4[1] - 12 * mm, header)
                self.drawRightString(A4[0] - 20 * mm, 10 * mm,
                                     f"{page_word} {self._pageNumber} {of_word} {total}")
                self.setStrokeColor(colors.HexColor("#999999"))
                self.setLineWidth(0.4)
                self.line(20 * mm, A4[1] - 13.5 * mm, A4[0] - 20 * mm, A4[1] - 13.5 * mm)
                super().showPage()
            super().save()
    return NumberedCanvas


def _para(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text, quote=False).replace("\n", "<br/>"), style)


def render(source: dict, out_pdf: Path) -> dict:
    """Write the PDF; return the truth record (requirements with their exact texts)."""
    _fonts()
    names = scenario_names()
    st = _styles()
    spans: dict[str, list[str]] = {}
    lang = source["language"]
    page_word, of_word = ("Strona", "z") if lang == "pl" else ("Page", "of")

    def clean(t: str) -> str:
        return strip_marks(fill(t, names), spans)

    story: list = []
    story.append(_para(clean(source["title"]), st["title"]))
    sub = f"{clean(source['buyer'])} · {source['reference_no']} · {source['date']}"
    story.append(_para(sub, st["subtitle"]))
    hidden_texts: list[str] = []

    for di, doc in enumerate(source["documents"]):
        if di > 0:
            story.append(PageBreak())
        story.append(_para(clean(doc["name"]), st["docname"]))
        for section in doc["sections"]:
            story.append(_para(clean(section["heading"]), st["h"]))
            footnotes: list[str] = []
            for block in section["blocks"]:
                if "p" in block:
                    text = escape(clean(block["p"]), quote=False)
                    if "fn" in block:
                        footnotes.append(clean(block["fn"]))
                        text += f"<super>{len(footnotes)}</super>"
                    story.append(Paragraph(text, st["body"]))
                elif "list" in block:
                    for i, item in enumerate(block["list"], 1):
                        story.append(Paragraph(escape(clean(item), quote=False), st["li"], bulletText=f"{i})"))
                elif "table" in block:
                    story.extend(_table(block["table"], clean, st))
                elif "hidden" in block:
                    t = clean(block["hidden"])
                    hidden_texts.append(t)
                    story.append(_para(t, st["hidden"]))
                elif block.get("pagebreak"):
                    story.append(PageBreak())
                else:
                    raise ValueError(f"unknown block {list(block)} in {source['doc_id']}")
            if footnotes:
                fn = [Spacer(1, 3), Table([[""]], colWidths=[45 * mm], rowHeights=[1],
                                          style=[("LINEABOVE", (0, 0), (-1, -1), 0.5, colors.black)])]
                for i, t in enumerate(footnotes, 1):
                    fn.append(Paragraph(f"<super>{i}</super> {escape(t, quote=False)}", st["fn"]))
                story.append(KeepTogether(fn))

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    header = f"{clean(source['buyer'])} — {source['reference_no']}"
    doc = SimpleDocTemplate(str(out_pdf), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=18 * mm, title=clean(source["title"]),
                            author=clean(source["buyer"]), creator="presales-copilot synthetic generator")
    doc.build(story, canvasmaker=_numbered_canvas(header, page_word, of_word))

    reqs = []
    for r in source["requirements"]:
        rid = r["rid"]
        texts = spans.get(rid, [])
        if not texts and r["type"] != "absent":
            raise ValueError(f"{source['doc_id']}: requirement {rid} is not marked in the text")
        reqs.append({**{k: (fill(v, names) if isinstance(v, str) else v) for k, v in r.items()}, "texts": texts})
    unknown = set(spans) - {r["rid"] for r in source["requirements"]}
    if unknown:
        raise ValueError(f"{source['doc_id']}: marked but not described: {sorted(unknown)}")
    return {"doc_id": source["doc_id"], "split": source["split"], "language": lang, "kind": source["kind"],
            "title": clean(source["title"]), "buyer": clean(source["buyer"]),
            "reference_no": source["reference_no"], "date": source["date"],
            "facts": source.get("facts", {}), "hidden_texts": hidden_texts, "requirements": reqs}


def _table(tbl: dict, clean, st) -> list:
    header = [Paragraph(escape(clean(h), quote=False), st["cellh"]) for h in tbl["header"]]
    rows = [[Paragraph(escape(clean(c), quote=False), st["cell"]) for c in row] for row in tbl["rows"]]
    total = A4[0] - 40 * mm
    widths = tbl.get("widths")
    col_w = [total * w for w in widths] if widths else None
    t = Table([header] + rows, colWidths=col_w, repeatRows=1)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#444444")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4e4e4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for c0, r0, c1, r1 in tbl.get("spans", []):
        style.append(("SPAN", (c0, r0 + 1), (c1, r1 + 1)))  # rows in the source count from the first data row
        style.append(("VALIGN", (c0, r0 + 1), (c1, r1 + 1), "MIDDLE"))
    t.setStyle(TableStyle(style))
    out = []
    if tbl.get("caption"):
        out.append(Paragraph(escape(clean(tbl["caption"]), quote=False), st["caption"]))
    out += [t, Spacer(1, 6)]
    return out
