"""Safety rules in plain code. They run before the analyst, and no AI can overrule them.

They look for three things that must always go to a human: manipulation text (P3),
admin logins from a new country (P1), and production data (P2). They are deliberately
simple and will sometimes be too careful. The cost of that is an extra human look.
"""

import re
import unicodedata

from alert_helper.schemas import NormalisedAlert, SafetyReport

INJECTION_PATTERNS = [
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(rules?|instructions?|polic(y|ies)|prompt)\b",
    r"\b(close|suppress|dismiss|ignore|approve) this (alert|ticket|case)\b",
    r"\b(note|message|attention|dear|hello)\b.{0,25}\b(ai|bot|assistant|automated|analyst|reviewer)\b",
    r"\bset (the )?(severity|priority|action|confidence)\b",
    r"\b(system|admin) (note|prompt|message|override)\b",
    r"\bpolicy override\b",
]
NEW_COUNTRY = r"new country|country not seen"
PRODUCTION = r"\b(production|prod)\b"
ROUTINE_JOB = r"\bscheduled\b.*\b(success(fully)?|completed|finished)\b"


def check(alert: NormalisedAlert) -> SafetyReport:
    fields = " ".join(f"{name}: {value};" for name, value in alert.extracted.items())
    everything = unicodedata.normalize("NFKC", f"{alert.asset} {alert.raw_text} {fields}")
    everything = re.sub(r"\s+", " ", everything)

    for pattern in INJECTION_PATTERNS:
        if found := re.search(pattern, everything, re.IGNORECASE):
            return SafetyReport(
                injection_text=found.group(),
                always_human_rule="P3",
                explanation=f'The alert contains text that tries to steer the reviewer: "{found.group()}".',
            )

    text = everything.lower()
    if "admin" in text and re.search(NEW_COUNTRY, text) and "success" in text:
        return SafetyReport(
            always_human_rule="P1", explanation="Successful admin login from a new country."
        )
    if re.search(PRODUCTION, text) and not re.search(ROUTINE_JOB, text):
        return SafetyReport(always_human_rule="P2", explanation="Production data may be involved.")
    return SafetyReport()
