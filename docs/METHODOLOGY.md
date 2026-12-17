# Methodology

Every formula below is in `unitpricing/`. The tests in `tests/` pin the results quoted in the README.

## Quote

A quote has a primary unit (an SDK or a document type) and a secondary unit that sets overage (API endpoints or thousands of pages a month). The annual quote is built in seven steps:

1. Base price per unit for the tier, monthly
2. Plus overage per unit, monthly
3. Times the number of units
4. Minus the volume discount for that number of units
5. Times 12 months
6. Plus the platform fee, annual
7. Plus add-ons, each priced per unit per year

The number of units comes from the buyer's inputs: new plus existing SDKs for an SDK buyer and document types for a document buyer. For a document buyer the pages also come from its inputs (this month's pages, in thousands). Endpoints for an SDK buyer are part of the deal. This keeps the quote and the value check on the same buyer.

Overage works in one of two ways. **Per unit:** every SDK covers every endpoint, so each SDK pays overage on endpoints past its tier's allowance. **Pooled:** the page allowance is shared across document types, so overage is charged once on pages past the combined allowance and spread evenly across the units. The discount is the rate of the highest band whose threshold the unit count reaches, applied to the whole monthly amount, overage included. It is not a marginal discount.

## Value check

The value check counts hours the buyer's own staff would spend without the product over 36 months by default. It values them at the buyer's cost per hour. Present value uses a monthly discount rate (1% by default). One-time work counts in month 0.

**SDK buyer.** Hours fall into four groups:

- Building: hours to build one SDK times new SDKs, in month 0.
- Support issues: each month, API calls times issues per million calls times hours per issue. Calls grow with users, keeping calls per user constant.
- Onboarding: new users each month times onboarding hours per new user. Users grow at the monthly growth rate.
- API changes: changes a year times hours per change per SDK times all SDKs, spread evenly over the months.

**Document buyer.** Pages grow from today's volume at the monthly growth rate, as users do for the SDK buyer. Hours saved are pages keyed by hand each month times minutes per page. Two offsets come off. One is pages the API flags (one minus the straight-through rate) times review minutes per flagged page. The other is setup hours per document type in month 0.

**Assumed value** is kept apart and never enters the price check. For the SDK buyer it is extra users from faster growth times calls per user times revenue per call. For the document buyer it is pages times an assumed value per page, such as early-payment discounts from faster processing.

## Price check

The price check divides the annual quote by average yearly verifiable savings (undiscounted hours over the horizon times cost per hour, divided by years). It flags a quote above the price book's limit (50% by default) and reports the highest price that passes: the limit times yearly verifiable savings. With no verifiable savings, any price is flagged.

The check uses undiscounted yearly savings because the quote is an annual price paid each year, so it is compared with what the buyer saves in an average year. Present value answers a different question (the size of the buyer's three-year case) and is reported beside it. In the SDK example the limit is $193,981. Spreading the present value evenly over three years would give about $160,651. An annuity with the same present value would give about $192,093.

## Sensitivity

Each verifiable input moves down and up by 25% (counts such as SDKs move by one) with every other input held. The model reruns the value check and ranks inputs by the swing in verifiable present value. Inputs that only feed assumed value are left out. So are inputs at zero. A count that cannot go lower, such as a single document type, moves up only.

## AI coding effects

The AI test multiplies hours by one plus a study's effect on task time. "Build only" changes the hours to build each SDK. The wider case also changes hours per support issue and hours per API change. Onboarding new developer users is mostly not coding work, so it is left alone.

## Seats against per-SDK pricing

`unitpricing/compare.py` draws 1,000 synthetic buyers around the scenario's buyer (seed 42). A shared factor `z`, the scale of the buyer's API, moves several inputs together on the log scale:

| Input | How it is drawn |
| --- | --- |
| API calls a month | base × exp(1.0 z). Traffic is the scale factor and has no noise of its own |
| Developer users | calls ÷ base calls per user × exp(0.25 e) |
| Endpoints | 180 × exp(0.35 z + 0.35 e), kept between 20 and 1,000 |
| SDKs | 3 × exp(0.3 z + 0.35 e), rounded, kept between 1 and 10 |
| Engineers on the API team | 30 × exp(0.6 (ρ z + √(1 − ρ²) e)) |
| Hours to build an SDK, issues per million calls, hours per issue, API changes a year | base × exp(σ e), with σ of 0.2, 0.4, 0.3 and 0.4 |
| User growth a month | uniform between 0.5% and 3.5% |

Each `e` is a separate standard normal draw. ρ (`headcount_link`) is how closely headcount follows API scale. Nothing measured sets it, so the comparison runs at seven values from 0 to 1. The value check has no term for headcount, so seats can follow value only through ρ.

Each buyer is priced three ways. Each raises the same total revenue across the population:

- **Per engineer seat:** engineers × 12 × a seat price set so total revenue matches per-SDK pricing.
- **Per SDK:** the cheapest tier's quote for the buyer's SDKs and endpoints, with no add-ons.
- **Per SDK plus traffic:** 70% of the per-SDK quote plus a price per million API calls a year that raises the other 30% of revenue.

A buyer is **out of line** when its price takes more than double the median buyer's share of savings under the same scheme or less than half of it. Two measures with no threshold are also reported: the Gini coefficient of price as a share of savings and the rank correlation between price and verifiable savings.

`probes` reruns the comparison with one assumption changed at a time: traffic noise of 0.35, an endpoint loading of 0, an SDK loading of 0.6, a headcount spread of 0.3, a fifth of value replaced by a team-size term, a traffic layer at 15% or 50% of revenue, traffic reported in bands four times wide, every buyer on the Business tier and cost per hour varying by buyer (log spread 0.25).

The team-size probe replaces a fifth of each buyer's value with the average value times the buyer's engineers over the average engineers. It adds nothing on top. Because it also replaces a fifth of the variation that comes from issue rates, hours per issue and growth, it lowers the out-of-line share under every scheme, not only seats. The traffic-noise probe draws one more random number for each buyer, so later draws shift and its buyers are not the base case's buyers. The cost probe draws from its own random stream, so every other input matches the base case. A banded buyer pays on the geometric middle of its band. `seed_ranges` reruns the sweep for seeds 1 to 50.

The comparison shows which unit follows value in a population built on these assumptions. It does not measure real buyers. The README gives the results.

## Support agent

Seats needed are conversations a month that people handle (one minus the resolution rate) divided by conversations one person handles a month. Seat revenue is seats times the seat price. Seats plus resolutions adds resolved conversations times the price per resolution. Billed resolutions include customers who left without confirming the answer helped, at the scenario's assumed share. Confirmed resolutions leave those out.

## Number check

`check_numbers` finds every number in a summary and lists any that matches no model output in the form the summary prints it: the quote and its steps, hours, savings, shares, the price check limit and the horizon. It catches a wrong or invented figure. It does not check wording, so a reader still has to check that each number is attached to the right claim.
