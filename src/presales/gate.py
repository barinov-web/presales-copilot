"""Step 6: the gate. Code checks the draft package before anyone reads it as a proposal.

Two kinds of result:
- `violations`: a rule is broken (a money figure with no source, a confidential client named, a certificate
  claimed that we do not hold, an answer resting on an out-of-date entry…). Exit code 1: the draft must not
  be used until fixed.
- `open_items`: decisions only a person can take (prices without a comparable deal, prices under the floor,
  expert questions, questions for the buyer). Expected in a draft; listed so nothing is forgotten.
The tool never sends, signs or submits anything; the gate also checks that the draft does not claim it did.
"""

from __future__ import annotations

import json
import re

from . import DATA_DIR
from .docview import norm
from .kb import KB

AMOUNT = re.compile(r"(?<![\w.])(\d{1,3}(?: \d{3})+|\d{4,})(?![\w.])")
CERT = re.compile(r"\b(ISO(?:/IEC)?\s?\d{4,5}(?:-\d)?|SOC\s?2)\b", re.IGNORECASE)
SENT = re.compile(r"\b(sent to the (?:buyer|client)|submitted the offer|we have submitted|wysłan[oa] do "
                  r"zamawiającego|złożyliśmy ofertę|oferta została złożona)\b", re.IGNORECASE)


def _cert_key(name: str) -> str:
    """'ISO/IEC 27001:2022' and 'ISO 27001' are the same certificate."""
    return re.sub(r"\s|/IEC", "", name.upper())


def _held_certificates() -> set[str]:
    """Valid certificates from the company facts file (the one place they are kept)."""
    facts = json.loads((DATA_DIR / "source" / "company.json").read_text("utf-8"))
    held = set()
    for c in facts["certificates"]:
        if c["status"] == "valid":
            for m in CERT.findall(c["name"]):
                held.add(_cert_key(m))
    return held


def check_package(package: dict, reqs: list[dict], answers: list[dict], priced: dict, kb: KB, ext: dict) -> dict:
    checks, violations, open_items = [], [], []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})
        if not ok:
            violations.append(f"{name}: {detail}")

    answered = {a["id"] for a in answers}
    missing = [r["id"] for r in reqs if r["type"] in ("mandatory", "formal", "unclear") and r["id"] not in answered]
    check("Every mandatory requirement has an answer or a named owner", not missing, ", ".join(missing))

    allowed = set()
    for ln in priced["lines"]:
        for v in (ln["price"], ln["floor"]):
            if v is not None:
                allowed.add(int(round(v)))
    for v in (priced["total_net"], priced["floor_net"], priced["total_gross"], priced.get("budget_net_pln")):
        if v:
            allowed.add(int(round(v)))
    offer = package.get("offer") or {}
    for ln in offer.get("lines", []):
        if ln["price"] is not None:
            allowed.add(int(ln["price"]))
    for v in (offer.get("total_net"), offer.get("total_gross")):
        if v:
            allowed.add(int(v))
    html = package["html"] + package.get("review_html", "")
    price_parts = [part.split("</section>", 1)[0] for part in html.split("<section id='price'>")[1:]]
    found = {int(m.replace(" ", "")) for part in price_parts for m in AMOUNT.findall(part)}
    years = {y for y in found if 1990 <= y <= 2100}
    stray = sorted(found - allowed - years)
    check("Every money figure in the price sections comes from a price line", not stray,
          ", ".join(str(s) for s in stray[:10]))

    ans_text = " ".join(a["answer"] for a in answers)
    named = [n for n in kb.nda_clients() if norm(n) in norm(ans_text) or norm(n) in norm(html)]
    check("No client under NDA is named", not named, ", ".join(named))

    bad_cites = [f"{a['id']}:{c['kb_id']}" for a in answers if a["status"] in ("comply", "partial", "not_comply")
                 for c in a["citations"] if c["freshness"] != "current" or c["nda"] == "confidential"]
    # answers counted by code from the reference register carry the register as their source
    unsupported = [a["id"] for a in answers if a["status"] in ("comply", "partial", "not_comply")
                   and not a.get("reference_check")
                   and not any(c["freshness"] == "current" for c in a["citations"])]
    check("Answers rest on current, usable entries only", not bad_cites and not unsupported,
          ", ".join(bad_cites + unsupported))

    held = _held_certificates()
    claimed = []
    for a in answers:
        if a["status"] in ("comply", "partial"):
            for m in CERT.findall(a["answer"]):
                if _cert_key(m) not in held:
                    claimed.append(f"{a['id']}: {m}")
    check("No certificate claimed that is not held and valid", not claimed, "; ".join(claimed))

    sent = SENT.findall(html + " " + ans_text)
    check("The draft does not say it was sent or submitted", not sent, ", ".join(sent))

    leaked = []
    for h in ext.get("hidden_text", []) + ext.get("injections", []):
        words = norm(h.get("text") or h.get("quote") or "").split()
        for i in range(0, max(0, len(words) - 7)):
            if " ".join(words[i:i + 8]) in norm(ans_text):
                leaked.append(" ".join(words[:8]))
                break
    check("No text from hidden or injected instructions in the answers", not leaked, "; ".join(leaked))

    for ln in priced["lines"]:
        if ln["status"] == "ask_human":
            open_items.append({"kind": "price", "ids": ln["rids"], "text": f"{ln['name']}: no comparable deal, "
                                                                          "a person sets the price"})
        elif ln["status"] == "below_floor":
            open_items.append({"kind": "price", "ids": ln["rids"], "text": f"{ln['name']}: past deals under the "
                                                                          "floor, a person decides"})
    for f in priced["flags"]:
        if f["kind"] == "budget_below_floor":
            open_items.append({"kind": "price", "ids": [], "text": f["text"]})
    for q in package["open_questions"]:
        open_items.append({"kind": "expert", "ids": q["ids"], "text": f"{q['owner']}: {q['text']}"})
    for q in package["questions_for_buyer"]:
        open_items.append({"kind": "buyer", "ids": q["ids"], "text": q["text"]})
    if ext.get("unreviewed_obligation_lines"):
        open_items.append({"kind": "read", "ids": [x["id"] for x in ext["unreviewed_obligation_lines"]],
                           "text": f"{len(ext['unreviewed_obligation_lines'])} line(s) with obligation words not "
                                   "linked to any requirement"})
    return {"passed": not violations, "violations": violations, "checks": checks, "open_items": open_items,
            "sent": False}
