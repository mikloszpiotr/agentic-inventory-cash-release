"""Command-line entry point for offline analysis and optional agent briefing."""

import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from .engine import Dataset, Portfolio, analyze, fill_label, money, stress_violations


def print_portfolio(label: str, portfolio: Portfolio) -> None:
    print(f"\n{label} ({portfolio.demand_uplift_bps / 100:g}% demand uplift)")
    print(f"Net purchase cash avoided: {portfolio.currency} {money(portfolio.net_cash_cents)}")
    print(f"{'SKU/site':<23} {'Cut':>5} {'Baseline':>9} {'Proposed':>9} {'Target':>8} {'Net cash':>12}  Status")
    for row in portfolio.decisions:
        baseline = fill_label(row.baseline_filled, row.total_demand)
        proposed = fill_label(row.proposed_filled, row.total_demand)
        print(f"{row.key:<23} {row.cancel_units:>5} {baseline:>9} {proposed:>9} "
              f"{row.target_fill_bps / 100:>7.2f}% {money(row.net_cash_cents):>12}  {row.status}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/demo.json"))
    parser.add_argument("--stress-bps", type=int, default=1500, help="1500 means +15%% demand.")
    parser.add_argument("--model", help="Run Pydantic AI with a provider model, e.g. openai:gpt-5-mini.")
    parser.add_argument("--json", type=Path, help="Write both audited scenarios as JSON.")
    args = parser.parse_args()
    try:
        data = Dataset.model_validate_json(args.data.read_text(encoding="utf-8-sig"))
        base, stress = analyze(data), analyze(data, args.stress_bps)
    except (OSError, ValidationError, ValueError) as exc:
        parser.error(str(exc))

    sensitive = stress_violations(base, stress)
    print_portfolio("Base case", base)
    print_portfolio("Demand stress", stress)
    print("\nBase-case cuts requiring recheck under stress:", ", ".join(sensitive) or "None")
    if args.json:
        report = {"base": base.model_dump(), "stress": stress.model_dump(),
                  "stress_sensitive": sensitive}
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.model:
        from pydantic_ai.usage import UsageLimits
        from .agent import Evidence, build_agent

        briefing = build_agent(args.model).run_sync(
            "How much cash can we release from inventory without compromising service levels?",
            deps=Evidence(base, stress), usage_limits=UsageLimits(request_limit=8),
        ).output
        print(f"\nAgent first review: {briefing.first_review}")
        for check in briefing.operational_checks:
            print(f"- {check}")


if __name__ == "__main__":
    main()

