# Methodology

Every formula below is in `unitpricing/`. The tests in `tests/` pin the results quoted in the README.

## Quote

A quote has a primary unit (an SDK or a document type) and a secondary unit that sets overage (API endpoints or thousands of pages a month). The annual quote is built in seven steps:

1. Base price per unit for the tier, monthly
2. Times the number of units
3. Minus the graduated volume discount, on the base price only
4. Plus overage on secondary units past the allowance, monthly and never discounted
5. Times 12 months
6. Plus the platform fee, annual
7. Plus add-ons, each priced per unit per year

The number of units comes from the buyer's inputs: new plus existing SDKs for an SDK buyer and document types for a document buyer. For a document buyer the pages also come from its inputs (this month's pages, in thousands). Endpoints for an SDK buyer are part of the deal. This keeps the quote and the value check on the same buyer.

Overage works in one of two ways. **Per unit:** every SDK covers every endpoint, so each SDK pays overage on endpoints past its tier's allowance. **Pooled:** the page allowance is shared across document types, so overage is charged once on pages past the combined allowance and spread evenly across the units. The discount is graduated, like tax brackets: each unit gets the rate of the band its position reaches, so the first SDK keeps list price and the second to fifth get the first band's rate. It applies to the base price only.

**Fences.** Each tier but the last sets the most units and the most secondary units it may cover. A buyer past a fence is not offered that tier. The cheapest tier the model offers is always one the buyer may use. The last tier has no fences, so every buyer has one.

**No price drop from adding a unit.** Two rules keep the quote rising with units. The graduated discount means an added unit always costs at least its base price less the top rate. For a pooled allowance, the loader rejects a tier whose allowance per unit is worth more at the overage rate than the unit costs after the top discount, since adding a unit would then cut overage by more than it adds. `unitpricing/checks.py` tests both price books from 1 to 40 units.

## Value check

The value check counts hours the buyer's own staff would spend without the product, month by month, over 36 months by default (whole years only). It values them at the buyer's cost per hour. One-time work counts in month 0.

**SDK buyer.** Hours fall into four groups:

- Building: hours to build one SDK times new SDKs, in month 0.
- Support issues: each month, API calls times issues per million calls times hours per issue. Calls grow with users, keeping calls per user constant.
- Onboarding: new users each month times onboarding hours per new user. Users grow at the monthly growth rate.
- API changes: changes a year times hours per change per SDK times all SDKs, spread evenly over the months.

**Document buyer.** Pages grow from today's volume at the monthly growth rate, as users do for the SDK buyer. Hours saved are pages keyed by hand each month times minutes per page. Two offsets come off. One is pages the API flags (one minus the straight-through rate) times review minutes per flagged page. The other is setup hours per document type in month 0.

**Assumed value** is kept apart and never enters the price rule. For the SDK buyer it is extra users from faster growth times calls per user times revenue per call. For the document buyer it is pages times an assumed value per page, such as early-payment discounts from faster processing.

## Savings bases and the price rule

The same monthly hours give two bases a seller quotes against:

- **First year:** month 0 plus months 1 to 12. This is the default, so growth in later years cannot flatter an annual quote.
- **Present value:** every month discounted at the monthly rate (1% by default), month 0 undiscounted.

The model also computes an average year (every month divided by the number of years) for the README tables and the seat comparison. It is not offered as a basis, because its share sits within a point of the first year's.

The quote is compared on the same basis. For the first year it is the annual quote. For present value it is the present value of one annual payment at the start of each year, so both sides are discounted. The rule passes a quote that takes no more than its share of savings (50% by default) and reports the annual price it allows: the share times savings, divided by the payment factor on present value. With no modeled savings, any price fails.

When the quote passes on the chosen basis but fails on another, the app says so. That happens most often on the first-year basis when one-time build hours are a large part of the savings.

`unitpricing/checks.py` recomputes every basis from the buyer's inputs in a separate loop and confirms that changing assumed revenue moves none of them.

## Sensitivity

Each buyer-checkable input moves down and up by 25% (counts such as SDKs move by one) with every other input held. The model reruns the value check and ranks inputs by the swing in modeled savings (present value on the command line, the chosen basis in the app). Inputs that only feed assumed value are left out. So are inputs at zero. A count that cannot go lower, such as a single document type, moves up only.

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
- **Per SDK:** the cheapest quote among the tiers the buyer's fences allow, for its SDKs and endpoints, with no add-ons.
- **Per SDK plus traffic:** 70% of the per-SDK quote plus a price per million API calls a year that raises the other 30% of revenue.

A buyer is **out of line** when its price takes more than double the median buyer's share of savings under the same scheme or less than half of it. Two measures with no threshold are also reported: the Gini coefficient of price as a share of savings and the rank correlation between price and modeled savings.

`probes` reruns the comparison with one assumption changed at a time: traffic noise of 0.35, an endpoint loading of 0, an SDK loading of 0.6, a headcount spread of 0.3, a fifth of value replaced by a team-size term, a traffic layer at 15% or 50% of revenue, traffic reported in bands four times wide, every buyer on the Premium tier (which has no fences) and cost per hour varying by buyer (log spread 0.25).

The team-size probe replaces a fifth of each buyer's value with the average value times the buyer's engineers over the average engineers. It adds nothing on top. Because it also replaces a fifth of the variation that comes from issue rates, hours per issue and growth, it lowers the out-of-line share under every scheme, not only seats. The traffic-noise probe draws one more random number for each buyer, so later draws shift and its buyers are not the base case's buyers. The cost probe draws from its own random stream, so every other input matches the base case. A banded buyer pays on the geometric middle of its band. `seed_ranges` reruns the sweep for seeds 1 to 50.

The comparison shows which unit follows value in a population built on these assumptions. It does not measure real buyers. The README gives the results.

## Support agent

Seats needed are conversations a month that people handle (one minus the resolution rate) divided by conversations one person handles a month. Seat revenue is seats times the seat price. Seats plus resolutions adds resolved conversations times the price per resolution. Billed resolutions include customers who left without confirming the answer helped, at the scenario's assumed share. Confirmed resolutions leave those out.

## Number check

`check_numbers` finds every number in a summary and lists any that matches no model output in the form the summary prints it: the quote and its steps, hours, savings, shares, the price check limit and the horizon. It catches a wrong or invented figure. It does not check wording, so a reader still has to check that each number is attached to the right claim.
