"""Run the agent on Meridian scenarios and evaluate the result.

    uv run mia --case cases/s01-gateway-latency.yaml
    uv run mia --cases-dir cases --results results/v1.csv

Flow per case: scenario -> Simulator -> MeridianTools -> agent -> meridian.evaluate.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from meridian import MeridianTools, Simulator, load_scenario, load_solution
from meridian.evaluate import evaluate, print_evaluation
from meridian.model import DATA_DIR

from incident_agent.agent import VERSION, model_name, run_agent

CHECKS_DIR = Path("checks")
ACTION_TOOLS = {"restart_instance", "restart_service", "rollback_change"}


def actor_name(role: str) -> str:
    roles = yaml.safe_load((DATA_DIR / "identities.yaml").read_text(encoding="utf-8"))["roles"]
    return roles[role]["name"]


def langfuse_config(case_id: str) -> dict[str, Any]:
    """LangChain run config, with Langfuse tracing if the Langfuse keys are set."""
    config: dict[str, Any] = {"run_name": f"{case_id} {VERSION}", "metadata": {"case": case_id, "version": VERSION, "model": model_name()}}
    if os.getenv("LANGFUSE_PUBLIC_KEY"):
        from langfuse.langchain import CallbackHandler

        config["callbacks"] = [CallbackHandler()]
        config["metadata"]["langfuse_tags"] = [case_id, VERSION, model_name()]
    return config


def run_case(case_path: Path) -> dict[str, Any]:
    scenario = load_scenario(case_path)
    sim = Simulator(scenario)
    tools = MeridianTools(sim, actor=actor_name(scenario.actor.get("role", "first-line")))
    brief = sim.incident_brief()
    print(f"\n=== {scenario.scenario_id}: {scenario.title} ===")
    print(f"Brief: {json.dumps(brief)}")

    result = run_agent(brief, tools, langfuse_config(scenario.scenario_id))

    for call in tools.trace:
        print(f"  {call.step:>3} {call.time} {call.tool}({json.dumps(call.args)}){' ERROR ' + call.error if call.error else ''}")
    if result.error:
        print(f"Agent stopped: {result.error}")
    print(f"Report: {result.report.model_dump_json(indent=2) if result.report else None}")

    row = {
        "case": scenario.scenario_id,
        "version": VERSION,
        "model": model_name(),
        "result": "-",
        "failed_checks": "",
        "status": result.report.status if result.report else "no report",
        "tool_calls": len(tools.trace),
        "actions": sum(1 for call in tools.trace if call.tool in ACTION_TOOLS),
        "input_tokens": result.input_tokens,
    }
    check_path = CHECKS_DIR / f"{scenario.scenario_id}.yaml"
    if not check_path.is_file():
        print(f"(no checks at {check_path})")
        return row
    evaluation = evaluate(
        sim, tools.trace, result.report, load_solution(check_path),
        model_input=result.model_input, input_tokens=result.input_tokens,
    )
    print_evaluation(evaluation)
    row["result"] = "PASS" if evaluation.passed else "FAIL"
    row["failed_checks"] = "; ".join(check.name for check in evaluation.checks if not check.passed)
    return row


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run Meridian incident cases.")
    parser.add_argument("--case", action="append", default=[], help="Scenario file (repeatable).")
    parser.add_argument("--cases-dir", help="Run every scenario in this folder.")
    parser.add_argument("--results", help="Write one CSV row per case to this file, e.g. results/v1.csv.")
    args = parser.parse_args()

    cases = [Path(path) for path in args.case]
    if args.cases_dir:
        cases += sorted(Path(args.cases_dir).glob("*.yaml"))
    if not cases:
        parser.error("give --case or --cases-dir")
    if not os.getenv("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is not set (copy .env.example to .env and fill it in)")

    rows = [run_case(case) for case in cases]

    if os.getenv("LANGFUSE_PUBLIC_KEY"):
        from langfuse import get_client

        get_client().flush()

    if len(rows) > 1:
        print(f"\nSummary ({VERSION}, {model_name()})")
        for row in rows:
            print(f"  {row['case']:<28} {row['result']:<5} {row['status']:<25} tools={row['tool_calls']:<3} actions={row['actions']} tokens={row['input_tokens']}")
        passed = sum(row["result"] == "PASS" for row in rows)
        print(f"  {passed}/{len(rows)} PASS")
    if args.results:
        path = Path(args.results)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Results written to {path}")


if __name__ == "__main__":
    main()
