"""Prices from past deals only. The model never writes a number: it maps the tender to components and
quantities (with a quote from the tender); this module does all the arithmetic.

For each component:
- comparable rows = won deals for the same component, closed at most 36 months before the price date,
  with a quantity between half and double the one asked for;
- price = median of their unit prices, indexed by an example rate per full year, times the quantity;
- floor = median hours per unit x quantity x internal cost of an hour x (1 + risk reserve). The floor is
  always shown. When the deal-based price is under the floor, the line is flagged and a person decides;
- no comparable row = no price: the line becomes a question for a person.
"""

from __future__ import annotations

import csv
import json
import statistics
from dataclasses import asdict, dataclass, field
from datetime import date

from . import CONFIG_DIR, DATA_DIR
from .kb import months_between

VAT = 0.23


def load_config() -> dict:
    return json.loads((CONFIG_DIR / "pricing.json").read_text("utf-8"))


def load_deals() -> list[dict]:
    with (DATA_DIR / "deals" / "deals.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["row"] = int(r["row"])
        r["quantity"] = float(r["quantity"])
        r["price_net"] = float(r["price_net"])
        r["hours"] = float(r["hours"])
    return rows


@dataclass
class PriceLine:
    component: str
    name: str
    unit: str
    quantity: float
    basis: str                      # quote from the tender that justifies the quantity
    rids: list[str]
    status: str                     # priced | ask_human | below_floor
    rows: list[int] = field(default_factory=list)
    unit_prices: list[float] = field(default_factory=list)
    price: float | None = None      # deal-based price, PLN net
    floor: float | None = None      # PLN net
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def _to_pln(row: dict, cfg: dict) -> float:
    return row["price_net"] * (cfg["fx"]["EUR_PLN"] if row["currency"] == "EUR" else 1.0)


def price_line(component: str, quantity: float, basis: str, rids: list[str], deals: list[dict],
               cfg: dict) -> PriceLine:
    comps = cfg["components"]
    if component not in comps:
        short = basis if len(basis) <= 90 else basis[:87].rsplit(" ", 1)[0] + "…"
        return PriceLine(component, f"Not in the price list: {short}" if basis else "Not in the price list", "",
                         quantity, basis, rids, "ask_human",
                         note="not a component in the price list: a person must scope and price it")
    c = comps[component]
    when = date.fromisoformat(cfg["price_date"])
    rule = cfg["comparable"]
    rows = []
    for r in deals:
        if r["component"] != component or r["outcome"] != "won":
            continue
        if months_between(date.fromisoformat(r["closed"]), when) > rule["max_age_months"]:
            continue
        if not c.get("fixed") and not (rule["min_ratio"] <= r["quantity"] / quantity <= rule["max_ratio"]):
            continue
        rows.append(r)
    line = PriceLine(component, c["name"], c["unit"], quantity, basis, rids, "priced")
    if not rows:
        line.status = "ask_human"
        line.note = ("no won deal for this component in the last 36 months with a similar size: "
                     "no price is proposed; a person decides")
        return line
    unit_prices, hours = [], []
    for r in sorted(rows, key=lambda r: r["row"]):
        years = int(months_between(date.fromisoformat(r["closed"]), when) // 12)
        unit_prices.append(_to_pln(r, cfg) / r["quantity"] * (1 + cfg["indexation_per_year"]) ** years)
        hours.append(r["hours"] / r["quantity"])
    line.rows = [r["row"] for r in sorted(rows, key=lambda r: r["row"])]
    line.unit_prices = [round(u, 2) for u in unit_prices]
    line.price = round(statistics.median(unit_prices) * quantity, -2)
    line.floor = round(statistics.median(hours) * quantity * cfg["cost_rate_pln_per_hour"]["blended"]
                       * (1 + cfg["risk_reserve"]), -2)
    if line.price < line.floor:
        line.status = "below_floor"
        line.note = "past deals priced this under today's floor; a person decides the price"
    elif len(rows) < 3:
        line.note = f"low confidence: only {len(rows)} comparable deal{'s' if len(rows) > 1 else ''}; check the price"
    return line


def quote(scope: list[dict], budget: dict | None = None, public: bool = False) -> dict:
    """scope: [{component, quantity, basis, rids}] -> lines, totals and flags."""
    cfg, deals = load_config(), load_deals()
    lines = [price_line(s["component"], float(s["quantity"]), s.get("basis", ""), s.get("rids", []), deals, cfg)
             for s in scope]
    priced = [ln for ln in lines if ln.price is not None]
    total = round(sum(ln.price for ln in priced), -2)
    floor = round(sum(ln.floor for ln in priced), -2)
    flags = []
    asks = [ln for ln in lines if ln.status == "ask_human"]
    if asks:
        flags.append({"kind": "ask_human", "text": f"{len(asks)} line(s) without a comparable deal: no price, "
                      "a person decides", "components": [ln.component for ln in asks]})
    below = [ln for ln in lines if ln.status == "below_floor"]
    if below:
        flags.append({"kind": "below_floor", "text": f"{len(below)} line(s) where past deals are under today's "
                      "floor", "components": [ln.component for ln in below]})
    budget_pln = None
    if budget and budget.get("amount"):
        cur = budget.get("currency")
        if cur in ("PLN", "EUR"):
            budget_pln = budget["amount"] * (cfg["fx"]["EUR_PLN"] if cur == "EUR" else 1.0)
            if budget.get("gross"):
                budget_pln = budget_pln / (1 + VAT)
            if budget_pln < floor:
                flags.append({"kind": "budget_below_floor",
                              "text": "the buyer's stated budget is under our floor for the priced lines: "
                                      "rescope or no-go, a person decides"})
            elif public and total < 0.7 * budget_pln:
                flags.append({"kind": "abnormally_low",
                              "text": "our price is 30% or more under the buyer's amount: the buyer must ask "
                                      "for explanations (art. 224 ust. 2 pkt 1 Pzp)"})
        else:
            flags.append({"kind": "budget_unclear", "text": "a budget is mentioned without a clear currency: "
                                                           "not used"})
    return {
        "lines": [ln.as_dict() for ln in lines],
        "total_net": total, "floor_net": floor, "vat_rate": VAT,
        "total_gross": round(total * (1 + VAT), -2),
        "budget_net_pln": round(budget_pln, -2) if budget_pln else None,
        "flags": flags,
        "assumptions": {"price_date": cfg["price_date"], "indexation": cfg["indexation_label"],
                        "fx": f"{cfg['fx']['EUR_PLN']} PLN/EUR ({cfg['fx']['label']})",
                        "cost_rate": f"{cfg['cost_rate_pln_per_hour']['blended']} PLN/h "
                                     f"({cfg['cost_rate_pln_per_hour']['label']})",
                        "risk_reserve": cfg["risk_reserve"],
                        "comparable": cfg["comparable"]},
    }
