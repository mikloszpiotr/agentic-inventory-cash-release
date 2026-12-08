"""Ground the model's priorities in two read-only portfolio tools."""

from dataclasses import dataclass, field

from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry, RunContext

from .engine import Portfolio, stress_violations


@dataclass
class Evidence:
    base: Portfolio
    stress: Portfolio
    consulted: set[str] = field(default_factory=set)


class Briefing(BaseModel):
    first_review: str = Field(description="Exact SKU/site key for the highest cash opportunity, or NONE")
    stress_sensitive: list[str] = Field(description="Every SKU/site key whose base plan fails under stress")
    operational_checks: list[str] = Field(
        min_length=2, max_length=4,
        description="Short qualitative checks for the buyer. Do not include numbers or financial claims.",
    )


def build_agent(model):
    agent = Agent(
        model, deps_type=Evidence, output_type=Briefing, retries=2,
        instructions=(
            "You are a supply chain decision-support analyst. To answer, call both tools. "
            "Return the highest net-cash SKU/site for first review (or NONE). "
            "Identify all stress-sensitive base actions from the stress tool. "
            "Suggest qualitative buyer checks. The application reports all numbers "
            "directly from the calculations. Do not claim to execute any actions."
        ),
    )

    @agent.tool
    def get_base_case(ctx: RunContext[Evidence]) -> Portfolio:
        """Read the base case and the audited SKU-site recommendations."""
        ctx.deps.consulted.add("base")
        return ctx.deps.base

    @agent.tool
    def get_stress_case(ctx: RunContext[Evidence]) -> dict:
        """Read the stressed solution and which original cuts fail its guardrails."""
        ctx.deps.consulted.add("stress")
        return {
            "portfolio": ctx.deps.stress.model_dump(),
            "stress_sensitive": stress_violations(ctx.deps.base, ctx.deps.stress),
        }

    @agent.output_validator
    def validate_briefing(ctx: RunContext[Evidence], output: Briefing) -> Briefing:
        if ctx.deps.consulted != {"base", "stress"}:
            raise ModelRetry("Call both tools before preparing the briefing.")
        highest = next((row.key for row in ctx.deps.base.decisions if row.cancel_units), "NONE")
        expected = sorted(stress_violations(ctx.deps.base, ctx.deps.stress))
        if output.first_review != highest or sorted(output.stress_sensitive) != expected:
            raise ModelRetry("Use the highest cash row and the exact stress-sensitive keys from the tools.")
        return output

    return agent

