"""The only place that talks to OpenAI."""

from functools import lru_cache

from openai import (
    APIConnectionError,
    AuthenticationError,
    NotFoundError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)

from alert_helper import config


@lru_cache
def get_client():
    return OpenAI(api_key=config.OPENAI_API_KEY, timeout=60)


def ask(model, system_prompt, data, answer_type):
    """Send instructions and data separately. Return (filled in answer_type, tokens used)."""
    response = get_client().responses.parse(
        model=model,
        instructions=system_prompt,
        input=data,
        text_format=answer_type,
    )
    if response.output_parsed is None:
        raise ValueError("The model did not return a usable answer.")
    tokens = {"input": response.usage.input_tokens, "output": response.usage.output_tokens}
    return response.output_parsed, tokens


NO_TOKENS = {"input": 0, "output": 0}

# These would fail for every alert, so stop and explain instead of carrying on.
SETUP_ERRORS = {
    AuthenticationError: "OpenAI rejected the key. Check OPENAI_API_KEY in .env.",
    PermissionDeniedError: "Your key is not allowed to use this model. See alert_helper/config.py.",
    NotFoundError: "Your key cannot use this model. Change AGENT_MODEL in alert_helper/config.py.",
    RateLimitError: "OpenAI says you hit a limit or have no credit. Check billing, then try again.",
    APIConnectionError: "Could not reach OpenAI. Check your internet connection.",
}


def explain_setup_error(error):
    """Return a plain English message, or None if only this one alert is affected."""
    return next((text for kind, text in SETUP_ERRORS.items() if isinstance(error, kind)), None)
