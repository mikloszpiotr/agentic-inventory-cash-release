import importlib.util
from pathlib import Path
import unittest


@unittest.skipUnless(importlib.util.find_spec("pydantic_ai"), "Pydantic AI dependency is unavailable")
class AgentTests(unittest.TestCase):
    def test_runs_both_tools_and_returns_grounded_briefing(self):
        from pydantic_ai.models.test import TestModel
        from inventory_agent.agent import Evidence, build_agent
        from inventory_agent.engine import Dataset, analyze

        data_path = Path(__file__).resolve().parents[1] / "data/demo.json"
        data = Dataset.model_validate_json(data_path.read_text(encoding="utf-8-sig"))
        evidence = Evidence(analyze(data), analyze(data, 1500))
        model = TestModel(call_tools="all", custom_output_args={
            "first_review": "FILTER-A/WAR",
            "stress_sensitive": ["FILTER-A/WAR", "TUBING-B/WAR", "PACK-C/LON"],
            "operational_checks": ["Confirm cancellation terms.", "Verify retained receipt dates."],
        })
        result = build_agent(model).run_sync("Review the opportunity.", deps=evidence)
        self.assertEqual(evidence.consulted, {"base", "stress"})
        self.assertEqual(result.output.first_review, "FILTER-A/WAR")

