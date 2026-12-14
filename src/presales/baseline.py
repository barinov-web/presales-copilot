"""The simple way, for comparison: a keyword checklist plus the nearest knowledge-base entry. No model.

Extraction: every sentence (and table row) with an obligation word, or with the contractor as the one who acts
("Wykonawca zapewni…", "the Supplier will…"), becomes a requirement; "mile widziane",
"preferred", "should", "could" make it desirable; a percentage next to "cena/price/kryterium/criterion"
makes it a criterion.
Answer: word search (BM25) over every entry's full text, both languages; the top entry, if its score is
above a threshold chosen on the calibration tenders and it is current, gives "comply" with that entry as
the source; otherwise "expert".
"""

from __future__ import annotations

import math
import re
from collections import Counter

from .docview import DocView
from .extract import OBLIGATION_WORDS
from .kb import KB

SENT = re.compile(r"(?<=[.;!?])\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9])")
DESIRABLE = re.compile(r"\b(mile widzian\w*|dodatkowo punktowan\w*|preferred|nice to have|could|should|may)\b",
                       re.IGNORECASE)
CRITERION = re.compile(r"(\d+\s?%|\d+\s?pkt|\d+\s?points)", re.IGNORECASE)
CRIT_WORD = re.compile(r"\b(cena|price|kryteri\w*|criteri\w*|waga|weight)\b", re.IGNORECASE)
WORD = re.compile(r"\w+", re.UNICODE)
# what a bid team searches for by hand: modal words plus "the contractor does X" sentences
# (Polish tenders state most obligations as "Wykonawca zapewni / wdroży / dostarczy ...")
ACTOR = re.compile(r"\b(wykonawc\w*|the (?:supplier|bidder|contractor|vendor) (?:will|is to|provides|delivers))\b",
                   re.IGNORECASE)


def _tok(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if len(w) > 2]


class FullTextIndex:
    def __init__(self, kb: KB):
        self.kb = kb
        self.docs = [_tok(" ".join([e["title"], e["question"], e["answer"], " ".join(e["keywords_en"])]))
                     for e in kb.entries]
        self.df = Counter(t for d in self.docs for t in set(d))
        self.avg = sum(map(len, self.docs)) / len(self.docs)

    def top(self, text: str) -> tuple[str | None, float]:
        q = set(_tok(text))
        best, best_s = None, 0.0
        n = len(self.docs)
        for e, d in zip(self.kb.entries, self.docs, strict=True):
            tf = Counter(d)
            s = 0.0
            for t in q & tf.keys():
                idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / self.avg))
            if s > best_s:
                best, best_s = e["id"], s
        return best, best_s


def extract_baseline(view: DocView) -> dict:
    items = []
    for ln in view.lines:
        if ln.kind == "heading":
            continue
        for s in SENT.split(ln.text):
            s = s.strip()
            if not s:
                continue
            is_crit = bool(CRITERION.search(s) and CRIT_WORD.search(s))
            if not (OBLIGATION_WORDS.search(s) or ACTOR.search(s) or is_crit):
                continue
            typ = "criterion" if is_crit else ("desirable" if DESIRABLE.search(s) else "mandatory")
            items.append({"line_ids": [ln.id], "quote": s, "type": typ, "pass": "pass1"})
    for n, it in enumerate(items, 1):
        it["id"] = f"{view.doc_id}-{n:03d}"
    return {"doc_id": view.doc_id, "requirements": items, "injections": [], "hidden_text": [],
            "unreviewed_obligation_lines": [], "stats": {"quotes_not_found": 0}}


def answer_baseline(reqs: list[dict], kb: KB, threshold: float) -> list[dict]:
    idx = FullTextIndex(kb)
    out = []
    for r in reqs:
        if r["type"] == "criterion":
            continue
        kid, score = idx.top(r["quote"])
        e = kb.by_id.get(kid) if kid else None
        if e and score >= threshold and e["freshness"] == "current" and e["nda"] != "confidential":
            out.append({"id": r["id"], "status": "comply", "answer": e["answer"], "translated": False,
                        "citations": [{"kb_id": kid, "quote": "", "freshness": e["freshness"], "nda": e["nda"],
                                       "source_doc": e["source_doc"], "approved": e["approved"]}],
                        "confidence": "", "flags": [], "score": round(score, 3)})
        else:
            out.append({"id": r["id"], "status": "expert", "answer": "", "translated": False, "citations": [],
                        "confidence": "", "flags": [], "score": round(score, 3)})
    return out
