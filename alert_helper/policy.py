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


def always_human_rules():
    return {rule_id for rule_id, rule in rules().items() if "[ALWAYS HUMAN]" in rule}
