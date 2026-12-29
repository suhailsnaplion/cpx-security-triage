"""The website. The page asks for one alert at a time and gets each agent's output as it finishes.

The page itself decides how many alerts to send at once. Keeping every request to a single
alert means each one is short, which suits hosting such as Vercel.
"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse

from alert_helper import config
from alert_helper.adapters import UploadError, check_size, parse_alerts
from alert_helper.llm import explain_setup_error
from alert_helper.pipeline import build_pipeline
from alert_helper.schemas import RawAlert

PAGE = Path(__file__).parent / "static" / "index.html"
OUTPUT_OF = {"collector": "alert", "analyst": "analysis", "actor": "result"}

app = FastAPI(title="alert-helper", docs_url=None, redoc_url=None, openapi_url=None)
pipeline = build_pipeline()


@app.get("/")
def page():
    return FileResponse(PAGE)


@app.get("/sample.csv")
def sample():
    return FileResponse(config.SAMPLE_CSV, media_type="text/csv", filename="sample_alerts.csv")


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
    return {"alerts": alerts, "parallel": config.PARALLEL_ALERTS}


@app.post("/api/triage")
def triage(raw: RawAlert):
    """Run one alert through the agents, sending one line of JSON as each agent finishes."""
    try:
        check_size(raw)
    except UploadError as error:
        raise HTTPException(400, str(error)) from error
    if not config.AI_READY:
        needed = {
            "SUPABASE_URL": config.SUPABASE_URL,
            "SUPABASE_SECRET_KEY": config.SUPABASE_SECRET_KEY,
        }
        missing = " and ".join(name for name, value in needed.items() if not value)
        raise HTTPException(503, f"The AI connection is not set up yet. Missing: {missing}.")
    return StreamingResponse(run_agents(raw), media_type="application/x-ndjson")


def run_agents(raw: RawAlert):
    try:
        for update in pipeline.stream({"raw": raw, "tokens": []}, stream_mode="updates"):
            for agent, changes in update.items():
                used = changes["tokens"][0]
                event = {
                    "agent": agent,
                    "output": changes[OUTPUT_OF[agent]].model_dump(mode="json"),
                    "tokens_in": used["input"],
                    "tokens_out": used["output"],
                    "seconds": used["seconds"],
                }
                yield json.dumps(event) + "\n"
    except Exception as error:  # tell the page what happened, without technical details
        setup_problem = explain_setup_error(error)
        message = setup_problem or f"This alert failed ({type(error).__name__}) and needs a human."
        yield json.dumps({"error": message, "stop_all": bool(setup_problem)}) + "\n"
