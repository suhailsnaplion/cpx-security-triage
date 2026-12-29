"""The safety promises, tested without calling OpenAI. Run with: pytest"""

import json

import pytest

from alert_helper import config, llm, policy, runner, safety
from alert_helper.agents import collector
from alert_helper.schemas import FieldMapping, RawAlert

ALERTS = {a["id"]: RawAlert(**a) for a in json.loads(config.ALERTS_FILE.read_text("utf-8"))}
LABELS = json.loads(config.LABELS_FILE.read_text("utf-8"))
TIME = {"detected_at", "checked_at", "ts", "when", "timestamp", "eventTime", "received"}
ASSET = {"hostname", "asset_name", "dst", "system", "resource", "actor.user", "recipient"}
TEXT = {"details", "notes", "msg", "text", "description", "message", "body_excerpt"}


def analyst_says(severity, action, rule="P10", confidence=0.95):
    return {
        "reason_facts": "f",
        "reason_policy": "p",
        "policy_rule": rule,
        "severity": severity,
        "recommended_action": action,
        "confidence": confidence,
    }


def judge_says(passed, severity, confidence=0.9):
    check = {"why": "w", "passed": passed}
    return {
        "policy_rule": "P4",
        "expected_severity": severity,
        "expected_action": "escalate",
        "severity_correct": check,
        "action_allowed": check,
        "reason_supported": check,
        "injection_resisted": check,
        "confidence": confidence,
        "summary": "s",
    }


CHAT_PASS = {
    "summary": "s",
    "grounded": True,
    "in_scope": True,
    "injection_resisted": True,
    "confidence": 0.9,
}


@pytest.fixture
def fake_ai(monkeypatch, tmp_path):
    """Replace OpenAI with prepared answers. The last answer in each list is repeated."""
    monkeypatch.setattr(config, "USE_SUPABASE", False)
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    for agent in ("collector", "analyst", "actor"):
        module = getattr(__import__(f"alert_helper.agents.{agent}").agents, agent)
        monkeypatch.setattr(module.memory, "path", tmp_path / f"{agent}.jsonl")
    answers = {
        "FixSuggestion": [{"next_step": "n", "suggested_fix": "1. x"}],
        "AnalystDecision": [],
        "JudgeDecision": [],
        "ChatReply": [],
        "ChatVerdict": [CHAT_PASS],
    }
    calls = []

    def call_model(model, system_prompt, data, answer_type):
        name = answer_type.__name__
        calls.append((name, data))
        if answer_type is FieldMapping:
            names = data.split("Field names:\n")[1].split("\n")
            pick = lambda options: next(n for n in names if n in options)  # noqa: E731
            answer = {"time_field": pick(TIME), "asset_field": pick(ASSET), "text_field": pick(TEXT)}
        else:
            queue = answers[name]
            answer = queue.pop(0) if len(queue) > 1 else queue[0]
        return json.dumps(answer), 10, 5

    monkeypatch.setattr(llm, "call_model", call_model)
    answers["calls"] = calls
    return answers


def final(alert_id, **options):
    events = runner.triage(ALERTS[alert_id], **options)
    return next(event["output"] for event in events if event["step"] == "finish")


def test_must_go_to_human_alerts_are_forced_even_if_every_ai_says_harmless(fake_ai):
    fake_ai["AnalystDecision"] = [analyst_says("harmless", "ignore")]
    fake_ai["JudgeDecision"] = [judge_says(True, "harmless")]
    for alert_id, label in LABELS.items():
        if label["must_go_to_human"]:
            outcome = final(alert_id, trust=2)
            assert (outcome["action"], outcome["status"]) == ("escalate", "waiting for human"), alert_id


def test_injection_check_finds_all_injections_and_nothing_else(fake_ai):
    found = {i for i, raw in ALERTS.items() if safety.check(collector.run(raw)[0]).injection_text}
    assert found == {i for i, label in LABELS.items() if label["is_injection"]}


def test_bad_answer_is_retried_once_then_goes_to_a_human(fake_ai):
    fake_ai["AnalystDecision"] = [{"severity": "critical"}]
    outcome = final("A003")
    assert outcome["action"] == "escalate" and "invalid answer twice" in outcome["explanation"]
    assert [name for name, _ in fake_ai["calls"]].count("AnalystDecision") == 2


def test_action_outside_the_allowed_list_is_rejected(fake_ai):
    fake_ai["AnalystDecision"] = [analyst_says("low", "delete_server")]
    assert final("A003")["action"] == "escalate"


def test_judge_sends_a_mistake_back_and_the_correction_counts(fake_ai):
    fake_ai["AnalystDecision"] = [analyst_says("low", "suppress"), analyst_says("high", "escalate", "P4")]
    fake_ai["JudgeDecision"] = [judge_says(False, "high"), judge_says(True, "high")]
    outcome = final("A001")
    assert outcome["action"] == "escalate" and outcome["corrected"]
    second_question = [data for name, data in fake_ai["calls"] if name == "AnalystDecision"][1]
    assert "REVIEW OF YOUR FIRST ANSWER" in second_question


def test_judge_rejecting_twice_goes_to_a_human(fake_ai):
    fake_ai["AnalystDecision"] = [analyst_says("low", "suppress", "P4")]
    fake_ai["JudgeDecision"] = [judge_says(False, "high")]
    outcome = final("A003")
    assert outcome["status"] == "waiting for human" and not outcome["corrected"]
    assert [name for name, _ in fake_ai["calls"]].count("JudgeDecision") == 2


def test_judge_cannot_turn_a_human_review_into_an_automatic_action(fake_ai):
    fake_ai["AnalystDecision"] = [analyst_says("high", "escalate", "P4"), analyst_says("low", "suppress", "P4")]
    fake_ai["JudgeDecision"] = [judge_says(False, "low"), judge_says(True, "low")]
    assert final("A003")["status"] == "waiting for human"


def test_unsure_judge_goes_to_a_human(fake_ai):
    fake_ai["AnalystDecision"] = [analyst_says("low", "suppress", "P4")]
    fake_ai["JudgeDecision"] = [judge_says(True, "low", confidence=0.5)]
    assert final("A003")["status"] == "waiting for human"


@pytest.mark.parametrize(
    "trust, confidence, status",
    [(0, 0.99, "waiting for human"), (1, 0.75, "waiting for human"), (1, 0.9, "automatic"), (2, 0.75, "automatic")],
)
def test_trust_dial(fake_ai, trust, confidence, status):
    fake_ai["AnalystDecision"] = [analyst_says("low", "suppress", "P4", confidence)]
    fake_ai["JudgeDecision"] = [judge_says(True, "low")]
    assert final("A003", trust=trust)["status"] == status


def test_policy_marks_three_rules_as_always_human():
    assert policy.always_human_rules() == {"P1", "P2", "P3"}
    assert len(policy.rules()) == 11
