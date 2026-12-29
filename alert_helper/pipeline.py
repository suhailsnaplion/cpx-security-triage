"""Wires the three agents together with LangGraph: collector -> analyst -> actor."""

import time
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from alert_helper.agents import actor, analyst, collector
from alert_helper.schemas import ActorOutput, AnalystOutput, NormalisedAlert, RawAlert


class State(TypedDict, total=False):
    raw: RawAlert
    alert: NormalisedAlert
    analysis: AnalystOutput
    result: ActorOutput
    tokens: Annotated[list[dict], add]  # each agent adds one entry


# Each step hands its agent only the typed input it needs, never the whole state.


def usage(agent, tokens, started):
    return [{"agent": agent, **tokens, "seconds": round(time.perf_counter() - started, 2)}]


def collector_step(state: State):
    started = time.perf_counter()
    alert, tokens = collector.run(state["raw"])
    return {"alert": alert, "tokens": usage("collector", tokens, started)}


def analyst_step(state: State):
    started = time.perf_counter()
    analysis, tokens = analyst.run(state["alert"])
    return {"analysis": analysis, "tokens": usage("analyst", tokens, started)}


def actor_step(state: State):
    started = time.perf_counter()
    result, tokens = actor.run(state["alert"], state["analysis"])
    return {"result": result, "tokens": usage("actor", tokens, started)}


def build_pipeline():
    graph = StateGraph(State)
    graph.add_node("collector", collector_step)
    graph.add_node("analyst", analyst_step)
    graph.add_node("actor", actor_step)
    graph.add_edge(START, "collector")
    graph.add_edge("collector", "analyst")
    graph.add_edge("analyst", "actor")
    graph.add_edge("actor", END)
    return graph.compile()
