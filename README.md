# Agentic Inventory Cash Release

**Business question** · How much cash can we release from inventory without compromising service levels?

Using synthetic purchase and demand data, the project finds **$2,941.00 in avoidable purchase payments** in the base case and **$1,665.50** with protection-window demand up 15%. Both solutions maintain the modeled baseline unit fill rate for every SKU-site and block cancellations where the baseline misses its target. If the uplift is plausible, take the smaller plan into buyer review.

| SKU / site | Base cut | Base net USD | +15% demand cut | +15% net USD |
| --- | ---: | ---: | ---: | ---: |
| FILTER-A / WAR | 48 | 2,136.00 | 31 | 1,379.50 |
| TUBING-B / WAR | 15 | 420.00 | 0 | 0.00 |
| PACK-C / LON | 35 | 385.00 | 26 | 286.00 |
| **Total** | **98** | **2,941.00** | **57** | **1,665.50** |

All three original cuts need re-sizing under stress. FILTER-A is the first buyer review by net cash. SENSOR-E is below its 99% target at current stock and needs a service recovery review. CRITICAL-D is policy protected. See the [complete audit output](examples/demo-result.json).

## Run the case

Use Python 3.11 or newer. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m inventory_agent.cli --json audit.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The default run uses no model or API key. To enable the Pydantic AI briefing, set `OPENAI_API_KEY` in the session using your credential manager, then run:

```powershell
.\.venv\Scripts\python.exe -m inventory_agent.cli --model openai:gpt-5-mini
```

Use `--data path/to/input.json` for another dataset and `--stress-bps 2000` for +20% demand. The JSON export includes both scenarios, integer cash amounts, the service numerators and denominators, and the base recommendations that need revision under stress.

## How the calculation works

For each SKU-site, use comparable demand samples over one protection window (lead time plus review period for a periodic replenishment policy). Each sample represents an alternative realization of that same window. Available supply is modeled as a single quantity for the window. Unit fill rate is the total number of units served across samples divided by total sampled demand:

```text
units served with S units = sum(min(S, demand in sample))
unit fill rate            = units served / total sampled demand
required units served     = max(baseline units served, ceil(target × total sampled demand))
net avoided payments      = canceled units × (purchase price − cancellation fee)
```

The engine finds the smallest integer stock quantity that meets the service requirement and the policy floor, within the units removable from unpaid cancellable orders. Served units increase monotonically with stock, so binary search finds the smallest feasible quantity. A positive contribution per canceled unit means that quantity also maximizes cash for the row. The portfolio sum is optimal under the independent SKU-site assumptions and linear unit fees in this demo.

Preserving baseline fill **exactly** is deliberately conservative. An extra shortage in even one observed sample breaks this rule, so the worst observed window can determine the stock floor. Under stress the engine rounds each inflated demand sample up to a whole unit, recalculates baseline service at the same planned stock, and solves again. A stress-sensitive flag means the original plan retains less stock than required to meet the stressed baseline and target, or the stressed baseline already misses target.

### Worked example

FILTER-A starts with 160 units and can cancel up to 50. Its maximum sampled demand is 112 and baseline fill is 100%. Canceling 48 units leaves 112 and still fills every sample. Gross avoided payment is 48 × $46 = $2,208. Cancellation fees are 48 × $1.50 = $72. Net cash avoided is **$2,136**. With the uplift, the largest sample rises to 129 units and the cut drops to 31.

## Where the agent adds value

The CLI computes the base and stress cases and exposes them through two read-only Pydantic AI tools. The model calls both tools and returns a structured briefing with a first SKU-site to review, stress-sensitive SKU-sites and buyer checks. An output validator rejects a briefing that skips either tool or cites incorrect decision keys. The CLI renders all financial and service values directly from the engine. A model-enabled run sends the scenario outputs to the model provider. [Pydantic AI structured output documentation](https://ai.pydantic.dev/output/)

## Input data contract

| Field | Meaning |
| --- | --- |
| `currency` | One three-letter currency code per dataset. Amounts use two decimal places. |
| `sku`, `site` | Unique pair of uppercase identifiers. |
| `unit_cost_cents` | Avoidable invoice price per canceled unit, in cents. |
| `cancel_fee_cents` | Incremental fee per canceled unit, in cents. |
| `planned_units` | Usable stock available for the modeled window, including the inbound units eligible for cancellation. |
| `cancellable_unpaid_units` | Subset of planned supply eligible for quantity reduction before payment. |
| `minimum_units` | Minimum quantity that must remain for planning policy. |
| `target_fill_bps` | Unit fill target in basis points. For example, 9900 means 99%. |
| `protected` | Blocks any cancellation for the SKU-site. |
| `demand_samples` | Nonnegative demand totals across comparable protection windows. Use true demand where recorded shipments are censored by stockouts. |

## From model result to purchase decision

The headline is prospective **cash outflow avoided** when an unpaid purchase is successfully canceled. The cash timing follows the supplier's original payment due date and the separate fee schedule. Reconcile both with Finance. Inventory already paid for requires a different cash mechanism, such as a supplier return with a refund.

Verify PO-line cancelability, price and fee, carton or order multiples, and the dates at which retained receipts are usable. The single-window model assumes supply is available when needed and treats each SKU-site independently. Before using it operationally, backtest on unseen windows, validate targets by service tier, and test correlated demand and receipt delays. Unit fill rate measures volume served. Use order-level and time-phased data if the business commitment is OTIF. The demo gives no statistical guarantee of future service. All data are synthetic.

## Repository layout

| Path | Purpose |
| --- | --- |
| [inventory_agent/engine.py](inventory_agent/engine.py) | Pydantic input validation, stock search and auditable results |
| [inventory_agent/agent.py](inventory_agent/agent.py) | Pydantic AI tools and structured briefing |
| [inventory_agent/cli.py](inventory_agent/cli.py) | Offline and agent-enabled CLI and JSON export |
| [data/demo.json](data/demo.json) | Synthetic inventory experiment |
| [tests/](tests) | Scenario, optimization and agent workflow checks |

