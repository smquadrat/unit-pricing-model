# Assumptions

Every price and buyer input in `scenarios/` is synthetic. The SDK scenario draws on the general structure of a quoting and ROI model I built as a consultant to Stainless. None of its prices, fees, endpoint allowances, discount rates or discount thresholds come from Stainless. The only figures taken from published sources are the three AI coding effects.

## SDK generator (`scenarios/sdk_generator.json`)

| Input | Value | Source |
| --- | --- | --- |
| Tiers: Starter, Business, Enterprise | $120, $700, $900 per SDK a month | Synthetic |
| Endpoints included per SDK | 40, 150, 250 | Synthetic |
| Overage per extra endpoint, per SDK | $6, $4, $4 a month | Synthetic |
| Enterprise platform fee | $40,000 a year | Synthetic |
| Enterprise add-ons per SDK | streaming $8,000, custom code $15,000 a year | Synthetic |
| Volume discount | 10% from 2 SDKs, 25% from 4, 40% from 8 | Synthetic |
| Price-check limit | 50% of verifiable yearly savings | My choice |
| New SDKs | 3 | Synthetic |
| Hours to build one SDK | 120 | Synthetic |
| API calls a month | 25,000,000 | Synthetic |
| Support issues per million calls | 4 | Synthetic |
| Hours per support issue | 1 | Synthetic |
| Developer users | 40,000 growing 2% a month | Synthetic |
| Onboarding hours per new user | 0.04 | Synthetic |
| API changes a year | 4, at 12 hours per SDK each | Synthetic |
| Cost per engineering hour | $150 | Synthetic |
| Horizon and discount rate | 36 months at 1% a month | My choice |
| Assumed revenue | 1% extra user growth a month, 625 calls per user (the same as today's traffic per user), $0.01 per call | Synthetic |

## Document extraction API (`scenarios/document_api.json`)

| Input | Value | Source |
| --- | --- | --- |
| Tiers: Starter, Business, Enterprise | $600, $2,500, $3,000 per document type a month | Synthetic |
| Pages included per document type, pooled | 3,000, 25,000, 50,000 a month | Synthetic |
| Overage per thousand pages | $200, $60, $50 | Synthetic |
| Enterprise platform fee | $30,000 a year | Synthetic |
| Enterprise add-ons per document type | private deployment $20,000, review queue $6,000 a year | Synthetic |
| Volume discount | 10% from 4 document types, 20% from 8 | Synthetic |
| Document types | 4 | Synthetic |
| Setup hours per document type | 40 | Synthetic |
| Pages a month | 60,000 today, growing 1.5% a month | Synthetic |
| Minutes to key a page by hand | 2, a field-heavy page such as a multi-line invoice | Synthetic |
| Share of pages no one touches | 70%, as if measured in a pilot | Synthetic |
| Minutes to review a flagged page | 0.75 | Synthetic |
| Cost per hour of staff time | $45, fully loaded | Synthetic |
| Assumed value per page | $0.05 | Synthetic |

## AI support agent (`scenarios/support_agent.json`)

| Input | Value | Source |
| --- | --- | --- |
| Conversations a month | 20,000 | Synthetic |
| Conversations one person handles a month | 800 | Synthetic |
| Seat price | $100 a month | Synthetic |
| Price per resolution | $0.90 | Synthetic |
| Billed resolutions where the customer left without confirming | 30% | Synthetic |
| Resolution rates shown | 25%, 40%, 55%, 70%, 80% | Synthetic |

Intercom's help center counts a Fin conversation as resolved when the customer leaves after Fin's last answer without asking for more help, which it calls an assumed resolution ([Fin AI Agent outcomes](https://www.intercom.com/help/en/articles/8205718-fin-ai-agent-resolutions)). The 30% share stands in for assumed resolutions. It is not taken from Intercom.

## AI coding effects

| Study | Effect on task time | What was measured |
| --- | --- | --- |
| Peng and others, 2023 | 55.8% less time | Professional developers recruited online, writing an HTTP server in JavaScript with and without GitHub Copilot ([arXiv](https://arxiv.org/abs/2302.06590)) |
| Paradis and others, Google, 2024 | about 21% less time | 96 Google software engineers on an enterprise-grade task, with and without three AI features ([arXiv](https://arxiv.org/html/2410.12944v2)) |
| Becker and others, METR, 2025 | 19% more time | 16 experienced developers on 246 tasks in mature open-source projects they work on ([arXiv](https://arxiv.org/abs/2507.09089)) |

The studies measured different tasks and developers. Applying their effects to SDK work is an illustration, not an estimate.

## Seat comparison

The ranges that move the synthetic population are in [METHODOLOGY.md](METHODOLOGY.md). Four choices drive the result and are mine, not measured:

- How closely engineering headcount follows API traffic. The comparison runs across the whole range from 0 to 1.
- How the population is drawn. Traffic is the scale factor with no noise of its own. Endpoints and SDKs load on it at 0.35 and 0.3. Value has no headcount term. The README's probe table changes each of these.
- Out of line means more than double or less than half the median buyer's share of savings.
- The traffic layer raises 30% of revenue. The probes also run it at 15% and 50%.
