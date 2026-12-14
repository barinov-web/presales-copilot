# 4. Test on synthetic tenders with a hidden answer key, split into calibration and test

Date: 2026-12-14. Status: accepted.

## Context
Real tenders and bid libraries are confidential, and with a real tender nobody knows for sure which requirements a tool missed. A demo that cannot say how often it is wrong is not useful to a bid team.

## Decision
- Tenders are written as structured sources and rendered to PDF by code. Every requirement is marked in the source, so the answer key (type, expected answer, accepted alternatives, the trap it tests) is known exactly. Traps cover what goes wrong in real bids: a requirement only in a footnote or an annex table, merged table cells, double negatives, contradictions between documents, invisible text and instructions aimed at AI tools, stale or confidential evidence, a budget under the floor.
- Two tenders (one Polish public, one English private) and three calls are for calibration: prompts and rules were tuned on them. Two other tenders and five calls are the test set, run once after the rules were frozen. A separate Claude Opus 5.5 session (not a human) checked the test answer key before the test run.
- Every number is reported with its count and a 95% Wilson interval. Changes to the scoring made after seeing results are listed in the README.

## Consequences
- The numbers measure this tool on these documents, not on real tenders. They show where it fails and how failures are caught, not a market accuracy figure.
- Writing tenders with traps takes effort; that effort is the test.
