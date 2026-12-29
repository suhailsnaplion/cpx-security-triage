"""The only place that talks to OpenAI, normally through our Supabase function (see supabase/)."""

from functools import lru_cache

from openai import (
    APIConnectionError,
    AuthenticationError,
    NotFoundError,
    Omit,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)
from openai.lib._parsing._responses import type_to_text_format_param

from alert_helper import config


@lru_cache
def get_client():
    if config.USE_SUPABASE:
        return OpenAI(
            base_url=f"{config.SUPABASE_URL}/functions/v1/openai",
            api_key="kept-in-supabase",  # a placeholder: the real key never reaches this code
            default_headers={"apikey": config.SUPABASE_SECRET_KEY},
            timeout=60,
        )
    return OpenAI(api_key=config.OPENAI_API_KEY, timeout=60)


# Supabase identifies us by the "apikey" header, so do not send the placeholder key as well.
EXTRA_HEADERS = {"Authorization": Omit()} if config.USE_SUPABASE else {}


def check_model(model):
    """Raise an error if the model cannot be used. Costs nothing."""
    get_client().models.retrieve(model, extra_headers=EXTRA_HEADERS)


def call_model(model, system_prompt, data, answer_type):
    """Send instructions and data separately. Return (raw answer text, tokens used)."""
    response = get_client().responses.create(
        model=model,
        instructions=system_prompt,
        input=data,
        text={"format": type_to_text_format_param(answer_type)},
        extra_headers=EXTRA_HEADERS,
    )
    return response.output_text, response.usage.input_tokens, response.usage.output_tokens


class InvalidAnswer(Exception):
    """The model gave an unusable answer twice. A human must take over."""

    def __init__(self, tokens):
        super().__init__("The model gave an invalid answer twice.")
        self.tokens = tokens


def ask(model, system_prompt, data, answer_type, check=None):
    """Return (filled in answer_type, tokens used). A bad answer is retried once.

    check is an optional extra test that raises ValueError if the answer makes no sense.
    """
    tokens = {"model": model, "tokens_in": 0, "tokens_out": 0}
    for _attempt in range(2):
        text, tokens_in, tokens_out = call_model(model, system_prompt, data, answer_type)
        tokens["tokens_in"] += tokens_in
        tokens["tokens_out"] += tokens_out
        try:
            answer = answer_type.model_validate_json(text)
            if check:
                check(answer)
            return answer, tokens
        except ValueError:  # includes Pydantic's ValidationError
            continue
    raise InvalidAnswer(tokens)


NO_TOKENS = {"model": "", "tokens_in": 0, "tokens_out": 0}

# These would fail for every alert, so stop and explain instead of carrying on.
# First the codes our own Supabase function sends, then OpenAI's errors.
RELAY_ERRORS = {
    "wrong_supabase_key": "Supabase rejected the key. Check SUPABASE_SECRET_KEY.",
    "no_openai_key": "No OpenAI key is saved in Supabase yet. Add OPENAI_API_KEY there.",
    "daily_limit": "This demo has used up its limit for today. Please try again tomorrow.",
}
SETUP_ERRORS = {
    AuthenticationError: "OpenAI rejected the key. Check OPENAI_API_KEY.",
    PermissionDeniedError: "Your key is not allowed to use this model. See alert_helper/config.py.",
    NotFoundError: "Your key cannot use this model. Change AGENT_MODEL in alert_helper/config.py.",
    RateLimitError: "OpenAI says you hit a limit or have no credit. Check billing, then try again.",
    APIConnectionError: "Could not reach the AI service. Check SUPABASE_URL and the internet connection.",
}


def explain_setup_error(error):
    """Return a plain English message, or None if only this one alert is affected."""
    code = getattr(error, "code", None)
    if code in RELAY_ERRORS:
        return RELAY_ERRORS[code]
    return next((text for kind, text in SETUP_ERRORS.items() if isinstance(error, kind)), None)
