# 3. Go/no-go is a rule-based suggestion; a person decides

Date: 2026-12-14. Status: accepted.

## Context
Whether to bid is a business decision with context the documents do not hold (relationships, capacity, strategy). A single score hides why. In Polish public tenders some conditions are hard knock-outs: an offer that does not meet the requirements is rejected (art. 226 ust. 1 pkt 5 Pzp, checked 14.12.2026).

## Decision
- Code builds the suggestion from named findings, each pointing to requirement ids: knock-outs (a mandatory requirement we do not meet, experience below the condition, a budget under our floor), conditions (answers a person must give, unpriced lines, a delivery time much shorter than our past projects) and questions for the buyer (contradictions in the tender, criteria weights that do not add up, a price weight above 60% in a public tender, which art. 246 Pzp limits).
- The output is GO, GO WITH CONDITIONS or NO-GO, always with "decision: pending — a person decides". Nothing is sent, signed or submitted by the tool, and the gate checks the draft does not say it was.

## Consequences
- The suggestion is easy to audit and to argue with. It is not a probability of winning; the project makes no claim about win rates.
