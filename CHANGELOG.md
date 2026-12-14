# Changelog

## 1.0.0 — 2026-12-14

First public version.

- Pipeline: PDF reading, requirement extraction with checked quotes and a second pass, answers from the knowledge base with citations and freshness rules, experience conditions counted by code, facts, prices from past deals with a floor, go/no-go by rules, draft package (matrix CSV/XLSX, proposal HTML/DOCX, CRM record), gate.
- Calls: MEDDPICC, budget and timeline fields with checked quotes.
- Data: four synthetic tenders (two calibration, two test), eight calls, a knowledge base of 115 entries, 90 past deals, with a generator and answer keys.
- Evaluation: scoring against the answer keys with 95% intervals, an Opus 5.5 judge, a keyword baseline, a Haiku 5.5 comparison.
- Demo: static site on GitHub Pages.

### Calibration rounds (on the calibration tenders and calls only)

1. Extraction quotes whole sentences; a requirement split into two items counts as found when the pieces cover it (the scoring now does what its description already said).
2. Answer policy: scope quantities need no evidence, delivery deadlines do; offer terms are bid-team tasks; an entry under review on the exact point sends the question to a person; the status must agree with the text.
3. Reference conditions: status and answer text are written by code from the register (met, partly met, not met).
4. A knowledge-base entry listing the certificates the company does not hold (KB-115); two calibration labels that depended on it were updated.
5. Facts also see every line that names money, so the buyer's budget is read even though it is not a requirement.
6. Gate: certificate names compared without "/IEC" and the year.
7. Calls: "unclear" is for vague statements about the field itself, not for hints.

### Before the test run

- The answer keys of the two test tenders were reviewed by a separate Claude Opus 5.5 session (a model, not a human): 31 real obligations without a label were marked, two labels changed, legal dates and article numbers corrected ([docs/answer-key-review.md](docs/answer-key-review.md)).
- Fictional names that resembled real organisations were replaced.

### After the test run (code only; listed with their effect in the README)

- Experience conditions with no period use the usual 3-year period for services and check the integrations or client type the sentence names (EZD, login.gov.pl, ePUAP, a public-sector client).
- Delivery times in weeks or days are converted to months by code.
- The gate accepts a "condition not met" answer counted from the reference register.
- Go/no-go: an unmet requirement of unclear force becomes a question for the buyer; knock-outs are marked "cannot be fixed before the deadline" or "may be closable at a cost".
- Draft: a buyer-facing proposal (tender currency, no floor or internal notes, incomplete totals marked) and a separate internal sheet; price lines on fewer than three deals marked low confidence.
- Quality report: cost at API list prices next to the CLI-reported cost; the judge's unsupported sentences listed; the baseline and the overclaim rule described exactly; results before the post-test fixes kept in `results/evals/test-before-fixes.json`.
- Demo: a link to a requirement opens the document at that line; the tender page opens with a requirement selected; the answer card fits on a laptop screen.
