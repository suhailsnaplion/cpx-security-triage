"""Saves alerts that need a human, with the chat and everything that happens on the review page.

With Supabase set up, this uses its tables. Without it, one local file per alert.
"""

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from alert_helper import config, database, policy
from alert_helper.schemas import RawAlert


def save(run_id: str, raw: RawAlert, steps: list[dict]) -> dict:
    outputs = {step["step"]: step["output"] for step in steps}  # the latest of each
    analysis, final = outputs.get("analyst"), outputs["finish"]
    title = "Alert that could not be analysed"
    if analysis:
        title = policy.rule_title(analysis["policy_rule"])
    review = {
        "id": str(uuid4()),
        "run_id": run_id,
        "alert_id": raw.id,
        "title": title,
        "severity": analysis["severity"] if analysis else "unknown",
        "raw": raw.model_dump(),
    }
    decision = {"action": final["action"], "status": final["status"], "steps": steps}
    if config.USE_SUPABASE:
        database.insert("alerts", review)
        database.insert("decisions", {"alert_ref": review["id"], **decision})
    else:
        write_local({**review, "decision": decision, "events": [], "messages": []})
    return review


def load(review_id: str) -> dict | None:
    review_id = str(UUID(review_id))
    if not config.USE_SUPABASE:
        path = local_path(review_id)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    found = database.select("alerts", id=f"eq.{review_id}")
    if not found:
        return None
    ref = {"alert_ref": f"eq.{review_id}", "order": "id"}
    return {
        **found[0],
        "decision": database.select("decisions", **ref)[-1],
        "events": database.select("review_events", **ref),
        "messages": database.select("chat_messages", **ref),
    }


def add_event(review_id: str, event: str):
    add_to("events", "review_events", review_id, {"event": event})


def add_message(review_id: str, role: str, content: str):
    add_to("messages", "chat_messages", review_id, {"role": role, "content": content})


def add_to(name: str, table: str, review_id: str, entry: dict):
    if config.USE_SUPABASE:
        database.insert(table, {"alert_ref": review_id, **entry})
        return
    review = load(review_id)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    review[name].append({**entry, "created_at": now})
    write_local(review)


def local_path(review_id: str):
    return config.STORAGE_DIR / "reviews" / f"{review_id}.json"


def write_local(review: dict):
    path = local_path(review["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(review), encoding="utf-8")
