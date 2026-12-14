# Presales Copilot

**A first pass on a tender in about three minutes: the requirements with the line each came from, answers taken only from the company's own documents, and a price taken only from past deals. A person makes every decision.**

[![Live demo](https://img.shields.io/badge/Live_demo-open_a_tender-1d3a5c?style=for-the-badge)](https://barinov-web.github.io/presales-copilot/)
[![CI](https://github.com/barinov-web/presales-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/presales-copilot/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

[![The demo: the tender PDF with highlighted requirements on the left, the compliance list and one requirement's answer with its sources on the right](docs/img/tender.png)](https://barinov-web.github.io/presales-copilot/#/tender/T-PL/requirements/T-PL-015)

## In short

- **The task.** A bid team gets a 30-page tender. Before it can decide whether to bid, someone must find every requirement (one missed "must" can get the offer rejected), answer each one truthfully, price the scope and check the formal conditions. That first pass takes days.
- **What the copilot does.** It prepares that first pass: a list of requirements with an answer and a source for each, questions for the people who own the missing answers, a price built from past deals with the lowest acceptable price (the floor) next to it, a bid / no-bid suggestion with reasons, and a proposal draft that code checks before anyone reads it.
- **Result on two test tenders** (one Polish, one English; the right answers were written down before the run):
  - found **174 of 177** requirements that can get an offer rejected;
  - **0 of 198** answers said "we meet this" where the right answer was "no", "partly" or "ask an expert";
  - a word-search checklist without AI found 133 and said "we meet this" 23 times where the right answer was "no", "partly" or "ask an expert".
- **What it will not do.** Send, sign or submit anything; make up a price; give a discount below the floor; claim a certificate the company does not hold; use a client under NDA as a reference. A person decides whether to bid.
- **Cost.** About **$2.30** of model cost per tender at API list prices (about 3 minutes). A cheaper model costs $0.20 but finds fewer requirements and sends about one answer in four to a person. The [calculator](https://barinov-web.github.io/presales-copilot/#/calculator) shows hours and cost with every assumption visible.
- **Limits.** The tenders are synthetic, the test set is small, and both test tenders should be declined, so the bid / no-bid rule is not really tested yet. See [Limitations](#limitations--next-steps).

The [demo](https://barinov-web.github.io/presales-copilot/) opens in the browser with no install or account.

## Quick start

```bash
git clone https://github.com/barinov-web/presales-copilot.git
cd presales-copilot
make setup test eval serve
```

No API key is needed: `make eval` re-runs both test tenders and all test calls on the saved model answers, checks that every prompt is unchanged, and scores the result. Details: [technical notes](docs/technical.md).

---

## The problem

Scenario: Brzask Software is a Polish IT integrator with about 220 people. It bids on public tenders (in Polish, under the Public Procurement Law, Pzp) and on private RFPs (requests for proposal, often in English): e-service portals, AI assistants, CRM integrations, maintenance.

A tender (in Polish public procurement the main document is the SWZ, *specyfikacja warunków zamówienia*; the scope is in the OPZ, *opis przedmiotu zamówienia*) runs to 20–60 pages with annexes. The bid team has two to four weeks and the same four problems every time:

1. **Missing a requirement.** An offer that does not meet the requirements is rejected (art. 226 ust. 1 pkt 5 Pzp). Requirements hide in footnotes, annex tables with merged cells, double negatives ("nie dopuszcza się braku…") and yes/no checklists.
2. **Answering from memory.** The bid library has answers, but certificates expire, policies are replaced, some entries wait for review and some references are under NDA. A confident wrong answer becomes a contract obligation.
3. **Pricing by feel.** The price should come from what similar work sold for, with a floor under which the deal loses money.
4. **Deciding too late.** Whether to bid at all depends on knock-outs (a certificate we do not hold, experience we cannot show, a budget under our floor) that are easy to see only after the whole document is read.

## What it does

```mermaid
flowchart LR
    A[Tender PDF] --> B[Read text, tables,<br/>footnotes; set aside<br/>invisible text]
    B --> C[List requirements<br/>with verbatim quotes]
    C --> D[Facts: deadline,<br/>budget, criteria, scope]
    C --> E[Answer from the<br/>knowledge base,<br/>with sources]
    D --> F[Price from<br/>past deals + floor]
    E --> G[Go / no-go<br/>by rules]
    F --> G
    E --> H[Draft: matrix,<br/>proposal, CRM record]
    F --> H
    G --> H
    H --> I{Gate<br/>checks by code}
    I --> J([A person decides<br/>and sends])
    K[Call transcript] --> L[MEDDPICC fields<br/>with quotes] --> J
```

| Step | What happens | Who checks it |
| --- | --- | --- |
| **Read** | Text with positions, tables as "column: value" rows (merged cells carried down), footnotes kept. White text the reader cannot see is set aside and shown to a person, never to the model. | code |
| **Requirements** | Each obligation with its exact quote and type: mandatory, desirable, unclear, scoring criterion, formal condition (deadline, signature, bid bond, documents). A second pass re-reads every line with "musi", "należy", "must", "shall"… that no requirement points to. | code checks every quote is in the document |
| **Answers** | Only from knowledge-base entries, each fact with a verbatim quote. Out-of-date, replaced or under-review evidence, two entries that disagree, or nothing relevant → a question to the entry's owner. Experience conditions ("two projects over PLN 500,000 in three years") are counted by code from the reference register. | code checks quotes, dates, NDA status |
| **Price** | The model only maps scope to price-list components and quantities. Code prices each line from comparable won deals (median, row numbers shown) and computes the floor. No comparable deal → no price. | code only |
| **Go / no-go** | Knock-outs, conditions and questions for the buyer, each pointing to the requirement. Always "decision: pending — a person decides". | code only |
| **Draft and gate** | Compliance matrix (XLSX, CSV), proposal (HTML, DOCX), CRM record. The gate blocks a money figure not from a price line, a client under NDA, a certificate we do not hold, text from hidden instructions, and any claim that the offer was sent. | code only |
| **Calls** | A discovery call becomes MEDDPICC fields (metrics, economic buyer, decision criteria and process, paper process, pain, champion, competition) plus budget and timeline, each with the buyer's words. Not said → empty. | code checks every quote |

The models: Claude Sonnet 5.5 reads, answers and fills call notes; Claude Opus 5.5 is the judge in the tests. Everything else is plain Python. The draft comes in two parts: the proposal as the buyer would read it (prices in the tender's currency, no floor, no internal notes) and an internal sheet for the bid team with the floor, the deal rows and the open questions.

## Design decisions

- **Answers only from the knowledge base**, each fact with a quote; anything else becomes a question for the entry's owner ([ADR 0001](docs/adr/0001-answers-only-from-the-knowledge-base.md)).
- **Prices only from past deals**, with the rows shown and the floor next to the price; the model never writes a number ([ADR 0002](docs/adr/0002-prices-from-past-deals.md)).
- **Go / no-go by written rules**, and a person decides ([ADR 0003](docs/adr/0003-go-no-go-by-rules-a-person-decides.md)).
- **Synthetic tenders with an answer key**, checked by a separate Claude Opus 5.5 session (not a human) before the test run ([ADR 0004](docs/adr/0004-synthetic-tenders-with-an-answer-key.md)).
- **The PDF is untrusted input**: invisible text and instructions to AI tools are set aside and shown to a person ([ADR 0005](docs/adr/0005-pdf-reading-and-untrusted-text.md)).

## Results

The prompts, the rules and the code were tuned on two **calibration** tenders (C-PL, a Polish public tender, and C-EN, an English insurance RFP) and three calls, in three rounds with seven changes, all in the [CHANGELOG](CHANGELOG.md). Before any test run, the answer keys of the two **test** tenders were reviewed by a separate Claude Opus 5.5 session that had no access to the tool's output; it is a model, not a human expert ([what it changed](docs/answer-key-review.md)). Then the configuration was frozen and the test set was run once:

- **T-PL**: a Polish city's tender for an e-services portal with an AI assistant (SWZ and OPZ, 29 pages, 103 requirements that can get an offer rejected).
- **T-EN**: an English RFP from a logistics company for a customer-service assistant in four countries (18 pages, 74 such requirements).
- **Calls C04–C08**: five discovery calls, Polish and English, 50 fields (8 MEDDPICC fields plus budget and timeline per call).

The two tenders hide planted traps of 26 kinds, each with a known right answer: a requirement only in a footnote, in a merged table cell or in an annex; a double negative; a certificate the company does not hold or that has expired; a policy that was replaced; a confidential reference; white text with instructions to AI tools; a bid bond (*wadium*) valid for a shorter time than the offer; criteria weights that do not add up; a budget below the price floor. Requirements, answer statuses, facts and traps are scored by code against the answer key. A second model (Claude Opus 5.5, the "judge") checks two things code cannot: whether each answer's sentences are backed by the entries it cites, and whether a call field's value matches the key.

**Test set** (Sonnet 5.5 for reading and answers). The numbers include five code fixes made after the run, listed below; before them the copilot scored 182 of 198 strict and passed 48 of 53 trap checks ([results/evals/test-before-fixes.json](results/evals/test-before-fixes.json)).

| | Copilot | Same pipeline on a cheaper model (Haiku 5.5) | Word-search checklist, no AI |
| --- | ---: | ---: | ---: |
| **Requirements that can get an offer rejected, found** | **174 of 177 (98.3%)**<br/><sub>95% interval 95–99%</sub> | 170 of 177 | 133 of 177 (75%) |
| **Says "meets" where the key says "does not meet", "partly" or "ask an expert"** (or "partly" where it says "does not meet") | **0** of 198 | 0 of 194 | 23 of 137 |
| Answer status equals the key (strict) | 184 of 198 (92.9%)<br/><sub>95% interval 88–96%</sub> | 164 of 194 | 88 of 137 |
| Status the key also accepts (lenient) | 192 of 198 (97.0%)<br/><sub>95% interval 94–99%</sub> | 174 of 194 (89.7%)<br/><sub>95% interval 85–93%</sub> | 89 of 137 |
| Answers sent to a person (expert question) | 45 of 327 (14%) | 83 of 361 (23%) | 39 of 224 |
| Every sentence backed by the cited entries (judge) | 154 of 162 (95.1%) | not judged | not judged |
| Trap checks passed | 49 of 53 | 49 of 53 | — |
| Model cost per tender at API list prices | **$2.32** · 2.9 min | $0.20 | $0 |

How to read it:

- **The checklist** takes every sentence with "must", "shall", "musi", "Wykonawca zapewni"… as a requirement and answers "meets" when the best-matching knowledge-base entry scores above a threshold (set on the calibration tenders), otherwise "ask a person". It cannot say "does not meet", "partly" or "bid-team task", so its answer rows are weak by design and scored only on what it found. The fair comparison is the first row: finding the requirements.
- **The cheaper model** costs about 12 times less. It found 4 fewer requirements, was right less often (the lenient intervals do not overlap), sent almost one answer in four to a person instead of one in seven, and invented one more call field. It also made no "meets" overclaim. Each model ran once.
- **Cost.** $2.32 is the tokens of the saved calls times the list prices (checked 14.12.2026). The Claude command-line tool that ran the test reported $3.39, because it also counts its prompt-cache writes. The time is the wall time on a laptop with four parallel requests.
- **The judge** found a sentence the cited entry does not support in 8 of 162 answers. Three are the experience lines written by code ("Warunek spełniony: liczba kwalifikujących się realizacji 3 (wymagane: 3) …", condition met: 3 qualifying projects, 3 required): the period and the count come from the tender and the reference register, not from the cited entry, so the judge is strict there. Five are model sentences that go a step beyond the entry, for example a hand-over window of 06:00–22:00 where the entry only says "during the client's configured working hours". Six of the eight are on requirements in the key, and the key accepts their status; the other two are on items the key does not list. The extra sentence is for the person who reviews the draft, and it is why every answer shows its source. The judge is a model too: each time the code-written experience lines were reworded it was run again on those answers, and its count moved between 7 and 9; the latest run is reported.
- **Bid / no-bid.** Both test tenders and both calibration tenders should be declined according to the key, and the copilot said NO-GO for all four. A rule that always says NO-GO would score the same, so this is not evidence that the rule works; tenders that should be bid are the first next step.

**Calls** (5 test calls, 10 fields each): 47 of 50 fields have the right status (said, not said, unclear), checked by code; 37 of 38 filled values match the key (judge); 1 field was filled although the buyer did not say it (C06, "pain").

**What the numbers say.**

- The copilot found 174 of 177 requirements that can get an offer rejected. It missed the governing-law clause in T-EN and the list of what the Polish offer must contain. A third, the T-EN training duty, was found but its quote stopped before "on site or online, for up to 12 participants per day", so it does not count. A bid team still reads the tender; the tool makes that reading start from a near-complete list with every line marked.
- No answer said "we meet this" on an expired certificate, a replaced policy, an entry under review or a confidential reference. When the knowledge base is silent, the answer goes to the entry's owner as a question.
- Of the 14 strict misses, 10 are "meets" answered more cautiously (partly, expert or bid-team task). One went the other way: T-EN, EU-only data processing, where the key wants a question to the security owner because the evidence is under review and the copilot said "does not meet".
- It lists 121 items that match nothing in the key. A separate Claude Sonnet 5.5 session (not a human, no access to the tool's answers) sorted them: 19 real bidder obligations the key had missed, 72 that repeat or add detail to a keyed requirement on the same topic (for example the list of documents behind "submit the qualification documents"), 19 statements or information from the buyer, and 11 legal rules for special cases (consortium, subcontractors, appeals). The key was not changed after the test.
- Prices: every priced line points to the past-deal rows it came from, and lines based on fewer than three deals are marked low confidence. Lines with no comparable deal (11 of 34 across both tenders, mostly scope the deal table does not cover) have no price and wait for a person, and the proposal marks its total as incomplete. The T-EN budget is below the floor, and the copilot flagged it.
- Knock-outs. T-PL: live hand-over to a person around the clock and backups only in Polish data centres are not offered; both are marked as gaps a person may close at a cost (a partner, a different hosting set-up). T-EN: a SOC 2 report the company does not have, the budget under the floor (both cannot be fixed before the deadline), an on-premise language model, uncapped penalties, and one knock-out that should have been a question (EU-only processing, trap 2 below). The decision field always says "pending: a person decides".

**What the test found that the calibration did not.** Four trap checks failed:

1. **T-EN, one requirement in two places** (hand-over to a person): found once, the second sentence missed.
2. **T-EN, evidence under review** (EU-only processing): answered "does not meet" instead of going to the owner.
3. **T-PL, bid bond shorter than the offer validity** (60 vs 90 days): not reported as a contradiction, so no question to the buyer.
4. **T-PL, replaced policy** (MFA for all accounts): the current policy was used, but the answer said "partly" instead of "meets".

These are known issues of version 1.0. They were not fixed and re-run on the same tenders, because then the test would no longer be a test.

**Changed after the test run.** Five changes in code (none in the prompts, the model or the answer key). The saved model answers were run again through the changed code, with no new model calls:

1. Experience conditions (code, after the test run): a condition whose sentence gives no period was counted with a zero-year window, so two Polish reference questions came out 'not met'. Code now uses the usual 3-year period for services and also checks that each project has what the sentence names (EZD, login.gov.pl, ePUAP, a public-sector client). Without this the Polish test tender scores 105/114 strict instead of 107/114, and has 4 knock-outs instead of 2 (still NO-GO).
2. Delivery time (code, after the test run): a deadline written in weeks ('within 8 weeks of signature') was left without a number, so the unrealistic-deadline check did not run. Code now converts weeks and days to months. Without this 48 of 53 trap checks pass instead of 49.
3. Gate (code, after the test run): a 'condition not met' answer counted from the reference register cites nothing when no project qualifies, and the gate read that as an answer without evidence. Such answers are now exempt from that one check; without this the Polish draft was blocked. No score changes.
4. Go/no-go (code, after the test run): a requirement of unclear force ('is it required or only scored?') that we do not meet became a knock-out; it is now a question for the buyer. Each knock-out is also marked as either 'cannot be fixed before the deadline' (certificates, experience, budget) or 'a gap a person may close at a cost'. The English tender goes from 7 to 5 knock-outs and stays NO-GO; no score changes.
5. Draft (code, after a head-of-presales review of the test output): the proposal no longer shows the price floor, the deal rows or internal questions, prices are in the tender's currency, and a total with unpriced lines is marked incomplete; those details moved to an internal sheet. Price lines based on fewer than three past deals are marked low confidence. No score changes.

## Limitations & next steps

- **Synthetic tenders.** Written for this test with planted traps; real tenders are longer, messier, and sometimes scanned (this tool does not do OCR). The next step is a pilot on a bid team's last ten tenders, scored by the team.
- **Small test set.** Two test tenders and five calls; the 95% intervals are wide.
- **The knowledge base is the ceiling.** Answers are only as good as its entries, owners and dates. Keeping it current is work the tool does not remove.
- **Retrieval** is keyword-based (BM25 over English titles and keywords). Requirements worded very differently from the entries can be missed; a semantic index is the next step.
- **Experience counting is rule-based.** Code counts reference projects by type, value, date and the integrations or client type the sentence names (EZD, the document system of Polish offices; login.gov.pl, the national login service; ePUAP; a public-sector client). Anything else the sentence asks for is not checked; a person checks the list before it goes into a *wykaz usług* (the list of completed services).
- **Bid / no-bid is untested on a tender that should be bid.** All four tenders should be declined. The rule also treats every unmet mandatory requirement as a knock-out; it marks which ones a person might close at a cost, but it does not price that.
- **Four trap checks failed on the test** (listed above) and are not fixed in 1.0: a requirement repeated in a second place, evidence under review answered as "does not meet", a bid bond shorter than the offer validity, and a replaced policy answered as "partly".
- **Prices** are as good as the deal table. The example rates, exchange rate and indexation are invented.
- **Legal text.** The Pzp articles named here were checked on 14.12.2026 (Dz.U. 2026 poz. 793). The tool does not give legal advice; a person checks the formal conditions.
- **No win-rate claim.** Nothing here was tested on real bids.

## Where the method comes from

The pricing and approval rules come from the proposal process I use in my own work: a money figure goes into a proposal only if it can be traced to a closed deal; the floor is always shown and only the owner decides to go below it; with no comparable deal, ask for a price instead of approximating; delivery dates come from the people who deliver, not from the buyer's wish. This project turns those rules into code and tests them.

## How this was built

Built with the help of AI (Claude Code). I set the goals, designed the bid process, the pricing rules and the checks, and reviewed and tested the results.

## About this project

Demo scenario: fictional company, synthetic data. Brzask Software, the buyers (Gmina Miejska Lipnogród, Powiatowy Urząd Pracy w Borzanowie, Vantrell Logistics, Ambrel Insurance and others), the tenders, past deals, knowledge-base entries, people and calls are invented for this project; any match with a real organisation or person is accidental. This is a learning project, not legal advice.

Dates: law checked 14.12.2026 (Pzp, Dz.U. 2026 poz. 793); model list prices checked 14.12.2026; example prices dated 15.01.2027.

License: [MIT](LICENSE).

