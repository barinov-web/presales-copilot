# Technical notes

How the pipeline works, how it is tested, and how to run it. The [README](../README.md) has the short version; decisions are in [docs/adr](adr/).

## Layout

```
config/         scenario names, pricing rules, which runs the demo shows
data/source/    hand-written sources: tenders (blocks with requirement markers), knowledge base, references, calls
data/           generated from the sources: PDFs, answer keys (truth/), parsed text, knowledge base, past deals, calls
src/presales/   the pipeline (one module per step) and prompts/
results/runs/   saved runs: one JSON per step, the draft package, model_calls.jsonl (the replay file)
results/evals/  scores against the answer keys
site/           the static demo (plain HTML, CSS and JavaScript over site/data/*.json)
tests/          offline unit tests
```

`presales generate` builds everything under `data/` from `data/source/` and `config/`; `--check` confirms the committed files are exactly what the generator makes (CI runs it).

## The steps

| Step | Module | Model? | What code checks or decides |
|---|---|---|---|
| Read the PDF | `parse.py`, `docview.py` | no | text with positions, tables as "column: value" rows with merged cells carried down, footnotes, invisible (white) text set aside |
| List requirements | `extract.py` | Sonnet 5.5 | every quote must be found in the document (else dropped and counted); duplicates merged; lines with obligation words no requirement points to are sent to a second pass, then listed for a person |
| Answer | `answer.py` | Sonnet 5.5 | citations checked against the entry; freshness computed from approval date and review period; stale, replaced or under-review evidence → a person; confidential entries never used; NDA client names removed; experience conditions counted from the reference register |
| Facts | `bid.py` | Sonnet 5.5 | sees the requirements plus every line that names money or a budget |
| Price | `pricing.py` | no | median of comparable won deals × quantity, floor from hours, flags (no comparable deal, below floor, budget below floor, abnormally low price risk) |
| Go/no-go | `bid.py` | no | knock-outs, conditions, questions for the buyer, notes; decision always "pending: a person decides" |
| Draft | `draft.py` | no | compliance matrix with sources (CSV, XLSX); the proposal as the buyer would read it (HTML, DOCX: answers, price in the tender's currency with unpriced lines and an incomplete total marked, no floor, no internal notes); an internal sheet for the bid team (floor, deal rows, open questions, assumptions); CRM record (amount empty while a price line is open, `sent: false`) |
| Gate | `gate.py` | no | every money figure in the price sections of the proposal and the internal sheet comes from a price line; no NDA client named; answers rest on current, usable entries; no certificate claimed that is not held; the draft does not say it was sent; no hidden or injected text in the answers |
| Calls | `calls.py` | Sonnet 5.5 | every quote checked against the turn with its timestamp; a field whose quotes are not there becomes `not_verified` |

All model calls ask for JSON that matches a schema. A model call is recorded with its key, model, prompt hash and output in `model_calls.jsonl`.

## Running

```bash
make setup test        # install with pinned versions, run the unit tests
make eval              # re-run the test tenders and calls on the saved model answers, score them
make serve             # demo at http://localhost:8000
```

`--brain replay` (the default) answers each model call from a saved run and fails if the prompt changed, so a replay proves the saved results come from this code. New runs need either the Claude Code CLI (`--brain cli`, uses your Claude subscription) or an API key (`--brain api`, `pip install -e ".[api]"`, key in `.env`, see `.env.example`):

```bash
presales run --run my-run --split test --brain api
presales judge --run my-run --brain api        # Opus 5.5 checks answers against their sources
presales eval --run my-run --split test
presales baseline --run my-baseline --split test
```

## How it is tested

**Data.** Four tenders and eight calls, written for this project with a hidden answer key:

| Set | Tenders | Calls | Use |
|---|---|---|---|
| Calibration | C-PL (Polish public, 11 pages), C-EN (English private, 11 pages) | C01–C03 | prompts and rules were tuned on these |
| Test | T-PL (Polish public, 29 pages), T-EN (English private, 18 pages) | C04–C08 | run once, after the rules were frozen |

A separate Claude Opus 5.5 session (a model, not a human; no access to any output) checked the test answer key against the knowledge base and the answer policy before the test run; its changes are listed in `docs/answer-key-review.md`.

**Matching.** A found requirement matches a true one when the longest common run of characters covers at least 60% of the true text and at least 30% of the found quote. A true requirement split into two items counts as found when the pieces together cover at least 60% of it (the extraction prompt allows splitting a sentence with two obligations).

**Answers** are scored three ways:
- *strict*: the status equals the key's main answer;
- *lenient*: the status is the main answer or one the key also accepts (for example "ask a person" where "does not meet" is the main answer);
- *routed*: the answer goes the right way — something the bid team can answer itself (meets, does not meet, partly, a bid-team task) versus something a person must look at.

Overclaims are listed separately; they are the expensive error. Exact rule (`evals.py`): the answer says "meets" where the key says "does not meet", "ask an expert" or "partly", or it says "partly" where the key says "does not meet". An answer the key also accepts is never an overclaim. Separately, the judge (Claude Opus 5.5) marks an answer "unsupported" when any sentence in it is not backed by the entries it cites; that is a different measure and is reported on its own.

**Judge.** Opus 5.5 reads each answer next to the entries it cites and says whether every claim is supported (a faithfulness check that does not need the key). For calls it compares each filled field with the key's value.

**Baseline.** A keyword checklist: every sentence with an obligation word or with the contractor as the one who acts is a requirement; the answer is the top full-text match in the knowledge base if its score passes a threshold chosen on the calibration tenders (8.0), else "ask a person". No model.

All rates come with their count and a 95% Wilson interval. The test set is small (two tenders); the intervals are wide and say so.

## Limits

- Synthetic documents. Real tenders are longer, scanned annexes need OCR, and Polish tender documents use many more ways to say "must".
- The knowledge base is the ceiling: answers are as good as its entries, owners and dates.
- Retrieval is BM25 over English titles and keywords; a semantic index would help with paraphrased requirements.
- No win-rate claim: the tool was not tested on real bids.
