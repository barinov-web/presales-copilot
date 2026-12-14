"""Read a tender PDF into blocks: paragraphs, table cells, footnotes and headings, each with page and position.

Text that a reader cannot see (white or near-white letters) is kept apart in `hidden`: it is reported to the
person and never sent to the model. The header and the page-number footer are dropped.
"""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

HEADER_LIMIT = 46.0   # points from the top: running header
FOOTER_LIMIT = 45.0   # points from the bottom: page numbers
NEW_BLOCK_GAP = 4.6   # vertical gap (points) between lines that starts a new block
SPACES = re.compile(r"\s+")


def _is_white(color) -> bool:
    if color is None:
        return False
    if isinstance(color, (int, float)):
        color = (color,)
    color = tuple(float(c) for c in color)
    if len(color) == 1:
        return color[0] >= 0.95
    if len(color) == 3:
        return min(color) >= 0.95
    if len(color) == 4:  # CMYK: white is (0, 0, 0, 0)
        return max(color) <= 0.05
    return False


def norm(text: str) -> str:
    return SPACES.sub(" ", text).strip()


def _lines_to_blocks(lines: list[dict], page_no: int, prefix: str, hidden: bool) -> list[dict]:
    blocks: list[dict] = []
    cur: list[dict] = []

    def close():
        if not cur:
            return
        size = sum(ln["size"] for ln in cur) / len(cur)
        bold = all(ln["bold"] for ln in cur)
        text = norm(" ".join(ln["text"] for ln in cur))
        if hidden:
            kind = "hidden"
        elif bold and size >= 10:
            kind = "heading"
        elif size < 8:
            kind = "footnote"
        else:
            kind = "paragraph"
        blocks.append({
            "id": f"{prefix}{page_no:02d}-{len(blocks) + 1:02d}",
            "page": page_no, "kind": kind, "text": text,
            "bbox": [round(min(ln["x0"] for ln in cur), 1), round(cur[0]["top"], 1),
                     round(max(ln["x1"] for ln in cur), 1), round(cur[-1]["bottom"], 1)],
        })
        cur.clear()

    for ln in lines:
        if cur:
            prev = cur[-1]
            gap = ln["top"] - prev["bottom"]
            if gap > NEW_BLOCK_GAP or abs(ln["size"] - prev["size"]) > 1.2 or ln["bold"] != prev["bold"]:
                close()
        cur.append(ln)
    close()
    return blocks


def _lines(page) -> list[dict]:
    out = []
    for ln in page.extract_text_lines(return_chars=True, keep_blank_chars=False):
        chars = [c for c in ln["chars"] if c["text"].strip()]
        if not chars:
            continue
        sizes = sorted(c["size"] for c in chars)
        size = sizes[len(sizes) // 2]  # median: superscript footnote numbers do not change the size
        bold = sum("Bold" in c["fontname"] for c in chars) > len(chars) / 2
        out.append({"text": ln["text"], "x0": ln["x0"], "x1": ln["x1"], "top": ln["top"],
                    "bottom": ln["bottom"], "size": size, "bold": bold})
    return out


def _key(c: dict) -> tuple:
    return (round(c["x0"], 2), round(c["top"], 2), c["text"])


def _superscripts(page) -> set[tuple]:
    """ids of footnote-number characters: a smaller digit raised above the character before it."""
    out, chars = set(), page.chars
    for i in range(1, len(chars)):
        c, prev = chars[i], chars[i - 1]
        if (c["text"].isdigit() and c["size"] < 0.9 * prev["size"] and c["bottom"] < prev["bottom"] - 1
                and abs(c["x0"] - prev["x1"]) < 3):
            out.add(_key(c))
        elif c["text"].isdigit() and i > 1 and _key(prev) in out and abs(c["size"] - prev["size"]) < 0.01:
            out.add(_key(c))  # second digit of a two-digit footnote number
    return out


def parse_pdf(path: Path) -> dict:
    blocks: list[dict] = []
    hidden: list[dict] = []
    with pdfplumber.open(path) as pdf:
        first = pdf.pages[0]
        size = [float(first.width), float(first.height)]
        for page_no, page in enumerate(pdf.pages, 1):
            h = float(page.height)
            body = page.crop((0, HEADER_LIMIT, float(page.width), h - FOOTER_LIMIT))
            tables = body.find_tables()
            boxes = [t.bbox for t in tables]

            sup = _superscripts(page)

            def inside(obj, boxes=boxes):
                cx, cy = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
                return any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes)

            def keep(o, sup=sup, inside=inside):
                return o.get("object_type") != "char" or (
                    not _is_white(o.get("non_stroking_color")) and not inside(o) and _key(o) not in sup)

            visible = body.filter(keep)
            invisible = body.filter(lambda o: o.get("object_type") == "char"
                                    and _is_white(o.get("non_stroking_color")))
            blocks += _lines_to_blocks(_lines(visible), page_no, "p", hidden=False)
            hidden += _lines_to_blocks(_lines(invisible), page_no, "h", hidden=True)

            for ti, table in enumerate(tables, 1):
                for ri, row in enumerate(table.rows):
                    for ci, cell in enumerate(row.cells):
                        if cell is None:
                            continue  # covered by a merged cell
                        crop = body.crop(cell).filter(lambda o: o.get("object_type") != "char"
                                                      or not _is_white(o.get("non_stroking_color")))
                        text = norm(" ".join(ln["text"] for ln in _lines(crop)))
                        if not text:
                            continue
                        blocks.append({
                            "id": f"p{page_no:02d}-t{ti}-r{ri}c{ci}", "page": page_no,
                            "kind": "table_header" if ri == 0 else "table_cell", "text": text,
                            "bbox": [round(v, 1) for v in cell], "table": f"p{page_no:02d}-t{ti}",
                            "row": ri, "col": ci,
                        })
            # keep reading order: by page, then top, then left
            blocks.sort(key=lambda b: (b["page"], b["bbox"][1], b["bbox"][0]))
        pages = len(pdf.pages)
    return {"pages": pages, "page_size": size, "blocks": blocks, "hidden": hidden}
