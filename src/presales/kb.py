"""The company's knowledge base (content library): loading, freshness rules and search.

Freshness is decided by code, not by the model:
- `superseded`  : a newer entry replaced it;
- `under_review`: its owner is rewriting it;
- `stale`       : approved longer ago than its review period (12 months for security, privacy, hosting, AI,
                  certificates, support, performance; 24 months for the rest);
- `current`     : none of the above.
Only `current` entries may support an answer without a person. NDA levels: `none`, `anonymised_only`
(describe, never name the client), `confidential` (never use in a proposal).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path

from . import DATA_DIR

TOKEN = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
STOP = set("""a an the and or of to in on for with by at from as is are be this that it its your our we you
must shall should will can may any all each per not no do does""".split())


def tokens(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOP and len(t) > 1]


def months_between(a: date, b: date) -> float:
    return (b.year - a.year) * 12 + (b.month - a.month) + (b.day - a.day) / 31


def freshness(entry: dict, today: date) -> str:
    if entry.get("status") == "superseded":
        return "superseded"
    if entry.get("status") == "under_review":
        return "under_review"
    approved = date.fromisoformat(entry["approved"])
    if months_between(approved, today) > entry.get("review_months", 24):
        return "stale"
    return "current"


class KB:
    def __init__(self, entries: list[dict], today: date):
        self.today = today
        self.entries = entries
        self.by_id = {e["id"]: e for e in entries}
        for e in entries:
            e["freshness"] = freshness(e, today)
        self._docs = [self._doc_tokens(e) for e in entries]
        self._df = Counter(t for d in self._docs for t in set(d))
        self._avg = sum(len(d) for d in self._docs) / max(1, len(self._docs))

    @staticmethod
    def _doc_tokens(e: dict) -> list[str]:
        text = " ".join([e["title"], " ".join(e.get("keywords_en", [])) * 2, e["category"]])
        if e.get("language") == "en":
            text += " " + e["question"] + " " + e["answer"]
        return tokens(text)

    def search(self, query: str, k: int = 8) -> list[tuple[str, float]]:
        """BM25 over English titles, keywords and English answers."""
        q = tokens(query)
        n = len(self._docs)
        scores = []
        for e, d in zip(self.entries, self._docs, strict=True):
            tf = Counter(d)
            s = 0.0
            for t in set(q):
                if t not in tf:
                    continue
                idf = math.log(1 + (n - self._df[t] + 0.5) / (self._df[t] + 0.5))
                s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / self._avg))
            if s > 0:
                scores.append((e["id"], round(s, 4)))
        scores.sort(key=lambda x: (-x[1], x[0]))
        return scores[:k]

    def nda_clients(self) -> list[str]:
        """Client names that must never appear in a proposal (confidential or anonymised-only entries)."""
        return sorted({e["client"] for e in self.entries if e.get("client") and e.get("nda") != "none"})


@lru_cache(maxsize=2)
def load_kb(today: str) -> KB:
    path = DATA_DIR / "kb" / "kb.jsonl"
    entries = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    return KB(entries, date.fromisoformat(today))


def load_references() -> list[dict]:
    return json.loads((DATA_DIR / "kb" / "references.json").read_text("utf-8"))


def kb_path() -> Path:
    return DATA_DIR / "kb" / "kb.jsonl"
