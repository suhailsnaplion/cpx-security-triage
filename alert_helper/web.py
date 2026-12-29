"""The website. The page asks for one alert at a time and gets each step as it finishes.

The page itself decides how many alerts to send at once. Keeping every request to a single
alert means each one is short, which suits hosting such as Vercel.
"""

import json
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from pydantic import BaseModel, Field

from alert_helper import chat, config, links, policy, reviews, runner
from alert_helper.adapters import UploadError, check_size, parse_alerts
from alert_helper.llm import explain_setup_error
from alert_helper.schemas import RawAlert

STATIC = Path(__file__).parent / "static"
PRIVATE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}

app = FastAPI(title="CPX Alert Triage", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/assets", StaticFiles(directory=STATIC))


class TriageRequest(BaseModel):
    alert: RawAlert
    trust: int = Field(default=config.AUTONOMY_LEVEL, ge=0, le=2)
    plant_mistake: bool = False
    email: bool = False
    run_id: str = Field(default="web", pattern=r"^[\w-]{1,40}$")


@app.get("/")
def page():
    return FileResponse(STATIC / "index.html")


@app.get("/review/{token}")
def review_page(token: str):
    """The page behind the link in the email. It loads its data from the address below."""
    return FileResponse(STATIC / "review.html", headers=PRIVATE)


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    check: bool = False  # ask the judge to check this answer, not just a sample


class HumanDecision(BaseModel):
    decision: Literal["approve_fix", "false_alarm", "escalate_further"]


HUMAN_DECISIONS = {
    "approve_fix": "Human approved the suggested fix (recorded only, no system was changed)",
    "false_alarm": "Human marked this as a false alarm",
    "escalate_further": "Human escalated this further",
}


def open_review(token: str) -> dict:
    """Check the link and load its alert. Used by every review address below."""
    review_id = links.read_token(token)
    if not review_id:
        raise HTTPException(403, "This link has expired or is not valid.")
    review = reviews.load(review_id)
    if not review:
        raise HTTPException(404, "This alert was not found.")
    return review


@app.get("/api/review/{token}")
def review_data(token: str, response: Response):
    response.headers.update(PRIVATE)
    return open_review(token)


@app.post("/api/review/{token}/chat")
def review_chat(token: str, question: Question):
    review = open_review(token)
    asked = sum(message["role"] == "user" for message in review["messages"])
    if asked >= config.CHAT_MAX_QUESTIONS:
        raise HTTPException(429, "This alert has reached its limit of chat questions.")
    try:
        return chat.reply(review, question.text, question.check)
    except OpenAIError as error:
        message = explain_setup_error(error) or "The chat is not available right now."
        raise HTTPException(503, message) from error


@app.post("/api/review/{token}/decision")
def review_decision(token: str, choice: HumanDecision):
    """Record what the human decided. Simulated: it only writes to the audit trail."""
    review = open_review(token)
    event = HUMAN_DECISIONS[choice.decision]
    reviews.add_event(review["id"], event)
    return {"event": event}


@app.get("/template.csv")
def template():
    return FileResponse(config.SAMPLE_CSV, media_type="text/csv", filename="cpx_alert_template.csv")


@app.get("/api/info")
def info():
    """What the page needs to explain the rules: policy, settings and the latest evaluation."""
    evaluation = None
    if config.EVALUATION_FILE.exists():
        evaluation = json.loads(config.EVALUATION_FILE.read_text(encoding="utf-8"))
        for name in ("agent_model", "judge_model"):
            evaluation.pop(name, None)  # not something visitors need to see
    return {
        "rules": policy.rules_for_display(),
        "policy_guide": policy.guide(),
        "trust": config.AUTONOMY_LEVEL,
        "parallel": config.PARALLEL_ALERTS,
        "analyst_threshold": config.CONFIDENCE_THRESHOLD,
        "auto_threshold": config.AUTO_HANDLE_CONFIDENCE,
        "judge_threshold": config.JUDGE_CONFIDENCE_THRESHOLD,
        "evaluation": evaluation,
    }


@app.post("/api/parse")
async def parse(request: Request, filename: str):
    """Read an uploaded file and return the alerts in it. No AI is used here."""
    content = b""
    async for chunk in request.stream():
        content += chunk
        if len(content) > config.MAX_UPLOAD_BYTES:
            break  # parse_alerts explains the limit
    try:
        alerts = parse_alerts(filename, content)
    except UploadError as error:
        raise HTTPException(400, str(error)) from error
    return {"alerts": alerts, "run_id": str(uuid4())}


@app.post("/api/triage")
def triage(request: TriageRequest):
    """Run one alert through all steps, sending one line of JSON as each step finishes."""
    try:
        check_size(request.alert)
    except UploadError as error:
        raise HTTPException(400, str(error)) from error
    if not config.AI_READY:
        needed = {
            "SUPABASE_URL": config.SUPABASE_URL,
            "SUPABASE_SECRET_KEY": config.SUPABASE_SECRET_KEY,
        }
        missing = " and ".join(name for name, value in needed.items() if not value)
        raise HTTPException(503, f"The AI connection is not set up yet. Missing: {missing}.")
    events = runner.triage(
        request.alert, request.trust, request.plant_mistake, request.run_id, request.email
    )
    lines = (json.dumps(event) + "\n" for event in events)
    return StreamingResponse(lines, media_type="application/x-ndjson")
