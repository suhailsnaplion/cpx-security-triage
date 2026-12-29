"""Makes and checks the links in emails.

A link holds a random review id and an expiry time, signed so that nobody can change them.
It never contains the alert's own id.
"""

import base64
import hashlib
import hmac
import time

from alert_helper import config


def signature(message: str) -> str:
    # The signing key is derived from the Supabase secret key, so there is no extra secret to manage.
    key = hashlib.sha256(b"alert-helper review links" + config.LINK_SECRET.encode()).digest()
    digest = hmac.new(key, message.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def make_token(review_id: str, hours: float = config.LINK_HOURS) -> str:
    message = f"{review_id}.{int(time.time() + hours * 3600)}"
    return f"{message}.{signature(message)}"


def read_token(token: str) -> str | None:
    """Return the review id, or None if the link was changed or has expired."""
    message, _, given = token.rpartition(".")
    if not message or not hmac.compare_digest(given.encode(), signature(message).encode()):
        return None
    review_id, _, expires = message.partition(".")
    return review_id if time.time() < int(expires) else None
