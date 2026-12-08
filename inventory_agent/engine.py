"""Calculate cash and service guardrails with integer arithmetic."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

BPS = 10_000


class StockPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]*$")
    site: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]*$")
    unit_cost_cents: int = Field(strict=True, gt=0)
    cancel_fee_cents: int = Field(strict=True, ge=0)
    planned_units: int = Field(strict=True, ge=0)
    cancellable_unpaid_units: int = Field(strict=True, ge=0)
    minimum_units: int = Field(strict=True, ge=0)
    target_fill_bps: int = Field(strict=True, ge=0, le=BPS)
    protected: bool
    demand_samples: list[int] = Field(min_length=1)

    @model_validator(mode="after")
    def check_position(self) -> "StockPosition":
        if self.cancellable_unpaid_units > self.planned_units:
            raise ValueError("cancellable units cannot exceed planned units")
        if min(self.demand_samples) < 0:
            raise ValueError("demand samples must be nonnegative")
        return self


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    positions: list[StockPosition] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_positions(self) -> "Dataset":
        if len({(row.sku, row.site) for row in self.positions}) != len(self.positions):
            raise ValueError("each SKU-site must be unique")
        return self


class Decision(BaseModel):
    sku: str
    site: str
    status: str
    planned_units: int
    retained_units: int
    cancel_units: int
    total_demand: int
    baseline_filled: int
    proposed_filled: int
    target_fill_bps: int
    gross_cash_cents: int
    fees_cents: int
    net_cash_cents: int

    @property
    def key(self) -> str:
        return f"{self.sku}/{self.site}"


class Portfolio(BaseModel):
    currency: str
    demand_uplift_bps: int
    decisions: list[Decision]
    net_cash_cents: int


def money(cents: int) -> str:
    return f"{Decimal(cents) / 100:,.2f}"


def fill_label(filled: int, demand: int) -> str:
    return f"{Decimal(filled) / demand:.2%}" if demand else "n/a"


def evaluate(row: StockPosition, uplift_bps: int) -> Decision:
    demand = [(units * (BPS + uplift_bps) + BPS - 1) // BPS
              for units in row.demand_samples]
    total_demand = sum(demand)

    def filled(stock: int) -> int:
        return sum(min(stock, units) for units in demand)

    baseline = filled(row.planned_units)
    required = max(baseline, (total_demand * row.target_fill_bps + BPS - 1) // BPS)
    retained = row.planned_units
    if row.protected:
        status = "protected"
    elif baseline < required or retained < row.minimum_units:
        status = "baseline_gap"
    elif not total_demand:
        status = "no_demand_evidence"
    elif row.cancel_fee_cents >= row.unit_cost_cents:
        status = "nonpositive_cash"
    else:
        low = max(row.minimum_units, retained - row.cancellable_unpaid_units)
        high = retained
        while low < high:
            mid = (low + high) // 2
            if filled(mid) >= required:
                high = mid
            else:
                low = mid + 1
        retained = low
        status = "cancel" if retained < row.planned_units else "no_headroom"

    units = row.planned_units - retained
    gross = units * row.unit_cost_cents
    fees = units * row.cancel_fee_cents
    return Decision(
        sku=row.sku, site=row.site, status=status,
        planned_units=row.planned_units, retained_units=retained, cancel_units=units,
        total_demand=total_demand, baseline_filled=baseline,
        proposed_filled=filled(retained), target_fill_bps=row.target_fill_bps,
        gross_cash_cents=gross, fees_cents=fees, net_cash_cents=gross - fees,
    )


def analyze(data: Dataset, uplift_bps: int = 0) -> Portfolio:
    if not 0 <= uplift_bps <= BPS:
        raise ValueError("demand uplift must be between 0 and 10,000 basis points")
    decisions = sorted(
        (evaluate(row, uplift_bps) for row in data.positions),
        key=lambda decision: (-decision.net_cash_cents, decision.key),
    )
    return Portfolio(
        currency=data.currency, demand_uplift_bps=uplift_bps, decisions=decisions,
        net_cash_cents=sum(row.net_cash_cents for row in decisions),
    )


def stress_violations(base: Portfolio, stress: Portfolio) -> list[str]:
    """Check the original proposal using the solved stress scenario's feasible floor."""
    stressed = {row.key: row for row in stress.decisions}
    return [
        row.key for row in base.decisions
        if row.cancel_units and row.retained_units < stressed[row.key].retained_units
    ]

