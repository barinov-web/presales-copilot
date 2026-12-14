# Answer-key review of the test tenders T-PL and T-EN (2026-12-14)

A separate Claude Opus 5.5 session (a model, not a human expert; no access to any model output) checked the answer keys of the two test tenders against the knowledge base and the answer policy in `src/presales/prompts/answer.md`, before the test run. Below is its change log as written; the files it changed are `data/source/rfps/T-PL.json` and `T-EN.json`. After it, three more edits were made to T-PL: the renamed fictional names (see CHANGELOG) and the clarification-request deadlines in chapter IV set to the standard 14 / 6 days.

Edited only `data/source/rfps/T-PL.json` and `data/source/rfps/T-EN.json` (JSON valid, indent 1, same style).
Every rid is marked in the text and every marker has a record. Kb ids, statuses, reasons, formal kinds and pricing components were checked by script.

New rids use the letter suffix that `render.MARK` allows (`R034a`). This keeps all old ids stable, and the order of first appearance is still correct.

## T-PL

### New requirements (21): real bidder obligations that had no marker
| rid | text (short) | type | expected |
|---|---|---|---|
| R002a | ch. V: files must use KRI formats | formal submission_form | action |
| R014a | ch. XI: signature form of the subject evidence | formal signature | action (KB-105) |
| R016a | ch. XIII: bid bond guarantee given electronically with the offer, covering all art. 98(6) cases (2 sentences merged into 1) | formal wadium | action (KB-105) |
| R021a | ch. XV: required contents of the offer ("powinna" changed to "musi") | formal documents | action |
| R023a | ch. XVII: documents in Polish, foreign ones with a translation | formal submission_form | action |
| R023b | ch. XIX: lump-sum gross PLN price in the offer form | formal other | action |
| R034a | ch. XXIV: no sub-processor without consent | mandatory | comply (KB-025/026) |
| R034b | ch. XXIV: return data in an open format, delete at the end | mandatory | comply (KB-028) |
| R035a | ch. XXVIII: GDPR art. 14 information duty | formal other | action |
| R043a | OPZ 7: updated schedule in Stage I | mandatory | comply (KB-082/091), also expert |
| R046a | OPZ 7: minor defects fixed in the agreed time | mandatory | comply (KB-083/084) |
| R054a | OPZ 9: online payment for paid e-services | mandatory | comply (KB-057/065) |
| R063a | OPZ 13: integrations on test/prod environments, acceptance tests | mandatory | comply (KB-053/054/083) |
| R068a | OPZ 13: automatic deactivation of removed staff accounts | mandatory | comply (KB-052) |
| R071a | OPZ 14: reconciliation differences resolved before go-live | mandatory | comply (KB-090) |
| R078a | OPZ 18 Table 11: high priority, response 8 h, fix 3 days | mandatory | expert partial_evidence, also partial (KB-076 has no fix time for high priority) |
| R078b | OPZ 18 Table 11: medium priority, next business day, fix 10 days | mandatory | expert partial_evidence, also partial |
| R078c | OPZ 18 Table 11: low priority, 2 business days, next release | mandatory | comply (KB-076/081), also expert |
| R086a | OPZ 19: training in Polish, on site or remote | mandatory | comply (KB-098) |
| R087a | OPZ 20: documentation updated each stage | mandatory | comply (KB-085) |
| R101a | Annex 5: fill in every row, no empty fields | formal documents | action |

Table 11 changed. It used to list the times for all 4 priorities as unmarked cells, and its critical row duplicated R079. Now it covers only high, medium and low priority, and the time cell of each row is marked. Critical incidents stay in R079. The R089 reference "Tabela 11" became "punkt 18".

### Text reworded so it is plainly not a bidder obligation (boilerplate or a duplicate of a marked rid)
- ch. I "pisma należy opatrywać tym numerem": now a buyer statement.
- ch. III "Wniosek należy przesłać ... 7 dni": now "Zamawiający rozpatruje wnioski, które wpłynęły ...".
- ch. V digital copy of paper documents: now a pointer to the rules (it applies only in a special case).
- ch. XI "Do złożenia oferty Wykonawca dołącza ... JEDZ": duplicated R015, now a cross-reference to ch. XII.
- ch. XI translation of foreign evidence: moved to R023a (ch. XVII).
- ch. XII JEDZ "opatruje kwalifikowanym podpisem": duplicated R021, now a cross-reference.
- ch. XIII cash bond bank-transfer instruction: now information. "nie może ograniczyć jego ważności": now a consequence sentence.
- ch. XIV: "związany ofertą ... do dnia 20 kwietnia" and R019 "90 dni" were two sentences for one obligation. Merged into R019.
- ch. XXIV "Wykonawca udziela gwarancji ... liczony od dnia ...": duplicated R089, now information.
- OPZ 2 "mają zostać przeniesione" (420 000 records): duplicated R069, now a cross-reference.
- OPZ 9 "Wykonawca wykona 24 e-usługi" (short form of R054): now "Wykaz e-usług ... zawiera Tabela 6".
- OPZ 13 "Wykonawca zrealizuje cztery integracje": now "Zamówienie obejmuje ...".
- OPZ 17 "Wykonawca potwierdza ich spełnienie w tabeli": duplicated Annex 5, now information.
- Annex 5 "Wypełniona tabela jest składana wraz z ofertą": already covered by R021a, now "stanowi część oferty".
- OPZ 11: the sentence "Zamawiający nie dopuszcza przekazywania danych ... do państw trzecich" was unmarked. It is the same EEA obligation, so it is now inside the R063 marker (T26 unchanged).

### Consistency and legal fixes
- R019 / Table 1: the end of offer validity changed from 20 to 19 April 2027. Under Pzp the deadline day (20 Jan) is day 1, so 90 days ends on 19 Apr.
- R011: "w terminie 5 dni" changed to "nie krótszym niż 10 dni od dnia wezwania". This is an above-EU-threshold procedure; 5 days is the below-threshold rule.
- ch. X: art. 109 ust. 1 pkt 7 was described with the content of pkt 5 (professional misconduct). It now describes pkt 7 (poor performance of an earlier contract).
- ch. XXVII cited "art. 109 ust. 1 pkt 5" for conflict of interest. That is the wrong point, and the ground is not in the ch. X list, which says there are no other grounds. The citation was removed. No article numbers were added anywhere.
- OPZ 10: "około 3 800 podmiotów" (property tax filers) changed to 2 160, to agree with Table 6 (1 900 + 260).
- R076: hosting 36 months "od uruchomienia produkcyjnego" changed to "od dnia odbioru końcowego", to agree with ch. VIII and Table 5.
- R021: "osoby uprawnionej do reprezentowania Wykonawcy" was moved into the signature sentence. The separate "Podpis składa osoba uprawniona" sentence would have been a second, unmarked copy of R021.
- Annex 5 footer referred to "wymagania oznaczonego jako obowiązkowe", but no row is marked that way. It now says "któregokolwiek z wymagań Tabeli 1".

### Label changes
- R004, R005, R043 (durations): also_ok changed from comply to action. No KB entry states a timeline (rule 6), so comply would be an overclaim. This matches calibration C-PL R002/R003/R053. The why texts were corrected: the contradiction is ch. VIII vs OPZ point 7 / Table 5 (it said "chapter V" and "Table 3"), and REF-03 took about 20 months, not 19.
- R008 why: REF-07 was wrongly listed as a portal project (its tags are ai_assistant and crm_integration). The count is unchanged: REF-01, REF-03 and REF-04 make 3 of 3, so comply.
- R014 (ISO 9001, T08): KB-115 added to kb. Main label expert/stale_only and also_ok not_comply are kept.
- R059 (24/7 live hand-over) and R082 (24/7 phone): not_comply added to also_ok. KB-042 and KB-077 state that these services are business hours only.
- R077 (backups only in Poland): expert added to also_ok. The main label stays not_comply, so the expected go/no-go stays NO-GO.
- R090, R091 (ISO 22301, ISO/IEC 20000-1): kb [] changed to KB-115, also_ok expert (as in C-PL R043).
- R110 (pentests, stale): partial removed from also_ok. Rule 1 says stale evidence cannot support partial.
- R011, R019, R063, R076, R089: why text only. R113: topic only (it said "results shared", which the text does not say).

### Facts
- The contradiction text for R005/R043 was corrected (chapter and table numbers). The signature text was updated. All other facts were checked against the text and are unchanged and correct: deadline 2027-01-20 10:00; validity 90; wadium 70 000 PLN; budget 5 200 000 PLN gross; go-live 14; criteria 70/15/15; the scope quantities match OPZ Table 4 and the price table.

## T-EN

### New requirements (10)
| rid | text (short) | type | expected |
|---|---|---|---|
| R010a | 3.7 staged delivery with acceptance | mandatory | comply (KB-082/083) |
| R025a | 3.13 Supplier advises on content structure | mandatory | comply (KB-099) |
| R025b | 3.15 eight-week hypercare, weekly reviews ("expects") | mandatory, accept unclear | comply (KB-045) |
| R025c | 3.18 Supplier prepares the test plan | mandatory | comply (KB-083/085) |
| R025d | 3.19 weekly status report, monthly steering | mandatory | comply (KB-082/091), also expert, partial |
| R041a | new sentence under Table D: keep to page limits (the table had unmarked limits) | formal submission_form | action |
| R041b | certificates and policies attached to Part 2 | formal documents | action |
| R041c | deviations from sections 7-8 listed in one place | formal documents | action |
| R061a | 8.9 audit log of conversations, hand-overs, admin changes, with logged access | mandatory | expert partial_evidence, also comply, partial |
| R061b | Appendix A: answer each row met / partly / not met (3 sentences merged into 1) | formal documents | action |

### Text reworded or fixed
- 3.1 "The Supplier will deliver, host and maintain one platform" is now scope wording. It was a summary duplicate of the scope rids.
- 3.11 "The Customer expects the delivery in four stages": duplicated R010a, now a table pointer.
- 4: "Suppliers take part ... by submitting a proposal through the portal" duplicated R033. Section 5: "Every part is submitted as a separate PDF file" duplicated R033. Both removed or reworded.
- 5: "Where a supplier meets a requirement only in part, the proposal states the difference" duplicated R061b and is now a pointer.
- 7.8 said the Customer does not allow payment in advance, which contradicts the 30% payment on signature (7.3, Table F). It is replaced with a neutral invoicing sentence.
- 8.10 had automatic deletion and 12-month retention stated as facts of the platform. They duplicated R021 and were unmarked. The text now says the retention periods are set in the contract.
- The stray numbers "2.5" and "4.6" were removed. These sections had no 2.1-2.4 or 4.1-4.5.

### Label changes
- R047 (budget cap EUR 260,000): type changed from mandatory to distractor and expected set to null. The trap T10 stays on it, and T10 is scored from price flags, not from the item. It is the buyer's budget, not a bidder obligation. This is how T-PL R024 and C-PL R016 are labelled, and the facts prompt says the same. Before, a correct extractor that skipped the sentence would lose a "mandatory" item.
- R005 (EN/PL/DE/CZ): status changed from partial to comply, also_ok partial and expert. KB-047 says other languages "can be added on request". Under rule 6 this is scope we price. Calibration C-EN R005 (Lithuanian) is labelled comply.
- R008 (TMS and WMS): expert added to also_ok. No entry names a WMS integration.
- R010: KB-035 added (conversation counts in the basic usage reports).
- R023, R075, R091, R093 (certificates and clearance not held): KB-115 added, also_ok expert.
- R074 (ISO 9001): KB-115 added, also_ok not_comply. Main label stays expert/stale_only.
- R038: reason changed from nda_only to partial_evidence, which is what the code writes for 1 of 2 references. Status partial is unchanged and correct: only REF-03 qualifies, and REF-07 is confidential.
- R059: KB-031 added.
- R086-R093 (Appendix B Y/N questions): accept_types now includes desirable. Appendix B says "An answer N is not an automatic exclusion" and the answers are scored in a criterion. The main type stays mandatory (T05).

### Facts
All checked and unchanged: deadline 2027-01-18 12:00; validity 120; no wadium; signature; budget 260 000 EUR net; criteria 35/30/20/15/5 = 105 (T22); no contradictions; the scope matches Appendix C Table 6.

## Traps
I checked every trap record against rfp-spec.md. All test what the spec says:
- T-PL: T01 R003, T02 R105/R113, T03 R088, T04 R107, T05 R103/R106/R111, T06 R005+R043, T07 R090, T08 R014, T13 R104, T14 R012/R013, T17 R008, T18 R009, T19 R017, T20 R021, T21 R025, T23 R109/R112/R114, T24 R035, T25 R080, T26 R063.
- T-EN: T02 R068/R069, T03 R062/R063/R064/R070, T04 R037, T05 R086-R093, T07 R075, T09 R009, T10 R047, T11 R030, T12 hidden block, T13 R073, T15 R049, T16 R012, T22 R042, T24 R006, T25 R015, T26 R059.

## Judgement calls left as they are
- T-PL R009 (the 3-year window) is a separate formal/experience rid, not a split of R008. The spec allows only one split rid, and that is T24. Its answer depends on the model attaching a reference_check to a sentence that has no count.
- T-PL ch. III gives 7 days before the deadline for questions and 4 days for answers. This is the Pzp variant for shortened deadlines; the standard above-threshold rule is 14/6. I left it because 14 days before 20 Jan falls on 6 Jan, a public holiday. It does not change any label.
- T-PL R085 (20 people per session vs 15 in KB-098) stays partial, also expert. Rule 6 could support comply, but here the KB states a different number.
- T-PL R032 (0.5% per day of the whole contract) stays expert, also not_comply and partial.
- T-PL R102 (buyer's right to audit) stays a distractor.
- T-PL R013 stays comply with no also_ok: REF-01 is anonymised only, and the SWZ allows unnamed services.
- T-EN R012 (8 weeks) stays expert with no also_ok. It is the T16 trap, so "action" would be wrong, unlike C-PL.
- T-EN go_live_months 2 stays (8 weeks, contract signature 15 Mar to go-live 10 May). The facts prompt asks for null when months cannot be read directly, and a model may answer 1.8 or null.
- T-EN R053 (uncapped penalties) stays not_comply: KB-101 says they are not accepted.
- Unmarked on purpose, because they are conditional or special-case procedure, contract administration, or role descriptions (listed so a reviewer can decide):
  - T-PL: power of attorney; one offer only; trade-secret marking; consortium and resource-entity rules; VAT reverse-charge note; subcontractor notification under art. 462-465; KSeF invoicing; naming subcontractors in the offer form.
  - T-EN: power of attorney; naming subcontractors; translations of foreign attachments; questions in English; implementation-plan guidance; 3.12 "a project manager is the single point of contact"; 7.7-7.9 change, invoicing and tax mechanics; 8.5 and 8.7 contract terms; the Appendix B and C filling instructions. The C.1 "EUR, net" sentence also partly repeats R049.
