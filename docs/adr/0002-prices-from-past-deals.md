# 2. Prices come from past deals by a fixed rule, never from the model

Date: 2026-12-14. Status: accepted.

## Context
A price is a commitment and a negotiation position. A model asked "what should this cost" produces a plausible number with no source. Sales teams price from what they sold before, and they know the floor under which a deal loses money.

## Decision
- The model only maps the tender's scope to price-list components and quantities, with the quote that states each one.
- Code prices each line: comparable deals are won deals of the same component from the last 36 months with a quantity between half and twice ours. The price is the median indexed unit price times our quantity, rounded to 100. The rows used are listed.
- The floor is the median hours per unit times quantity times the blended hourly cost plus a risk reserve. It is shown next to every price.
- No comparable deal means no price: the line goes to a person. Selling below the floor, or a buyer's budget under the floor, is flagged for a person to decide.
- The gate checks that every money figure in the draft's price section comes from a price line.

## Consequences
- The draft is often incomplete on price, by design. Unpriced lines are listed as open decisions.
- Quality depends on the deal table: wrong outcomes or hours make wrong prices and floors.
- The rule is simple enough to explain to a sales director in one sentence, which matters more here than a cleverer model.
