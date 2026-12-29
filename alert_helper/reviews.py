"""Saves alerts that need a human, and loads them again for the review page."""

import json
from uuid import UUID, uuid4

from alert_helper import config, database, policy
from alert_helper.schemas import RawAlert


def save(run_id: str, raw: RawAlert, steps: list[dict]) -> dict:
    outputs = {step["step"]: step["output"] for step in steps}  # the latest of each
    review = {
        "id": str(uuid4()),
        "run_id": run_id,
        "alert_id": raw.id,
        "title": policy.rule_title(outputs["analyst"]["policy_rule"]),
        "severity": outputs["analyst"]["severity"],
        "raw": raw.model_dump(),
    }
    final = outputs["finish"]
    decision = {"action": final["action"], "status": final["status"], "steps": steps}
    if config.USE_SUPABASE:
        database.insert("alerts", review)
        database.insert("decisions", {"alert_ref": review["id"], **decision})
    else:
        folder = config.STORAGE_DIR / "reviews"
        folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps({**review, "decision": decision, "events": []})
        (folder / f"{review['id']}.json").write_text(text, encoding="utf-8")
    return review


def add_event(review_id: str, event: str):
    if config.USE_SUPABASE:
        database.insert("review_events", {"alert_ref": review_id, "event": event})


def load(review_id: str) -> dict | None:
    review_id = str(UUID(review_id))
    if not config.USE_SUPABASE:
        path = config.STORAGE_DIR / "reviews" / f"{review_id}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    found = database.select("alerts", id=f"eq.{review_id}")
    if not found:
        return None
    ref = {"alert_ref": f"eq.{review_id}", "order": "id"}
    decision = database.select("decisions", **ref)[-1]
    return {**found[0], "decision": decision, "events": database.select("review_events", **ref)}
