"""The typed "forms" the agents fill in and pass to each other."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["high", "medium", "low", "harmless"]
Action = Literal["escalate", "suppress", "ignore", "prepare_fix"]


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
    """Actor output: what was done. Every action is simulated."""

    action: Action
    status: Literal["done automatically", "waiting for human"]
    explanation: str
    next_step: str = ""
    suggested_fix: str = ""
