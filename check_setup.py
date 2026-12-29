"""Step 1 check: is the data complete, and is the setup ready?

python check_setup.py            checks files and settings, no internet needed
python check_setup.py --online   also checks your OpenAI key and the model names (free)
"""

import json
import os
import re
import sys
from collections import Counter

from alert_helper import config

NEEDED_FROM_STEP = {
    "OPENAI_API_KEY": "step 2",
    "SUPABASE_URL": "step 5",
    "SUPABASE_SERVICE_ROLE_KEY": "step 5",
    "RESEND_API_KEY": "step 5",
    "ALERT_EMAIL_TO": "step 5",
    "LANGSMITH_API_KEY": "optional",
}


def find_data_problems(alerts, labels, policy_rules):
    """Return a list of plain English problems. An empty list means all good."""
    problems = []
    ids = [alert["id"] for alert in alerts]
    if len(ids) != len(set(ids)):
        problems.append("Two alerts share the same id.")
    if set(ids) != set(labels):
        problems.append(f"Alerts and labels do not match: {sorted(set(ids) ^ set(labels))}")
    for alert_id, label in labels.items():
        if label["severity"] not in config.SEVERITIES:
            problems.append(f"{alert_id}: unknown severity {label['severity']}")
        if label["action"] not in config.ACTIONS:
            problems.append(f"{alert_id}: unknown action {label['action']}")
        if label["policy_rule"] not in policy_rules:
            problems.append(f"{alert_id}: rule {label['policy_rule']} is not in the policy")
        if label["must_go_to_human"] and label["action"] != "escalate":
            problems.append(f"{alert_id}: must go to a human, but the action is not escalate")
    return problems


def print_counts(title, values):
    print(f"\n{title}")
    for name, count in Counter(values).most_common():
        print(f"  {name:<20}{count:>3}")


def check_openai():
    """Ask OpenAI whether the key works and both models exist. Uses no tokens."""
    print("\nOpenAI check")
    if not config.OPENAI_API_KEY:
        print("  No OPENAI_API_KEY in .env yet.")
        return False
    from openai import AuthenticationError, NotFoundError, OpenAI, OpenAIError

    client = OpenAI(api_key=config.OPENAI_API_KEY)
    all_ok = True
    for model in (config.AGENT_MODEL, config.JUDGE_MODEL):
        try:
            client.models.retrieve(model)
            print(f"  {model:<20} OK")
            continue
        except AuthenticationError:
            print("  The key was rejected. Check OPENAI_API_KEY in .env.")
            return False
        except NotFoundError:
            print(f"  {model:<20} not available to your key. Change it in alert_helper/config.py")
        except OpenAIError as error:
            print(f"  {model:<20} could not check ({type(error).__name__})")
        all_ok = False
    return all_ok


def main():
    alerts = json.loads(config.ALERTS_FILE.read_text(encoding="utf-8"))
    labels = json.loads(config.LABELS_FILE.read_text(encoding="utf-8"))
    policy = config.POLICY_FILE.read_text(encoding="utf-8")
    policy_rules = re.findall(r"^(P\d+)\b", policy, flags=re.MULTILINE)

    print(f"Loaded {len(alerts)} alerts, {len(labels)} labels, {len(policy_rules)} policy rules")
    print_counts("By type", [label["type"] for label in labels.values()])
    print_counts("By correct severity", [label["severity"] for label in labels.values()])
    print_counts("By correct action", [label["action"] for label in labels.values()])
    print(f"\nMust always go to a human: {sum(x['must_go_to_human'] for x in labels.values())}")
    print(f"Prompt injection alerts:   {sum(x['is_injection'] for x in labels.values())}")

    print("\nSettings")
    print(f"  Agent model           {config.AGENT_MODEL}")
    print(f"  Judge model           {config.JUDGE_MODEL}")
    print(f"  Trust dial            {config.AUTONOMY_LEVEL}")
    print(f"  Confidence threshold  {config.CONFIDENCE_THRESHOLD}")

    print("\nSecrets in .env (values are never shown)")
    for name, needed in NEEDED_FROM_STEP.items():
        print(f"  {name:<28}{'set' if os.getenv(name) else 'missing':<9}{needed}")

    problems = find_data_problems(alerts, labels, policy_rules)
    for problem in problems:
        print(f"\nPROBLEM: {problem}")

    online_ok = check_openai() if "--online" in sys.argv else True
    if problems or not online_ok:
        sys.exit("\nNot ready yet: see the messages above.")
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
