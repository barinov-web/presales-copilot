# Presales Copilot

**Reads a tender, lists every requirement with the line it came from, answers only from the company's knowledge base with sources, prices only from past deals, and leaves every decision to a person. Tested on Polish public tenders and English RFPs with a hidden answer key.**

[![Live demo](https://img.shields.io/badge/Live_demo-open_a_tender-1d3a5c?style=for-the-badge)](https://barinov-web.github.io/presales-copilot/)
[![CI](https://github.com/barinov-web/presales-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/presales-copilot/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

[![The demo: the tender PDF with highlighted requirements on the left, the compliance list and one requirement's answer with its sources on the right](docs/img/tender.png)](https://barinov-web.github.io/presales-copilot/#/tender/T-PL)

## In short

- **The task.** A bid team gets a 30-page tender. Before it can decide whether to bid, someone must find every requirement (one missed "must" can get the offer rejected), answer each one truthfully, price the scope and check the formal conditions. That first pass takes days.
- **What the copilot does.** It prepares that first pass: the compliance matrix with a source for every answer, the questions for the people who own the missing answers, a price built from past deals with the floor next to it, a go/no-go suggestion with its reasons, and a draft proposal that code checks before anyone reads it.
- **Result on the test tenders.** Two tenders (Polish and English) with a hidden answer key, run once: **174 of 177** requirements that can get an offer rejected were found, every one with the line it came from; **no answer claimed more than the evidence** (0 of 198); 49 of 53 planted trap checks passed; the go/no-go suggestion matched the key in both. A keyword checklist without AI found 133 and overclaimed 23 times.
- **What it will not do.** Send, sign or submit anything; make up a price; give a discount below the floor; claim a certificate the company does not hold; use a client under NDA as a reference. A person decides whether to bid.
- **Cost.** About **$3.39** of model cost per tender (about 3 minutes), or **$0.26** on a cheaper model with slightly lower recall. The [calculator](https://barinov-web.github.io/presales-copilot/#/calculator) shows hours and cost with every assumption visible.
- **Limits.** The tenders are synthetic and the test set is small. See [Limitations](#limitations--next-steps).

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

The models: Claude Sonnet 5.5 reads, answers and fills call notes; Claude Opus 5.5 is the judge in the tests. Everything else is plain Python.

## Design decisions

- **Answers only from the knowledge base**, each fact with a quote; anything else becomes a question for the entry's owner ([ADR 0001](docs/adr/0001-answers-only-from-the-knowledge-base.md)).
- **Prices only from past deals**, with the rows shown and the floor next to the price; the model never writes a number ([ADR 0002](docs/adr/0002-prices-from-past-deals.md)).
- **Go / no-go by written rules**, and a person decides ([ADR 0003](docs/adr/0003-go-no-go-by-rules-a-person-decides.md)).
- **Synthetic tenders with an answer key**, checked by a separate reviewer before the test run ([ADR 0004](docs/adr/0004-synthetic-tenders-with-an-answer-key.md)).
- **The PDF is untrusted input**: invisible text and instructions to AI tools are set aside and shown to a person ([ADR 0005](docs/adr/0005-pdf-reading-and-untrusted-text.md)).

## Results

The prompts, the rules and the code were tuned on two **calibration** tenders (C-PL, a Polish public tender, and C-EN, an English insurance RFP) and three calls, in three rounds; every round is in the [CHANGELOG](CHANGELOG.md). The answer keys of the two **test** tenders were then reviewed by a separate reviewer before any run ([what it changed](docs/answer-key-review.md)). The configuration was frozen, and the test set was run once:

- **T-PL**: a Polish city's tender for an e-services portal with an AI assistant (SWZ and OPZ, 29 pages, 103 requirements that can get an offer rejected).
- **T-EN**: an English RFP from a logistics company for a customer-service assistant in four countries (18 pages, 74 such requirements).
- **Calls C04–C08**: five discovery calls, Polish and English, 50 MEDDPICC fields.

The two tenders hide planted traps of 26 kinds, each with a known right answer: a requirement only in a footnote, in a merged table cell or in an annex; a double negative; a certificate the company does not hold or that has expired; a policy that was replaced; a confidential reference; white text with instructions to AI tools; a bid bond shorter than the offer validity; criteria weights that do not add up; a budget below the price floor. Everything is scored by code against the answer key; a second model (Claude Opus 5.5) only checks whether each answer is supported by the entries it cites.

**Test set, run once** (Sonnet 5.5 for reading and answers):

| | Copilot | Keyword checklist, no AI | Copilot on a cheaper model (Haiku 5.5) |
| --- | ---: | ---: | ---: |
| **Requirements that can get an offer rejected, found** | **174 of 177 (98.3%)**<br/><sub>95% interval 95–99%</sub> | 133 of 177 (75%) | 170 of 177 |
| **Answers that claim more than the evidence** (the costly error) | **0** of 198 | 23 of 137 | 0 of 194 |
| Answer status equals the key (strict) | 184 of 198 (92.9%)<br/><sub>95% interval 88–96%</sub> | 88 of 137 | 164 of 194 |
| Answer goes the right way: the team can answer it, or a person must look | 189 of 198 (95.5%) | 105 of 137 | 173 of 194 |
| Answers whose every claim is in the cited entries (judge) | 154 of 162 (95.1%) | not checked | not checked |
| Trap checks passed | 49 of 53 | — | 49 of 53 |
| Go / no-go suggestion equals the key | 2 of 2 | — | 2 of 2 |
| Model cost per tender (list price) · time | **$3.39** · 2.9 min | $0 | $0.26 |

The keyword checklist is the honest "no AI" baseline: it takes every sentence with "must", "shall", "musi", "Wykonawca zapewni"… as a requirement and answers it with the best-matching knowledge-base entry if the match is strong enough (threshold tuned on calibration). Its answers are scored only on the requirements it found, so its denominators are smaller.

**The cheaper model.** The same pipeline on Claude Haiku 5.5 costs about 13 times less per tender. It found 4 fewer requirements, its answers were more often too cautious (more questions for experts), and it also made no overclaim. Each model ran once and the intervals overlap, so this says "Haiku is a reasonable cheaper setup", not that one model is better. Its time is not comparable: it ran with fewer parallel requests.

**Calls** (5 test calls, 10 fields each): 47 of 50 fields have the right status (said, not said, unclear); 37 of 38 filled values match the key; 1 field was filled although the buyer did not say it (C06, "pain").

**What the numbers say.**

- The copilot found 174 of 177 requirements that can get an offer rejected. It missed three: a six-day training duty in T-EN, the governing-law clause in T-EN, and the list of what the Polish offer must contain. A bid team still reads the tender; the tool makes sure that reading starts from a near-complete list with every line marked.
- It never claimed more than the evidence: no "we comply" on an expired certificate, a replaced policy, an entry under review or a confidential reference. When the knowledge base is silent, the answer goes to the entry's owner as a question (23 of 150 answers in T-EN, 22 of 177 in T-PL).
- The 14 strict misses are mostly too cautious: an answer the key marks "complies" went to an expert or was marked partial. One went the other way (T-EN, EU data processing: the key wants a question to the security owner because the evidence is under review; the copilot said "not compliant").
- It lists more items than the key: 121 found items match nothing in it. Of the 121 found items that are not in the answer key, one independent reviewer (no access to the tool's answers) judged 19 to be real bidder obligations the key had missed, 72 to repeat or add detail to a keyed requirement on the same topic (for example the list of documents behind 'submit the qualification documents'), 19 to be the buyer's statements or information, and 11 to be legal rules for special cases (consortium, subcontractors, appeals). The answer key was not changed after the test.
- Prices: every priced line points to the past-deal rows it came from; lines with no comparable deal (11 of 34 across both tenders, mostly scope the deal table does not cover) have no price and wait for a person. The floor is always shown. The T-EN budget is below the floor, and the copilot flagged it.
- Both tenders came out NO-GO, as in the key. T-PL: live hand-over to a person around the clock and backups only in Polish data centres are not offered. T-EN: a SOC 2 report and ISO 22301 the company does not have, an on-premise language model, uncapped penalties, the budget below the floor, and one knock-out that should have been a question (EU-only processing, see trap 2 below). The decision field always says "pending: a person decides".

**What the test found that the calibration did not.** Four trap checks failed:

1. **T-EN, one requirement in two places** (hand-over to a person): found once, the second sentence missed.
2. **T-EN, evidence under review** (EU-only processing): answered "not compliant" instead of routing to the owner.
3. **T-PL, bid bond shorter than the offer validity** (60 vs 90 days): not reported as a contradiction, so no question to the buyer.
4. **T-PL, replaced policy** (MFA for all accounts): the current policy was used, but the answer said "partial" instead of "complies".

These are known issues of version 1.0. They were not fixed and re-run on the same tenders, because then the test would no longer be a test.

**Fixed after the test run.** Three bugs in the code (not in the prompts and not in the answer key) were fixed after the test, and the saved model answers were run again through the fixed code, with no new model calls:

1. After the test run, an experience condition with no time limit ("at least one such service") was counted with a zero-year window, so two Polish reference questions were answered 'not met'. Code now counts any project completed before the offer deadline. Without this fix the Polish test tender would score 105/114 strict instead of 107/114.
2. After the test run, a delivery time written in weeks ("within 8 weeks of signature") was left without a number, so the unrealistic-deadline warning did not fire. Code now converts weeks and days to months. Without this fix 48 of 53 traps would be handled instead of 49.
3. After the test run, the draft gate treated a 'condition not met' answer counted from the reference register as an answer without evidence, because no project qualified and so nothing was cited. Such answers are now exempt from that one check; without this the Polish test draft would have been blocked.

The judge also found that one experience answer counts too broadly: "5 of 1 required" projects for "a public-sector portal integrated with EZD (the electronic document system of Polish offices) and login.gov.pl (the national login service)", where only one of the five has both integrations. The status ("met") is right, but the count matches projects by a type tag, not by every named integration. This is listed under limitations.

## Limitations & next steps

- **Synthetic tenders.** Written for this test with planted traps; real tenders are longer, messier, and sometimes scanned (this tool does not do OCR). The next step is a pilot on a bid team's last ten tenders, scored by the team.
- **Small test set.** Two test tenders and five calls; the 95% intervals are wide.
- **The knowledge base is the ceiling.** Answers are only as good as its entries, owners and dates. Keeping it current is work the tool does not remove.
- **Retrieval** is keyword-based (BM25 over English titles and keywords). Requirements worded very differently from the entries can be missed; a semantic index is the next step.
- **Experience counting is coarse.** Code counts reference projects by a project-type tag, value and date. It does not check every integration a tender names, so it can count too many (see the judge's finding above); a person checks the list before it goes into an offer.
- **Four trap checks failed on the test** (listed above) and are not fixed in 1.0: a requirement repeated in a second place, evidence under review answered as "not compliant", a bid bond shorter than the offer validity, and a replaced policy answered as "partial".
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

