# 1. Answers come only from the knowledge base, with quotes code can check

Date: 2026-12-14. Status: accepted.

## Context
A bid answer that sounds right but is not true is the most expensive mistake in presales: it becomes a contract obligation. Language models write fluent answers whether or not the evidence is there. Bid libraries also age: certificates expire, policies are replaced, entries wait for review, and some reference projects are under NDA.

## Decision
- The model may use only the entries retrieved for the requirement. Every fact needs a verbatim quote from an entry; code checks each quote against the entry text and drops the ones it cannot find.
- Freshness is computed by code from the entry's approval date, review period and status. Only `current` entries can support "meets", "partly meets" or "does not meet". With only stale, replaced or under-review evidence the answer goes to the entry's owner as a question.
- Two current entries that disagree are a question for a person, not a choice for the model.
- Confidential entries are never cited; anonymised ones are cited without the client's name, and code removes any NDA client name that slips into the text.
- Reference conditions ("two projects over 1 million in three years") are counted by code from the reference register, not judged by the model.

## Consequences
- More answers go to people than a "helpful" assistant would send. That is the point: a question costs minutes, a wrong claim can cost the contract.
- The knowledge base must keep owners, approval dates and review periods. Without them the tool cannot tell current from stale.
