# Assumptions

Every price and buyer input in `scenarios/` is synthetic. The SDK scenario draws on the general structure of a quoting and ROI model I built as a consultant to Stainless. None of its prices, fees, allowances, fences, add-ons, discount rates or discount thresholds come from Stainless. The tier names, structure and add-ons were chosen so the price book resembles no real one. The only figures taken from published sources are the three AI coding effects.

## SDK generator (`scenarios/sdk_generator.json`)

| Input | Value | Source |
| --- | --- | --- |
| Tiers: Basic, Standard, Premium | $300, $550, $1,000 per SDK a month | Synthetic |
| Endpoints included per SDK | 60, 150, 400 | Synthetic |
| Overage per extra endpoint, per SDK | $3, $2, $1 a month, never discounted | Synthetic |
| Fences | Basic up to 2 SDKs and 120 endpoints, Standard up to 6 SDKs and 600 endpoints, Premium none | Synthetic |
| Platform fee | none, $6,000, $18,000 a year | Synthetic |
| Add-ons per SDK | docs site $3,000 (Standard) or $2,500 (Premium), private deployment $9,000 (Premium) a year | Synthetic |
| Volume discount, graduated | 4% on the 2nd to 5th SDK, 10% on the 6th to 11th, 18% from the 12th, on the base price only | Synthetic |
| Price rule | a quote may take up to 50% of modeled savings, first-year basis by default | My choice |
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
| Tiers: Basic, Standard, Premium | $400, $1,500, $2,400 per document type a month | Synthetic |
| Pages included per document type, pooled | 5,000, 20,000, 50,000 a month | Synthetic |
| Overage per thousand pages | $60, $40, $25, never discounted | Synthetic |
| Fences | Basic up to 2 types and 20,000 pages a month, Standard up to 8 types and 200,000 pages, Premium none | Synthetic |
| Platform fee | none, $5,000, $15,000 a year | Synthetic |
| Add-ons per document type | review queue $4,000 (Standard) or $3,500 (Premium), private deployment $12,000 (Premium) a year | Synthetic |
| Volume discount, graduated | 8% on the 4th to 7th type, 15% from the 8th, on the base price only | Synthetic |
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
