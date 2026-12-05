"""Orchestration topology.

    START → guard_input ─blocked→ END
                 │
               recall → planner ──Send×N──▶ worker (parallel specialists) ──▶ critic
                           ▲                                                   │
                           └──────────── replan ◀──── revise (≤ max_iterations) ┘
                                                                               │ pass
                                       synthesize ─(staged actions)→ review (interrupt: Apply/Discard)
                                            │                               │
                                            └──────────────→ remember ←─────┘ → END
"""
from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.graph import nodes
from app.graph.state import RunState


def build_graph(checkpointer: Any, store: Any):
    g = StateGraph(RunState)
    g.add_node("guard_input", nodes.guard_input)
    g.add_node("recall", nodes.recall)
    g.add_node("planner", nodes.planner)
    g.add_node("worker", nodes.worker)
    g.add_node("critic", nodes.critic)
    g.add_node("replan", nodes.replan)
    g.add_node("synthesize", nodes.synthesize)
    g.add_node("review", nodes.review)
    g.add_node("remember", nodes.remember)

    g.add_edge(START, "guard_input")
    g.add_conditional_edges("guard_input", nodes.after_guard, {"end": END, "recall": "recall"})
    g.add_edge("recall", "planner")
    g.add_conditional_edges("planner", nodes.fan_out, ["worker"])
    g.add_edge("worker", "critic")
    g.add_conditional_edges("critic", nodes.after_critic, {"synthesize": "synthesize", "replan": "replan"})
    g.add_edge("replan", "planner")
    g.add_conditional_edges("synthesize", nodes.after_synthesize, {"review": "review", "remember": "remember"})
    g.add_edge("review", "remember")
    g.add_edge("remember", END)
    return g.compile(checkpointer=checkpointer, store=store, name="switchyard")


TOPOLOGY = {
    "nodes": ["guard_input", "recall", "planner", "researcher", "analyst", "strategist", "critic", "synthesize", "review", "remember"],
    "edges": [["guard_input", "recall"], ["recall", "planner"], ["planner", "researcher"], ["planner", "analyst"],
              ["planner", "strategist"], ["researcher", "critic"], ["analyst", "critic"], ["strategist", "critic"],
              ["critic", "planner"], ["critic", "synthesize"], ["synthesize", "review"], ["synthesize", "remember"],
              ["review", "remember"]],
}
