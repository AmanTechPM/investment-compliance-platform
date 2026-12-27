# Build-or-buy method

How the model in `src/icp/strategy/` reaches a recommendation, what each number means, and how to change it.

## Two kinds of input

| Kind | Where | Examples | Who changes it |
| --- | --- | --- | --- |
| Measured evidence | The six products' benchmark reports, and the candidate pre-trade module run on the same probes | Probes stopped, obligations missed, planted cases caught within capacity, defects found, threads found, cases prevented | Nobody by hand: it changes when the controls or the data change |
| Assumptions | `src/icp/data/strategy.toml` | Engineer-years to build and run, licences, months to go live, days to make a change, coverage, confidentiality, exit, the weights, the backlog's effort | The product manager, with finance, engineering and procurement, replacing illustrative values with estimates and quotes |

Each option in `strategy.toml` carries a `note` saying why its numbers are what they are.

## Step 1: the control standard

Each area has a standard written before scoring. An option that misses it is not eligible, whatever it costs.

| Area | Standard | Evidence used |
| --- | --- | --- |
| Pre-trade | Every restricted-list probe stopped, in every instrument of the issuer | Product 1's control test, plus the candidate run on the same probes |
| Disclosure data | No missed or false obligation in the quarter | Product 2's vendor evaluation against the truth |
| Surveillance | Every clear planted case caught within 40 alerts a month, and every data outage flagged | Product 3's scorecard, tuning within capacity and outage experiments |
| Reporting | Every planted defect found within seven days of starting | Product 4's replayed quarter, by control |
| Regulatory change | Every thread found, no duplicate rows, no open item falsely overdue | Product 5's pipeline variants |
| Personal trading | All four planted front-running and trading-ahead cases refused before the trade | Product 6's policy comparison |

## Step 2: the score

Each option gets a score from 0 to 1 on each criterion, and the total is the weighted sum.

| Criterion | Score | Notes |
| --- | --- | --- |
| Effectiveness | Measured, per area (below) | The only measured criterion |
| Cost | Cheapest five-year cost in the area ÷ this option's | Five-year cost = build + integration + 5 × (run + licence), in engineer-years |
| Coverage | 1 to 5, ÷ 5 | What else the option covers that the firm needs: a package's scenario library, an engine's other report types |
| Agility | Fewest days to make a change in the area ÷ this option's | A rule, threshold or mapping, when a regulation or policy changes |
| Time | (fewest months in the area + 1) ÷ (this option's + 1) | Months until the control is live |
| Confidentiality | 1, 0.75 or 0.5 | Whether lists, orders or employees' trades leave the firm |
| Exit | 1 to 5, ÷ 5 | How easily the firm could leave later |

Effectiveness, per area:

| Area | Formula |
| --- | --- |
| Pre-trade | Probes stopped ÷ probes |
| Disclosure data | The average of the share of obligations right with the calendar and without it (the stress case) |
| Surveillance | The average of (recall × the share of alerts the team can review) and the share of outages flagged |
| Reporting | The average of the share of defects found and the share found within two days |
| Regulatory change | The average of thread recall, the share of rows that are not duplicates, and the share not falsely overdue |
| Personal trading | Planted cases prevented ÷ 4 |

## Step 3: robustness

- **Weight draws.** The weights are drawn 2,000 times from a Dirichlet distribution centred on the stated weights
  (concentration 20), with a fixed seed. The share of draws each eligible option wins says how much the answer
  depends on the exact weights. Above about 80% is a robust call; near 50% is a close call that needs more evidence.
- **Break-even.** The factor by which the recommended option's five-year cost can grow and it still wins. A factor
  near 1 means any overrun flips the decision; "more than 10" means cost is not what decides it.

## Step 4: portfolios and the roadmap

The portfolio table compares the cheapest option in each area, the recommended options, and building wherever a
build option exists, on five-year cost and standards met.

The roadmap schedules the backlog week by week for several team sizes. Due dates come from the change radar.
Each week, a dated item jumps the queue once its slack falls to twelve weeks; otherwise work goes by value. An item
that could not meet its date even with as many engineers as it can use from the first day is reported as too late
for any team. More staff will not fix it; it needs a new date or an interim control.

## Changing the model

- **Replace an assumption.** Edit `strategy.toml`, run `icp bench strategy && icp report`, and read the new tables.
  The tests check that weights add up to 1 and every option has its evidence.
- **Add an option.** Add it to the decision in `strategy.toml` and give it evidence in `evidence.py`: a
  configuration run on the same tests, or the vendor's own results from the [playbook](vendor-evaluation-playbook.md).
- **Add a decision.** Add the area, its standard and its options, and write its effectiveness function from that
  product's benchmark.

## Limits

- The candidates are stand-ins. Where hybrid and build share one, their evidence is identical by construction, and
  only the assumptions separate them.
- A weighted sum lets strengths offset weaknesses. The control standard stops that for effectiveness, but not for
  the other criteria.
- One synthetic period per product. A real evaluation repeats on production replays.
- The roadmap has no holidays, dependencies or ramp-up time, and it assumes the effort estimates are right.
