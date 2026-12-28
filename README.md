# Pricing the work in a unit the buyer can check

**[Interactive demo](https://unit-pricing-model.streamlit.app/)** · [Sample buyer summary (PDF)](docs/sample_buyer_summary.pdf) · [Essay: When AI does the work, price the work](https://sebastianquadrat.com/writing/when-ai-does-the-work-price-the-work/)

[![CI](https://github.com/smquadrat/unit-pricing-model/actions/workflows/ci.yml/badge.svg)](https://github.com/smquadrat/unit-pricing-model/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6E675E.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.10%2B%20model%20%C2%B7%203.11%2B%20app-3E6B73.svg)

I built this model to price a product on a unit of work the buyer already counts and to check that price against savings modeled from inputs the buyer can check in its own records. It follows the general structure of a quoting and ROI model I built for Stainless, rebuilt from scratch with synthetic products, tiers and inputs. Every price and input here is synthetic. The price books are designed not to resemble any real one.

A buyer or seller can change most inputs in the Streamlit app, in a scenario file or from the command line. The model then rebuilds the quote, reruns the value check on two bases (first year and present value) and tests the quote against a rule: no more than half of modeled savings by default (the rule is an input).

I also used the model to illustrate the choice of unit on 1,000 synthetic buyers, each priced three ways that raise the same total revenue. The population is built on the premise my essay argues, that a buyer’s savings come from the work done for it and not from its headcount. The results show how pricing behaves under that premise and how the way the buyers were drawn shapes it. They cannot test the premise itself:

- **Per-SDK pricing left 31% to 38% of buyers out of line with their savings across 50 random seeds. Seats left 37% to 45%** when engineering headcount follows API traffic at a correlation of 0.6. The ranges overlap, but within every one of the 50 seeds per-SDK pricing beats seats (seed 42: 33.6% and 41.3%). Out of line means paying more than double the share of savings the median buyer pays or less than half of it.
- **Seats caught up once that correlation reached 0.8** (0.8 or 0.9 across 50 random seeds).
- **A traffic layer cut the out-of-line share to 21% to 29% across seeds (25.1% at seed 42).** It raises 30% of revenue, with the per-SDK quote scaled to the other 70%. Support work is 68% of the hours the base buyer saves over 36 months and 59% in the first year. That work scales with API traffic, which the SDK count tracks only weakly in this population.
- **The ranking can flip.** If endpoints did not follow API scale, the two would be almost level at 0.6. Replacing a fifth of each buyer’s value with a term that scales with team size puts seats ahead. [What tilts the result](#what-tilts-the-result) has each case.

![How the model works: a seller’s price book and the buyer’s own inputs produce a quote and a value check, the price check compares them and the buyer receives a summary whose numbers are checked against the model](docs/diagrams/overview.png)

The quote and the value check in my essay [When AI does the work, price the work](https://sebastianquadrat.com/writing/when-ai-does-the-work-price-the-work/) come from this model. [A short summary of the model](https://sebastianquadrat.com/work/#unit-pricing) is on my website. My [inference-cost pricing model](https://github.com/smquadrat/inference-cost-pricing-model) covers the other limit on price: what an AI product costs to serve.

## The app

[![The app’s first screen: the price rule, the verdict, the explained controls, four numbers and the waterfall of the quote](docs/app_first_screen.png)](https://unit-pricing-model.streamlit.app/)

The top of the [interactive demo](https://unit-pricing-model.streamlit.app/) at default settings (SDK
generator), on synthetic data. The demo runs the model on one buyer at a time and includes the seat comparison. The
probes, seed ranges and AI-coding reruns below run from the command line. The demo may take a minute to wake if
nobody has opened it recently.

**What it aims to show.** When a product is priced per unit of work, the buyer still needs a reason to pay that
price. The app checks one quote against the savings it would bring the buyer and shows which assumption those
savings rest on.

**How to read it.** The page opens with the price rule: a quote passes when it takes no more than 50% of the
buyer’s first-year savings. The badge says Within the price rule, Over the price rule or No savings to price against.
The verdict gives the share of first-year savings the quote takes and the share over 36 months with savings
discounted to today. The controls on the left are what a seller quotes (tier, SDKs, endpoints) and the two buyer
figures that move savings most, each with a one-line explanation. The four numbers are the annual quote, modeled
savings, the share and the highest price the rule allows. One waterfall builds the $27,432 quote from the base price,
volume discount, overage and platform fee. A second builds savings source by source and sets the quote against them.
Support work is 59% of them. Further down, each input moves 10% up and down, so the inputs worth checking first stand
out.

**Try this.** Lower support issues to 1 per million calls and the share rises to 14.3%. Set the tier to Basic and the
app says Basic allows up to 2 SDKs, fewer than this buyer needs. On **Assumptions**, every other buyer input, the
assumed-value inputs, the horizon and the rule are explained and editable, with the verdict on top. **Seats** shows
when seat pricing would catch up, on either product. **Method** builds the quote in seven steps and lists every tier
with its limits.

## Checks that do not depend on the sample buyers

These are implementation and property checks on synthetic inputs. They do not validate the model against real buyers. `unitpricing/checks.py` draws 500 SDK buyers, 500 document buyers and 2,000 quotes at random from wide ranges and tests what must hold for any input:

| Claim | Kind | Result |
| --- | --- | --- |
| Changing assumed revenue moves modeled savings and the price test | Identity | By $0, on all 1,000 buyers and every basis |
| First year, average year and present value, recomputed in a separate loop | Identity | Match to a relative 1e-13 |
| At the price the rule allows, the quote’s share equals the rule | Identity | To rounding error |
| Quotes recomputed in plain arithmetic | Property | 2,000 of 2,000 match |
| Adding endpoints, pages or units never lowers a quote | Property | No exceptions, including both price books from 1 to 40 units |
| A buyer is never offered a tier its fences exclude | Property | No exceptions |
| Net savings fall as fewer pages pass without review | Property | 15,000 steps on 500 document buyers, no exceptions |

The same properties hold on three other seeds. `tests/test_workbench.py` recomputes every figure.

## What it does

- **Builds a quote in seven steps:** base price per unit by tier, times the number of units, minus a graduated volume discount on the base, plus overage on a second unit (never discounted), times 12 months, plus a platform fee, plus add-ons. The overage allowance is either per unit (endpoints, which every SDK covers) or pooled (pages). Each tier has fences, the most units and endpoints or pages it may cover, so a heavy buyer cannot buy a light tier.
- **Runs a value check** on the hours the buyer’s own staff would otherwise spend, on two bases, keeps assumed revenue apart and tests the quote against a rule on the same basis. On present value, the yearly quote payments are discounted too.
- **Illustrates the choice of unit** against seat pricing on synthetic buyers and reruns the value check as if the buyer’s engineers used AI coding tools.
- **Checks a buyer summary** by listing any number in it that matches no model output.

It covers three synthetic products: an SDK generator priced per SDK, a document extraction API priced per document type with a pooled page allowance and an AI support agent priced per resolution.

## Use your own numbers

```bash
pip install -r requirements.txt
streamlit run app.py
```

The app answers one question: what share of the buyer’s savings does this quote take? The first screen gives the price rule, the verdict and the change that would flip it, five explained controls, four numbers, a waterfall of the quote, a waterfall of savings by source against the quote and the five inputs that move savings most, each moved 10%. API calls, the support issue rate and hours per issue multiply into one support term, so they share one bar. The rule uses first-year savings. The verdict also gives the present-value share. Average year appears in this README’s tables below for reference. The Assumptions tab holds every other input, explained and editable. The Seats tab compares per-SDK pricing with seats on synthetic buyers, with one chart and one table. The Method tab holds the seven-step quote, every tier with its fence, the value-check formulas, the choices built in and where the model stops. Reset returns every input and the product to the first load. The number of SDKs or document types always comes from the buyer’s inputs, as do a document buyer’s pages, so the quote and the value check describe the same buyer. The AI-coding rerun, the probes behind the seat comparison and the AI support agent example stay in the command line and this README.

From the command line, `--set` changes one input for a run without editing the file:

```bash
python -m unitpricing value --scenario document_api --set buyer.straight_through_rate=0.85
python -m unitpricing quote --tier Premium --add-on docs_site
python -m unitpricing check --set price_book.tiers.1.base_per_unit=900
python -m unitpricing check --basis present_value
python -m unitpricing compare --link 0.4 --probes
python -m unitpricing summary --set 'ai_coding={"study":"metr_2025","applies_to":"all"}'
```

`python -m unitpricing --help` lists every command. To start from your own figures, copy a file in `scenarios/` and pass its path to `--scenario`. Inputs are checked when they load. A negative or missing number, a share above 100%, a cost per hour of zero, a horizon that is not whole years, a top tier with fences or a pooled allowance worth more than the unit that brings it stops the run with a message that names the field.

## Results on the synthetic examples

### SDK generator

A buyer adds three SDKs for an API with 180 endpoints.

| Tier | Annual quote | First-year savings | Average year | Present value | May this buyer use it? |
| --- | --- | --- | --- | --- | --- |
| Basic | $23,472 | 6.8% | 6.1% | 6.5% | No: Basic allows up to 2 SDKs |
| Standard | $27,432 | 7.9% | 7.1% | 7.6% | Yes |
| Premium, no add-ons | $53,040 | 15.4% | 13.7% | 14.7% | Yes |

Savings come to $345,183 in the first year, $387,962 in an average year and $963,907 in present value. The first year is the default basis, so later growth cannot flatter an annual quote. On present value, the three yearly payments are discounted too. Standard passes the 50% rule on every basis. First-year savings would have to fall 84%, to $54,864, before its quote reached the rule. A share this low can mean the price is too low or the savings inputs too generous. The app says so.

![The Standard quote built step by step, from $550 per SDK a month to $27,432 a year](docs/diagrams/quote_steps.png)

Hours the buyer would not spend over 36 months:

| Work | Hours | Share |
| --- | --- | --- |
| Building the SDKs | 360 | 4.6% |
| Handling support issues | 5,303 | 68.3% |
| Onboarding new users | 1,664 | 21.4% |
| Updating SDKs after API changes | 432 | 5.6% |

These hours are worth $963,907 in present value at $150 an hour. Assumed revenue from faster growth comes to $2,349,550. That is more than twice as much, but it rests on a growth assumption the buyer has to accept. Moving cost per hour by 25% moves savings by 25%. Moving API traffic, the support issue rate or hours per issue by 25% moves them by about 17%. Building the SDKs barely registers.

**If the buyer’s engineers use AI coding tools.** Building is under 5% of the hours, so speeding up only the build leaves the savings almost unchanged. If the same effect also applies to support issues and API updates, the result depends on which study you believe. Onboarding new developer users is mostly not coding work, so it is left alone.

| Study | Effect on task time | Savings kept, build only | Savings kept, build, support and API updates |
| --- | --- | --- | --- |
| GitHub Copilot experiment, 2023 | 55.8% less time | 97% | 56% |
| Google experiment, 2024 | about 21% less time | 99% | 83% |
| METR experiment, 2025 | 19% more time | 101% | 115% |

### Document extraction API

A buyer processes 60,000 pages a month across four document types. In the synthetic pilot, 70% of pages need no one to touch them.

| | Hours over 36 months |
| --- | --- |
| Keying pages in by hand | 95,970 |
| Less reviewing flagged pages | 10,797 |
| Less setting up document types | 160 |
| Net hours saved | 85,014 |

Rows are rounded, so they may not add up exactly.

At $45 an hour that is $3,147,522 in present value. The Standard quote of $75,560 a year is 7.2% of first-year savings ($1,050,092), 5.9% of average yearly savings ($1,275,204) and 6.4% of present value. Basic is cheaper at $47,616 but allows only two document types. Here the modeled case is far larger than the assumed one ($118,487), the reverse of the SDK example. A 25% change in minutes per page moves savings by about 28% either way. The same change in page volume or cost per hour moves them by 25%. The same change in the straight-through rate moves them by about 7%, so how long manual entry takes today matters more to this buyer than how good the extraction is.

### AI support agent

20,000 conversations a month, one person per 800 conversations, $100 a seat and $0.90 per resolution:

![Seat revenue falls from $2,250 to $250 a month as the agent’s resolution rate rises from 10% to 90%, while seats plus resolutions rises to $16,450](docs/diagrams/support_revenue.png)

| Resolution rate | Seats needed | Seat pricing, monthly | Seats plus resolutions, monthly |
| --- | --- | --- | --- |
| 25% | 18.75 | $1,875 | $6,375 |
| 40% | 15.00 | $1,500 | $8,700 |
| 55% | 11.25 | $1,125 | $11,025 |
| 70% | 7.50 | $750 | $13,350 |
| 80% | 5.00 | $500 | $14,900 |

Under seat pricing the vendor earns less as its agent does more of the work. A billed resolution can include a customer who left without confirming the answer helped. The example assumes 30% of billed resolutions are of that kind, so it reports confirmed resolutions as well.

## How the seat comparison works

`unitpricing/compare.py` draws 1,000 buyers around the SDK scenario’s buyer from seed 42. One shared factor, the scale of the buyer’s API, sets its traffic. Users, endpoints and the number of SDKs follow the same factor and also have noise of their own. Build hours, issue rates and API change rates vary on their own. The draws are listed in [METHODOLOGY.md](docs/METHODOLOGY.md).

Each buyer is priced three ways that raise the same total revenue across the population. Seat pricing charges per engineer on the buyer’s API team. Per-SDK pricing uses the cheapest tier for the buyer’s SDKs and endpoints. The layered price takes 70% of the per-SDK quote and adds a charge per million API calls that raises the other 30%. Holding revenue fixed means the comparison is about who pays what, not about how much the vendor earns.

![Out-of-line share by how closely headcount follows API traffic: seats fall from 55.1% at 0 to 18.5% at 1, per SDK stays at 33.6% and per SDK plus traffic at 25.1%](docs/diagrams/seats_vs_units.png)

At a headcount correlation of 0.6:

| | Out of line | Median price as a share of savings | Gini of those shares | Rank correlation of price with savings |
| --- | --- | --- | --- | --- |
| Per engineer seat | 41.3% | 7.0% | 0.426 | 0.55 |
| Per SDK | 33.6% | 6.7% | 0.374 | 0.72 |
| Per SDK plus traffic | 25.1% | 6.2% | 0.318 | 0.83 |

Median shares differ even though total revenue is the same, because each scheme spreads that revenue differently across buyers. The Gini coefficient and the rank correlation need no threshold and rank the three the same way. Across 50 seeds at 0.6, seats left 36.9% to 44.7% of buyers out of line, per SDK 31.1% to 38.4% and per SDK plus traffic 20.5% to 29.0%. The ranges overlap, but the ranking holds within every seed. The price rule itself flags almost no one at this revenue level (0.7% under seats, 0.2% per SDK, none with the traffic layer), so it cannot show the spread.

Per-SDK pricing misses for a reason the model makes visible. Support work scales with API traffic, which the number of SDKs follows only weakly. Buyers with heavy traffic for each SDK pay a small share of their savings and buyers with light traffic pay a large one (a rank correlation of -0.70 between traffic per SDK and price as a share of savings). A traffic layer fixes part of that. An SDK vendor cannot see a buyer’s traffic, so in practice the layer would be a band the buyer reports.

### What tilts the result

Three choices in the synthetic population favor per-SDK pricing over seats:

- The value check has no term for headcount, so seats follow value only through the assumed correlation between headcount and traffic.
- Traffic has no noise of its own. It drives support work, most of the value, which helps the traffic layer most.
- Endpoints follow API scale and feed per-SDK overage, which helps per-SDK pricing.

Each row changes one assumption, at a headcount correlation of 0.6:

| Change | Seats | Per SDK | Per SDK plus traffic | Seats catch up at |
| --- | --- | --- | --- | --- |
| As built | 41.3% | 33.6% | 25.1% | 0.8 |
| Traffic gets noise of its own (0.35) | 43.8% | 35.8% | 26.6% | 0.9 |
| Endpoints do not follow API scale | 41.3% | 40.9% | 30.7% | 0.8 |
| SDK count follows API scale twice as closely | 43.3% | 26.1% | 18.8% | 1.0 |
| Headcount varies half as much | 42.9% | 33.6% | 25.1% | never |
| A fifth of value replaced by a team-size term | 23.0% | 25.4% | 15.4% | 0.6 |
| Traffic layer raises 15% of revenue | 41.3% | 33.6% | 28.4% | 0.8 |
| Traffic layer raises 50% of revenue | 41.3% | 33.6% | 18.5% | 0.8 |
| Traffic reported in bands four times wide | 41.3% | 33.6% | 24.4% | 0.8 |
| Every buyer on the Premium tier, which has no fences | 41.3% | 42.8% | 33.5% | 0.6 |
| Cost per hour varies by buyer (spread 0.25) | 42.4% | 35.1% | 25.8% | 0.8 |

The team-size row replaces a fifth of each buyer’s value with the average value scaled by the buyer’s engineers. It adds no value on top. The traffic-noise row adds a random draw for each buyer, so its buyers differ from the base case. Every other row keeps the same buyers. Banding traffic barely changes the layered result, so a band the buyer reports would work about as well as exact traffic. Putting every buyer on one tier makes per-SDK pricing worse than seats, so the tier ladder and its fences do part of the work.

`python -m unitpricing compare --probes --seeds 50` prints the sweep, the table at 0.6, the traffic correlation, the probes and the seed ranges. `tests/test_compare.py` pins those figures.

## Limitations

- All prices and buyer inputs are synthetic. The model shows how the mechanism works and says nothing about real prices, real savings or how real buyers would respond.
- The seat comparison assumes savings come from the work and depends on how the synthetic buyers are drawn, as the table above shows. It illustrates a mechanism and is not evidence about real buyers.
- Out of line uses thresholds I chose: double and half the median share. The Gini coefficient and rank correlation give threshold-free views.
- Hours saved assume the buyer would otherwise do the work with its own staff at a fixed hourly cost.
- The volume discount is graduated: each unit gets the rate of the band its position reaches. Real price books often discount every unit at the highest band reached, which can make an extra unit lower the price.
- The three AI studies measured different tasks and developers. Applying their effects to SDK work is an illustration only.
- The support example treats seats as proportional to conversations handled by people, which is simpler than real staffing.
- The number check catches a wrong or invented figure. It does not catch a correct figure attached to the wrong claim, so a person still reads the summary.

## Run it

**Release checks.** `pytest` also runs `tests/test_limits.py`, which sets every input to its lowest and highest
allowed value in every example and fails on a crash, an internal field name on screen or a page left without a result.
`RUN_BROWSER_TESTS=1 pytest tests/browser` drives the app in Chromium: both Reset buttons, an example switched after
edits, no sideways scroll at 390 px, a title on every chart axis and waterfall labels that add up. CI runs both.
`python scripts/check_screens.py` captures every tab at 1280 and 390 px and lists any screen that changed against the
approved images.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest                     # 187 tests, including headless runs of the app and the limit test
python scripts/run_examples.py       # every worked example above
streamlit run app.py
```

The model itself needs only the Python standard library, from Python 3.10. The app needs Streamlit, Plotly and pandas on Python 3.11 or later. `python scripts/build_diagrams.py --png` redraws the diagrams from the model and `python scripts/build_sample_summary.py` rebuilds the [sample buyer summary](docs/sample_buyer_summary.pdf). Both need Playwright and Chrome.

## Files

```
app.py                       Streamlit app
scenarios/                   SDK generator, document API and support agent, as JSON
unitpricing/quote.py         seven-step quote, fences, graduated discount, per-unit and pooled overage
unitpricing/value.py         value checks for both buyers, three savings bases, the price rule, AI effects
unitpricing/narrative.py     generated result line, nearest flip and evidence figures for the app
unitpricing/checks.py        property checks on random buyers and quotes
ui/                          the app's look, field registry and input state
unitpricing/analysis.py      sensitivity and highest passing price
unitpricing/compare.py       seats against per-SDK pricing, probes and seed ranges
unitpricing/agent.py         support agent example
unitpricing/summary.py       buyer summary and number check
unitpricing/scenario.py      loading, input checks and --set overrides
unitpricing/__main__.py      command line
docs/                        methodology, assumptions, diagrams, sample buyer summary
tests/                       tests that pin the figures in this README
```

## Sources

- Peng and others, [The Impact of AI on Developer Productivity: Evidence from GitHub Copilot](https://arxiv.org/abs/2302.06590), 2023
- Paradis and others, [How much does AI impact development speed?](https://arxiv.org/html/2410.12944v2), Google, 2024
- Becker and others, [Measuring the Impact of Early-2025 AI on Experienced Open-Source Developer Productivity](https://arxiv.org/abs/2507.09089), METR, 2025
- Intercom, [Fin AI Agent outcomes](https://www.intercom.com/help/en/articles/8205718-fin-ai-agent-resolutions), for how assumed resolutions are counted

Diagrams use [Newsreader](https://github.com/productiontype/Newsreader) under the SIL Open Font License.

Author: Sebastian Quadrat. License: MIT.
