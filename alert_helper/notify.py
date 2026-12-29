"""Emails the security team when a serious alert is escalated.

The email goes through the Supabase function send-alert-email, which holds the Resend key and
the recipient. If email is not set up, the email is written to the outbox folder instead.
"""

from html import escape

import httpx

from alert_helper import config, links, reviews
from alert_helper.schemas import RawAlert

MESSAGES = {
    "sent": "Email sent",
    "not_set_up": "Email is not set up yet",
    "daily_limit": "Daily email limit reached",
    "wrong_supabase_key": "Email failed: check the server settings",
    "wrong_resend_key": "Email failed: the email service rejected the key",
    "resend_refused": "Email failed: check the recipient address",
}


def is_real_threat(steps: list[dict]) -> bool:
    outputs = {step["step"]: step["output"] for step in steps}
    severity = (outputs.get("analyst") or {}).get("severity")
    return severity == "high" and outputs["finish"]["action"] == "escalate"


def open_review(run_id: str, raw: RawAlert, steps: list[dict], email: bool) -> dict:
    """Save an alert that needs a human and make its review link. Email it if asked to."""
    review = reviews.save(run_id, raw, steps)
    link = f"{config.BASE_URL}/review/{links.make_token(review['id'])}"
    if not email or not is_real_threat(steps):
        return {"link": link, "sent": False, "message": ""}
    code = send(review, build_html(review, steps, link))
    message = MESSAGES.get(code, "Email failed")
    reviews.add_event(review["id"], message)
    return {"link": link, "sent": code == "sent", "message": message}


def send(review: dict, html: str) -> str:
    # No details in the subject line: it can show up on a locked phone.
    subject = "CPX security alert: your review is needed"
    if not config.USE_SUPABASE:
        folder = config.PROJECT_DIR / "outbox"
        folder.mkdir(exist_ok=True)
        (folder / f"{review['id']}.html").write_text(html, encoding="utf-8")
        return "not_set_up"
    try:
        response = httpx.post(
            f"{config.SUPABASE_URL}/functions/v1/send-alert-email",
            headers={"apikey": config.SUPABASE_SECRET_KEY},
            json={"subject": subject, "html": html},
            timeout=20,
        )
        return response.json().get("code", "failed")
    except (httpx.HTTPError, ValueError):
        return "failed"


def build_html(review: dict, steps: list[dict], link: str) -> str:
    outputs = {step["step"]: step["output"] for step in steps}
    alert, analysis, plan = outputs["collector"], outputs["analyst"], outputs["actor"]
    rows = {
        "Severity": analysis["severity"],
        "Asset": alert["asset"],
        "Source": alert["source"],
        "Time": alert["time"] or "not given",
        "Why": f"{analysis['reason_facts']}\n{analysis['reason_policy']}",
        "Next step": plan["next_step"],
    }
    # escape() stops text from an alert turning into links or code inside the email.
    table = "".join(
        f'<tr><td style="padding:8px 16px 8px 0;color:#5b6876;vertical-align:top">{name}</td>'
        f'<td style="padding:8px 0">{escape(value).replace(chr(10), "<br>")}</td></tr>'
        for name, value in rows.items()
    )
    return (
        '<div style="font:16px/1.5 Arial,sans-serif;color:#1c2733;max-width:600px">'
        f'<img src="{config.BASE_URL}/assets/logo-email.png" alt="CPX" width="140" height="70" '
        'style="display:block;background:#221e41;color:#ffffff;border-radius:8px">'
        '<p style="font-size:14px;color:#5b6876;margin:8px 0 0">Alert Triage</p>'
        f'<h1 style="font-size:22px">{escape(review["title"])}</h1>'
        f'<table style="border-collapse:collapse">{table}</table>'
        f'<p style="margin:24px 0"><a href="{escape(link)}" style="background:#4eed77;color:#0c2414;font-weight:bold;'
        'padding:12px 20px;border-radius:6px;text-decoration:none">Review and ask questions</a></p>'
        f'<p style="font-size:14px;color:#5b6876">This link works for {config.LINK_HOURS} hours. '
        "Do not forward it: anyone with the link can see this alert.<br>"
        "No system has been changed.</p></div>"
    )
