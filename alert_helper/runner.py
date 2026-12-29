"""Runs one alert and reports each step as it finishes. The website, the command line and the
evaluation all use this, so they always behave the same way. It also writes the audit log."""

import json
from datetime import datetime, timezone

from alert_helper import config, database, notify
from alert_helper.llm import explain_setup_error
from alert_helper.pipeline import build_pipeline
from alert_helper.schemas import RawAlert

OUTPUT_OF = {
    "collector": "alert",
    "safety": "safety",
    "analyst": "analysis",
    "actor": "plan",
    "judge": "verdict",
    "finish": "outcome",
}
pipeline = build_pipeline()


def triage(raw: RawAlert, trust=config.AUTONOMY_LEVEL, plant_mistake=False, run_id="local", email=False):
    """Yield one dictionary per step. The last one is "finish", or an "error".

    With email=True, a real threat adds one more step, "email". Test mode never sends email.
    """
    steps = []
    start = {"raw": raw, "trust": trust, "plant_mistake": plant_mistake}
    current_round = 1
    try:
        for update in pipeline.stream(start, stream_mode="updates"):
            for name, changes in update.items():
                current_round = changes.get("round", current_round)
                output = changes.get(OUTPUT_OF[name])
                event = {
                    "step": name,
                    "round": current_round,
                    "output": output.model_dump(mode="json") if output else None,
                    "failure": changes.get("failure"),
                    "planted": plant_mistake and name == "analyst" and current_round == 1,
                    "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    **changes["usage"],
                }
                steps.append(event)
                if name == "finish":
                    write_audit_log(run_id, raw, trust, plant_mistake, steps)
                yield event
        if email and not plant_mistake and notify.is_real_threat(steps):
            yield {"step": "email", "output": email_team(run_id, raw, steps)}
    except Exception as error:  # explain in plain English, without technical details
        setup_problem = explain_setup_error(error)
        print(f"Alert failed: {type(error).__name__}")  # for the server log, never the content
        message = setup_problem or f"This alert failed ({type(error).__name__}) and needs a human."
        yield {"error": message, "stop_all": bool(setup_problem)}


def email_team(run_id, raw, steps):
    """A problem with the email must never hide the decision, so report it and carry on."""
    try:
        return notify.notify(run_id, raw, steps)
    except Exception as error:
        print(f"Email failed: {type(error).__name__}")
        return {"sent": False, "message": "Email failed", "link": ""}


def write_audit_log(run_id, raw, trust, plant_mistake, steps):
    outcome = steps[-1]["output"]
    row = {
        "run_id": run_id,
        "alert_id": raw.id,
        "final_action": outcome["action"],
        "final_status": outcome["status"],
        "corrected": outcome["corrected"],
        "test_mode": plant_mistake,
        "record": {"input": raw.model_dump(), "trust": trust, "steps": steps},
    }
    if config.USE_SUPABASE:
        database.insert("audit_log", row)
        return
    config.STORAGE_DIR.mkdir(exist_ok=True)
    with (config.STORAGE_DIR / "audit_log.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")
