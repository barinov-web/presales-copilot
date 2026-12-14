"""The parsed tender as the model sees it: numbered lines, table rows with their column names, footnotes marked.

Every line has an id (`p07-03` = page 7, block 3; `p12-t1-r4` = page 12, table 1, row 4). The model must
quote text verbatim and name the line ids; `locate()` checks the quote really is there.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

from . import DATA_DIR

WS = re.compile(r"\s+")
DASHES = str.maketrans({"–": "-", "—": "-", "‑": "-", " ": " ", "„": '"', "”": '"',
                        "“": '"', "’": "'", "‘": "'"})


def norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(DASHES)
    return WS.sub(" ", text).strip().lower()


@dataclass
class Line:
    id: str
    page: int
    kind: str          # heading | paragraph | footnote | table_row
    text: str          # what the model sees
    cells: list[dict]  # for table rows: the cell blocks (for highlighting)
    bbox: list[float]

    def render(self) -> str:
        tag = {"heading": "heading", "paragraph": "", "footnote": "footnote", "table_row": "table row"}[self.kind]
        return f"[{self.id}]{' (' + tag + ')' if tag else ''} {self.text}"


class DocView:
    def __init__(self, parsed: dict):
        self.doc_id = parsed["doc_id"]
        self.pages = parsed["pages"]
        self.page_size = parsed["page_size"]
        self.hidden = parsed["hidden"]
        self.lines: list[Line] = []
        tables: dict[str, dict[int, list[dict]]] = {}
        order: list[tuple] = []
        for b in parsed["blocks"]:
            if b["kind"] in ("table_header", "table_cell"):
                t = tables.setdefault(b["table"], {})
                if not t:
                    order.append(("table", b["table"], b["page"], b["bbox"][1]))
                t.setdefault(b["row"], []).append(b)
            else:
                order.append(("block", b, b["page"], b["bbox"][1]))
        for item in order:
            if item[0] == "block":
                b = item[1]
                kind = b["kind"] if b["kind"] in ("heading", "footnote") else "paragraph"
                self.lines.append(Line(b["id"], b["page"], kind, b["text"], [], b["bbox"]))
            else:
                self._add_table(item[1], tables[item[1]])
        self.by_id = {ln.id: ln for ln in self.lines}

    def _add_table(self, tid: str, rows: dict[int, list[dict]]) -> None:
        header = {c["col"]: c["text"] for c in rows.get(0, [])}
        filled: dict[int, str] = {}
        for r in sorted(rows):
            if r == 0:
                continue
            cells = sorted(rows[r], key=lambda c: c["col"])
            present = {c["col"]: c["text"] for c in cells}
            parts = []
            for col in sorted(set(header) | set(present)):
                if col in present:
                    filled[col] = present[col]
                    val = present[col]
                elif col in filled:
                    val = filled[col]  # merged cell: the value from the row above
                else:
                    continue
                name = header.get(col, f"col {col + 1}")
                parts.append(f"{name}: {val}")
            bbox = [min(c["bbox"][0] for c in cells), min(c["bbox"][1] for c in cells),
                    max(c["bbox"][2] for c in cells), max(c["bbox"][3] for c in cells)]
            self.lines.append(Line(f"{tid}-r{r}", cells[0]["page"], "table_row", " | ".join(parts), cells, bbox))

    def chunks(self, pages_per_chunk: int = 2) -> list[list[Line]]:
        out: dict[int, list[Line]] = {}
        for ln in self.lines:
            out.setdefault((ln.page - 1) // pages_per_chunk, []).append(ln)
        return [out[k] for k in sorted(out)]

    def locate(self, quote: str, ids: list[str]) -> list[str] | None:
        """Return the line ids that contain the quote (alone or joined in order), or None."""
        q = norm(quote)
        if not q:
            return None
        cand = [i for i in ids if i in self.by_id]
        for i in cand:
            if q in norm(self.by_id[i].text):
                return [i]
        if len(cand) > 1:
            joined = norm(" ".join(self.by_id[i].text for i in cand))
            if q in joined:
                return cand
        # the model named the wrong line: search the neighbourhood of the named lines, then the whole document
        idx = {ln.id: n for n, ln in enumerate(self.lines)}
        near = set()
        for i in cand:
            n = idx[i]
            near.update(range(max(0, n - 3), min(len(self.lines), n + 4)))
        for n in sorted(near) + list(range(len(self.lines))):
            ln = self.lines[n]
            if q in norm(ln.text):
                return [ln.id]
            if n + 1 < len(self.lines) and q in norm(ln.text + " " + self.lines[n + 1].text):
                return [ln.id, self.lines[n + 1].id]
        return None


def load_view(doc_id: str) -> DocView:
    return DocView(json.loads((DATA_DIR / "parsed" / f"{doc_id}.json").read_text("utf-8")))
