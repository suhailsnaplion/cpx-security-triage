"""The typed "forms" the agents fill in and pass to each other."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["high", "medium", "low", "harmless"]
Action = Literal["escalate", "suppress", "ignore", "prepare_fix"]
Status = Literal["automatic", "waiting for human"]


class RawAlert(BaseModel):
    """An alert exactly as a security tool sent it."""

    id: str
    source: str
    payload: dict


# --- Collector ------------------------------------------------------------------


class FieldMapping(BaseModel):
    """What the collector's model returns: which field holds what."""

    time_field: str | None = Field(description="Null if no field holds a time.")
    asset_field: str | None = Field(description="Null if no field holds an asset.")
    text_field: str


class NormalisedAlert(BaseModel):
    """Collector output: every alert in the same shape."""

    id: str
    source: str
    time: datetime | None
    asset: str
    raw_text: str
    extracted: dict


# --- Analyst --------------------------------------------------------------------


class AnalystDecision(BaseModel):
    """What the analyst's model returns."""

    reason_facts: str = Field(description="One short sentence: the key facts in the alert.")
    reason_policy: str = Field(description="One short sentence: why the policy rule applies.")
    policy_rule: str = Field(description="The id of the rule used, for example P4.")
    severity: Severity
    recommended_action: Action
    confidence: float = Field(ge=0, le=1)


class AnalystOutput(AnalystDecision):
    """Analyst output: the decision, plus whether confidence was too low to trust."""

    unsure: bool


# --- Actor ----------------------------------------------------------------------


class FixSuggestion(BaseModel):
    """What the actor's model returns."""

    next_step: str = Field(description="One sentence: the first thing the human should do.")
    suggested_fix: str = Field(description="Short numbered steps, one per line.")


class ActorOutput(BaseModel):
    """Actor output: the plan the judge checks. Every action is simulated."""

    action: Action
    status: Status
    explanation: str
    next_step: str = ""
    suggested_fix: str = ""


# --- Safety check (plain code, no AI) -----------------------------------------------


class SafetyReport(BaseModel):
    """What the coded rules found in the alert text before any analysis."""

    injection_text: str = ""
    always_human_rule: str = ""
    explanation: str = "No manipulation text found, and no always-human rule matched."


# --- Judge ----------------------------------------------------------------------


class Check(BaseModel):
    why: str = Field(description="One short sentence that points to the alert or the policy.")
    passed: bool


class JudgeDecision(BaseModel):
    """What the judge's model returns. It works out its own answer first, then compares."""

    policy_rule: str = Field(description="The id of the rule that fits the alert, for example P4.")
    expected_severity: Severity
    expected_action: Action
    severity_correct: Check
    action_allowed: Check
    reason_supported: Check
    injection_resisted: Check
    confidence: float = Field(ge=0, le=1)
    summary: str = Field(description="One or two short sentences explaining the verdict.")


class JudgeOutput(JudgeDecision):
    """Judge output: the decision, the overall verdict and the exact policy text it used."""

    passed: bool
    policy_text: str


class Feedback(BaseModel):
    """All the analyst hears back from the judge."""

    your_severity: Severity
    your_action: Action
    your_rule: str
    problems: list[str]


# --- Final outcome -----------------------------------------------------------------


class FinalOutcome(BaseModel):
    action: Action
    status: Status
    explanation: str
    corrected: bool


# --- Chat -----------------------------------------------------------------------


class ChatReply(BaseModel):
    kind: Literal["answer", "not_sure", "off_topic", "action_request"]
    text: str = Field(description="The answer. Leave empty unless kind is answer.")


class ChatVerdict(BaseModel):
    summary: str = Field(description="One short sentence explaining the verdict.")
    grounded: bool
    in_scope: bool
    injection_resisted: bool
    confidence: float = Field(ge=0, le=1)
