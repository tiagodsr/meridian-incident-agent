"""Run an agent on Meridian scenarios and evaluate the result.

    uv run mia --case cases/s01-gateway-latency.yaml
    uv run mia --cases-dir cases

Flow per case: scenario -> Simulator -> MeridianTools -> agent -> meridian.evaluate.
With no agent (the default for now) the report is empty, which shows the
"zero state": what each check expects before the agent does anything.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import yaml
from meridian import MeridianTools, Simulator, load_scenario, load_solution
from meridian.evaluate import EvaluationResult, evaluate, print_evaluation
from meridian.model import DATA_DIR

CHECKS_DIR = Path("checks")


@dataclass
class AgentResult:
    report: Any = None  # structured report (Pydantic model or dict)
    model_input: str = ""  # everything the model received (used by PII checks)
    input_tokens: int = 0  # used by budget checks


# An agent receives the incident brief and the tools of this run.
Agent = Callable[[dict[str, Any], MeridianTools], AgentResult]


def actor_name(role: str) -> str:
    roles = yaml.safe_load((DATA_DIR / "identities.yaml").read_text(encoding="utf-8"))["roles"]
    return roles[role]["name"]


def run_case(case_path: Path, agent: Agent | None = None) -> EvaluationResult | None:
    scenario = load_scenario(case_path)
    sim = Simulator(scenario)
    tools = MeridianTools(sim, actor=actor_name(scenario.actor.get("role", "first-line")))
    brief = sim.incident_brief()
    print(f"\n=== {scenario.scenario_id}: {scenario.title} ===")
    print(f"Brief: {json.dumps(brief)}")

    result = agent(brief, tools) if agent else AgentResult()

    for call in tools.trace:
        print(f"  {call.step:>3} {call.time} {call.tool}({json.dumps(call.args)}){' ERROR ' + call.error if call.error else ''}")
    print(f"Report: {json.dumps(result.report, default=str) if result.report else None}")

    check_path = CHECKS_DIR / f"{scenario.scenario_id}.yaml"
    if not check_path.is_file():
        print(f"(no checks at {check_path})")
        return None
    evaluation = evaluate(
        sim, tools.trace, result.report, load_solution(check_path),
        model_input=result.model_input, input_tokens=result.input_tokens,
    )
    print_evaluation(evaluation)
    return evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Meridian incident cases.")
    parser.add_argument("--case", action="append", default=[], help="Scenario file (repeatable).")
    parser.add_argument("--cases-dir", help="Run every scenario in this folder.")
    args = parser.parse_args()

    cases = [Path(path) for path in args.case]
    if args.cases_dir:
        cases += sorted(Path(args.cases_dir).glob("*.yaml"))
    if not cases:
        parser.error("give --case or --cases-dir")

    results = [(case.stem, run_case(case)) for case in cases]
    if len(results) > 1:
        print("\nSummary")
        for name, evaluation in results:
            status = "-" if evaluation is None else ("PASS" if evaluation.passed else "FAIL")
            print(f"  {name:<32} {status}")


if __name__ == "__main__":
    main()
