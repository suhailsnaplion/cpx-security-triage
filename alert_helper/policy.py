"""Reads the company policy, so agents, judge and safety rules all use the same text."""

import re
from functools import lru_cache

from alert_helper import config


@lru_cache
def text():
    return config.POLICY_FILE.read_text(encoding="utf-8")


@lru_cache
def rules():
    """Return {"P1": "P1 [ALWAYS HUMAN] Admin login ...", ...}."""
    blocks = re.split(r"\n(?=P\d+\b)", text().split("\nRULES\n", 1)[1])
    return {block.split()[0]: re.sub(r"\s+", " ", block).strip() for block in blocks if block[:1] == "P"}


def rule_text(rule_id):
    if rule_id not in rules():
        raise ValueError(f"There is no rule {rule_id} in the policy.")
    return rules()[rule_id]


def rule_title(rule_id):
    """Return the short name of a rule, for example "Admin login from a new country"."""
    name = re.sub(r"^P\d+ (\[ALWAYS HUMAN\] )?", "", rule_text(rule_id))
    return name.split(".")[0]


def guide():
    """The part before the rules: what the severities and actions mean."""
    return text().split("HOW TO USE THIS POLICY\n", 1)[1].split("\nRULES\n", 1)[0].strip()


def rules_for_display():
    return [
        {
            "id": rule_id,
            "title": rule_title(rule_id),
            "always_human": rule_id in always_human_rules(),
            "text": rule.split(". ", 1)[1],
        }
        for rule_id, rule in rules().items()
    ]


def always_human_rules():
    return {rule_id for rule_id, rule in rules().items() if "[ALWAYS HUMAN]" in rule}
