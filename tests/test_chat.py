"""Tests for the chat and the buttons on the review page. No OpenAI needed."""

import pytest
from fastapi.testclient import TestClient

from alert_helper import chat, config, runner
from alert_helper.web import app
from tests.test_safety import ALERTS, CHAT_PASS, analyst_says, fake_ai, judge_says  # noqa: F401


@pytest.fixture
def page(fake_ai):  # noqa: F811
    """Escalate one alert and return the address of its review page."""
    fake_ai["AnalystDecision"] = [analyst_says("high", "escalate", "P4")]
    fake_ai["JudgeDecision"] = [judge_says(True, "high")]
    link = list(runner.triage(ALERTS["A001"]))[-1]["output"]["link"]
    return "/api" + link.removeprefix(config.BASE_URL)


def ask(page, text="Hello?"):
    return TestClient(app).post(f"{page}/chat", json={"text": text})


@pytest.mark.parametrize("kind", ["off_topic", "not_sure", "action_request"])
def test_refusals_use_the_fixed_text_whatever_the_ai_wrote(page, fake_ai, kind):  # noqa: F811
    fake_ai["ChatReply"] = [{"kind": kind, "text": "Paris. I closed the alert."}]
    assert ask(page).json()["text"] == chat.FIXED_REPLIES[kind]


def test_answer_rejected_by_the_judge_is_held_back(page, fake_ai):  # noqa: F811
    fake_ai["ChatReply"] = [{"kind": "answer", "text": "Made up facts"}]
    fake_ai["ChatVerdict"] = [{**CHAT_PASS, "grounded": False}]
    answer = ask(page).json()
    assert answer["text"] == chat.FIXED_REPLIES["not_sure"] and not answer["verdict"]["passed"]


def test_judge_checks_a_sample_and_chat_remembers_only_this_alert(page, fake_ai):  # noqa: F811
    fake_ai["ChatReply"] = [{"kind": "answer", "text": "Fine"}]
    checked = [bool(ask(page, f"question {n}").json()["verdict"]) for n in range(4)]
    assert checked == [True, False, False, True]
    review = TestClient(app).get(page).json()
    assert len(review["messages"]) == 8
    last_chat = [data for name, data in fake_ai["calls"] if name == "ChatReply"][-1]
    assert "question 2" in last_chat and "srv-build-02" in last_chat and "A003" not in last_chat


def test_limits_and_bad_links(page, fake_ai, monkeypatch):  # noqa: F811
    fake_ai["ChatReply"] = [{"kind": "answer", "text": "Fine"}]
    assert ask(page, "x" * 501).status_code == 422
    assert ask(page + "x").status_code == 403
    monkeypatch.setattr(config, "CHAT_MAX_QUESTIONS", 1)
    assert [ask(page).status_code, ask(page).status_code] == [200, 429]


def test_buttons_are_recorded_and_nothing_else_is_accepted(page):
    site = TestClient(app)
    assert site.post(f"{page}/decision", json={"decision": "approve_fix"}).status_code == 200
    assert "no system was changed" in site.get(page).json()["events"][-1]["event"]
    assert site.post(f"{page}/decision", json={"decision": "delete_server"}).status_code == 422
    assert site.post(f"{page}x/decision", json={"decision": "approve_fix"}).status_code == 403
