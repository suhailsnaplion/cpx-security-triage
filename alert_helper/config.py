"""All settings in one place. Secrets come from the .env file, never from here."""

import os
import secrets
import tempfile
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")

# --- Models -----------------------------------------------------------------
# Ideally the judge uses a different model, so it does not share the agents' blind spots.
# To change it without touching code, set JUDGE_MODEL in Vercel (or .env), for example to
# gpt-6.1-terra. The OpenAI key must be allowed to use that model.
AGENT_MODEL = "gpt-6-luna"
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "").strip() or AGENT_MODEL

# US dollars per 1 million tokens, used only to estimate cost.
# From a web search in December 2026. Check against OpenAI's pricing page before quoting costs.
PRICES = {
    "gpt-6-luna": {"input": 0.10, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "output": 5.00},
    "gpt-5.4-mini": {"input": 0.75, "output": 4.50},
}

# --- Trust dial ---------------------------------------------------------------
# 0 = recommend only: a human confirms everything
# 1 = suppress and ignore run automatically when risk is low and confidence is high
# 2 = more freedom: the same, but ordinary confidence is enough
AUTONOMY_LEVEL = 1

# Below this confidence (0 to 1) the analyst says "unsure" and a human decides.
CONFIDENCE_THRESHOLD = 0.7

# At trust level 1, suppress and ignore need at least this confidence.
AUTO_HANDLE_CONFIDENCE = 0.8

# The judge's approval only counts at or above this confidence. Otherwise a human decides.
JUDGE_CONFIDENCE_THRESHOLD = 0.7

# --- Email links ----------------------------------------------------------------
LINK_HOURS = 24

# --- Chat on the review page ---------------------------------------------------------
CHAT_MEMORY = 10  # how many earlier messages the assistant sees
CHAT_MAX_QUESTIONS = 30  # per alert
CHAT_CHECK_EVERY = 3  # the judge checks the first answer and then every third one

# --- Allowed values -----------------------------------------------------------
SEVERITIES = ["high", "medium", "low", "harmless"]
ACTIONS = ["escalate", "suppress", "ignore", "prepare_fix"]

# --- Uploads ------------------------------------------------------------------
MAX_UPLOAD_BYTES = 1_000_000
MAX_ALERTS_PER_UPLOAD = 60
MAX_ALERT_CHARACTERS = 5_000
PARALLEL_ALERTS = 4  # how many alerts the web page sends through the agents at once

# --- Files --------------------------------------------------------------------
ALERTS_FILE = PROJECT_DIR / "data" / "alerts.json"
EVALUATION_FILE = PROJECT_DIR / "data" / "evaluation.json"  # written by evaluate.py
SAMPLE_CSV = PROJECT_DIR / "data" / "sample_alerts.csv"
LABELS_FILE = PROJECT_DIR / "data" / "labels.json"
POLICY_FILE = PROJECT_DIR / "data" / "policy.txt"
STORAGE_DIR = PROJECT_DIR / "storage"  # created while running, never committed
if os.getenv("VERCEL"):
    # Vercel only allows writing to its temporary folder, which is wiped regularly.
    STORAGE_DIR = Path(tempfile.gettempdir()) / "alert-helper"

# --- Secrets (read from .env, never printed) -------------------------------------
# The OpenAI key lives in Supabase. OPENAI_API_KEY here is only a fallback for running
# on your own computer without Supabase.
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()

USE_SUPABASE = bool(SUPABASE_URL and SUPABASE_SECRET_KEY)
AI_READY = USE_SUPABASE or bool(OPENAI_API_KEY)

# Signs the links in emails. Without Supabase, links only work until the program restarts.
LINK_SECRET = SUPABASE_SECRET_KEY or secrets.token_hex(32)

# The address used in email links: BASE_URL if set, else Vercel's address, else this computer.
VERCEL_ADDRESS = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "")
BASE_URL = os.getenv("BASE_URL", "").strip().rstrip("/") or (
    f"https://{VERCEL_ADDRESS}" if VERCEL_ADDRESS else "http://localhost:8000"
)

# Optional LangSmith tracing: only on when a key is set.
os.environ["LANGSMITH_TRACING"] = "true" if os.getenv("LANGSMITH_API_KEY") else "false"
