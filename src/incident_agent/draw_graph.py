"""Draw the agent graph as LangGraph sees it (docs/graph.png and docs/graph.mmd).

    uv run python -m incident_agent.draw_graph

No model is called: the graph is only built and drawn. The PNG is rendered by
LangGraph's default method (the mermaid.ink service), from the graph structure only.
"""

from __future__ import annotations

import os
from pathlib import Path

from meridian import MeridianTools, Simulator, load_scenario

from incident_agent.agent import build_graph

OUT = Path("docs")


def main() -> None:
    os.environ.setdefault("OPENAI_API_KEY", "not-needed-to-draw")
    sim = Simulator(load_scenario("cases/s01-gateway-latency.yaml"))
    graph = build_graph(MeridianTools(sim), sim.incident_brief(), "first-line", None, []).get_graph()
    OUT.mkdir(exist_ok=True)
    (OUT / "graph.mmd").write_text(graph.draw_mermaid(), encoding="utf-8")
    (OUT / "graph.png").write_bytes(graph.draw_mermaid_png())
    print(f"Wrote {OUT / 'graph.png'} and {OUT / 'graph.mmd'}")


if __name__ == "__main__":
    main()
