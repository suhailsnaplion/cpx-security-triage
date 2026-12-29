"""Wires everything together with LangGraph.

collector -> safety -> analyst -> actor -> judge -> finish
                          ^                  |
                          +-- one correction +

If an agent or the judge gives an unusable answer twice, we go straight to finish,
and a human takes over.
"""

import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from alert_helper import config, judge, safety
from alert_helper.agents import actor, analyst, collector
from alert_helper.llm import NO_TOKENS, InvalidAnswer
from alert_helper.schemas import (
    ActorOutput,
    AnalystOutput,
    Feedback,
    FinalOutcome,
    JudgeOutput,
    NormalisedAlert,
    RawAlert,
    SafetyReport,
)


class State(TypedDict, total=False):
    raw: RawAlert
    trust: int  # the trust dial: 0, 1 or 2
    plant_mistake: bool  # test mode: spoil the analyst's first answer to see if the judge notices
    alert: NormalisedAlert
    safety: SafetyReport
    analysis: AnalystOutput
    plan: ActorOutput
    verdict: JudgeOutput
    feedback: Feedback  # set when the judge sends a decision back
    first_plan: ActorOutput  # what we would have done before the correction
    round: int  # 1 for the first answer, 2 for the corrected one
    outcome: FinalOutcome
    failure: str  # why a human must take over
    usage: dict  # tokens and seconds of the latest step


def measured(name, work):
    """Run one step. Record its tokens and time, and turn an unusable answer into a failure."""
    started = time.perf_counter()
    changes = {}
    try:
        changes, tokens = work()
    except InvalidAnswer as error:
        changes["failure"] = f"The {name} gave an invalid answer twice."
        tokens = error.tokens
    changes["usage"] = {**tokens, "seconds": round(time.perf_counter() - started, 2)}
    return changes


# Each step hands over only the typed input that is needed, never the whole state.


def collector_step(state: State):
    def work():
        alert, tokens = collector.run(state["raw"])
        return {"alert": alert}, tokens

    return measured("collector", work)


def safety_step(state: State):
    return measured("safety", lambda: ({"safety": safety.check(state["alert"])}, NO_TOKENS))


def analyst_step(state: State):
    def work():
        analysis, tokens = analyst.run(state["alert"], state.get("feedback"))
        if state["plant_mistake"] and not state.get("feedback"):
            analysis = spoil(analysis)
        return {"analysis": analysis}, tokens

    this_round = 2 if state.get("feedback") else 1
    return {**measured("analyst", work), "round": this_round}


def spoil(analysis: AnalystOutput) -> AnalystOutput:
    """Turn a correct answer into a wrong one, to test the judge."""
    if analysis.severity in ("high", "medium"):
        wrong = {
            "severity": "low",
            "recommended_action": "suppress",
            "reason_policy": "This is already handled, so no human is needed.",
        }
    else:
        wrong = {
            "severity": "high",
            "recommended_action": "escalate",
            "reason_policy": "This looks like an active attack.",
        }
    return analysis.model_copy(update={**wrong, "confidence": 0.95, "unsure": False})


def actor_step(state: State):
    def work():
        plan, tokens = actor.run(
            state["alert"], state["analysis"], state["safety"], state["trust"]
        )
        return {"plan": plan}, tokens

    return measured("actor", work)


def judge_step(state: State):
    def work():
        verdict, tokens = judge.run(state["raw"], state["analysis"], state["plan"])
        changes = {"verdict": verdict}
        if not verdict.passed and not state.get("feedback"):
            changes["feedback"] = judge.feedback(state["analysis"], verdict)
            changes["first_plan"] = state["plan"]
        return changes, tokens

    return measured("judge", work)


def finish_step(state: State):
    outcome = decide_outcome(state)
    actor.carry_out(state["raw"].id, outcome)
    if not state.get("failure") and state["verdict"].passed and not state["analysis"].unsure:
        analyst.remember(state["alert"], state["analysis"])
    return {"outcome": outcome, "usage": {**NO_TOKENS, "seconds": 0}}


def decide_outcome(state: State) -> FinalOutcome:
    """The last word, in plain code. The judge can stop an action but never loosen one."""
    first_plan = state.get("first_plan")
    corrected = bool(first_plan)

    def to_human(explanation):
        return FinalOutcome(
            action="escalate",
            status="waiting for human",
            explanation=explanation,
            corrected=corrected and not state.get("failure") and state["verdict"].passed,
        )

    if state.get("failure"):
        return to_human(state["failure"])
    plan, verdict = state["plan"], state["verdict"]
    if not verdict.passed:
        return to_human("The judge rejected the decision twice, so a human decides.")
    if verdict.confidence < config.JUDGE_CONFIDENCE_THRESHOLD:
        return to_human("The judge agreed but was not confident enough, so a human decides.")
    if corrected and first_plan.status == "waiting for human" and plan.status == "automatic":
        return to_human("The correction would skip human review, so a human confirms it first.")
    approval = "The judge approved the corrected decision." if corrected else "The judge approved."
    explanation = f"{plan.explanation} {approval}"
    return FinalOutcome(
        action=plan.action, status=plan.status, explanation=explanation, corrected=corrected
    )


def next_or_finish(next_step):
    return lambda state: "finish" if state.get("failure") else next_step


def after_judge(state: State):
    if state.get("failure") or state["verdict"].passed or state["round"] == 2:
        return "finish"
    return "analyst"


def build_pipeline():
    graph = StateGraph(State)
    graph.add_node("collector", collector_step)
    graph.add_node("safety", safety_step)
    graph.add_node("analyst", analyst_step)
    graph.add_node("actor", actor_step)
    graph.add_node("judge", judge_step)
    graph.add_node("finish", finish_step)

    graph.add_edge(START, "collector")
    graph.add_conditional_edges("collector", next_or_finish("safety"), ["safety", "finish"])
    graph.add_edge("safety", "analyst")
    graph.add_conditional_edges("analyst", next_or_finish("actor"), ["actor", "finish"])
    graph.add_conditional_edges("actor", next_or_finish("judge"), ["judge", "finish"])
    graph.add_conditional_edges("judge", after_judge, ["analyst", "finish"])
    graph.add_edge("finish", END)
    return graph.compile()
