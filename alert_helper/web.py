"""The website. The page asks for one alert at a time and gets each step as it finishes.

The page itself decides how many alerts to send at once. Keeping every request to a single
alert means each one is short, which suits hosting such as Vercel.
"""

import json
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from alert_helper import config, links, policy, reviews, runner
from alert_helper.adapters import UploadError, check_size, parse_alerts
from alert_helper.schemas import RawAlert

STATIC = Path(__file__).parent / "static"
PRIVATE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}

app = FastAPI(title="alert-helper", docs_url=None, redoc_url=None, openapi_url=None)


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


@app.get("/api/review/{token}")
def review_data(token: str, response: Response):
    response.headers.update(PRIVATE)
    review_id = links.read_token(token)
    if not review_id:
        raise HTTPException(403, "This link has expired or is not valid.")
    review = reviews.load(review_id)
    if not review:
        raise HTTPException(404, "This alert was not found.")
    return review


@app.get("/sample.csv")
def sample():
    return FileResponse(config.SAMPLE_CSV, media_type="text/csv", filename="sample_alerts.csv")


@app.get("/api/info")
def info():
    """What the page needs to explain the judge: policy, settings and the latest evaluation."""
    evaluation = None
    if config.EVALUATION_FILE.exists():
        evaluation = json.loads(config.EVALUATION_FILE.read_text(encoding="utf-8"))
    return {
        "policy": policy.text(),
        "trust": config.AUTONOMY_LEVEL,
        "parallel": config.PARALLEL_ALERTS,
        "agent_model": config.AGENT_MODEL,
        "judge_model": config.JUDGE_MODEL,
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
