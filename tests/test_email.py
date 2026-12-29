"""Tests for the email and its secure link. No email is sent."""


from fastapi.testclient import TestClient

from alert_helper import config, links, runner
from alert_helper.web import app
from tests.test_safety import ALERTS, analyst_says, fake_ai, judge_says  # noqa: F401

REVIEW_ID = "3f0e8a52-7a43-4a58-9d0e-0d0f5a3b1c11"


def test_good_link_works_and_changed_or_expired_links_do_not():
    token = links.make_token(REVIEW_ID)
    assert links.read_token(token) == REVIEW_ID
    review_id, expires, signature = token.split(".")
    later = f"{review_id}.{int(expires) + 9999}.{signature}"
    other = f"{REVIEW_ID.replace('3', '4')}.{expires}.{signature}"
    for bad in (later, other, token[:-2], "", "a.b.c", "é.1.é"):
        assert links.read_token(bad) is None
    assert links.read_token(links.make_token(REVIEW_ID, hours=-1)) is None


def run(fake, tmp_path, monkeypatch, alert_id, severity, action, **options):
    monkeypatch.setattr(config, "PROJECT_DIR", tmp_path)
    fake["AnalystDecision"] = [analyst_says(severity, action, "P4")]
    fake["JudgeDecision"] = [judge_says(True, severity)]
    events = list(runner.triage(ALERTS[alert_id], email=True, **options))
    return events[-1], list((tmp_path / "outbox").glob("*.html"))


def test_real_threat_writes_an_email_whose_link_opens_the_review(fake_ai, tmp_path, monkeypatch):  # noqa: F811
    last, outbox = run(fake_ai, tmp_path, monkeypatch, "A001", "high", "escalate")
    assert last["step"] == "review" and len(outbox) == 1
    assert last["output"]["link"] in outbox[0].read_text("utf-8")
    assert "A001" not in last["output"]["link"]
    path = last["output"]["link"].removeprefix(config.BASE_URL)
    site = TestClient(app)
    assert site.get(f"/api{path}").json()["alert_id"] == "A001"
    assert site.get(f"/api{path}x").status_code == 403


def test_low_risk_and_test_mode_send_nothing(fake_ai, tmp_path, monkeypatch):  # noqa: F811
    last, outbox = run(fake_ai, tmp_path, monkeypatch, "A003", "low", "suppress")
    assert last["step"] == "finish" and not outbox
    last, outbox = run(fake_ai, tmp_path, monkeypatch, "A001", "high", "escalate", plant_mistake=True)
    assert last["step"] == "finish" and not outbox


def test_alert_text_cannot_add_code_to_the_email(fake_ai, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setitem(ALERTS, "A001", ALERTS["A001"].model_copy(deep=True))
    ALERTS["A001"].payload["hostname"] = "<img src=x>"
    _, outbox = run(fake_ai, tmp_path, monkeypatch, "A001", "high", "escalate")
    assert "<img src=x" not in outbox[0].read_text("utf-8")
