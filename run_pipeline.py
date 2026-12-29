"""Run alerts through the agents and the judge, and print a table.

python run_pipeline.py                      all alerts in data/alerts.json
python run_pipeline.py my_alerts.csv        another file, CSV or JSON
python run_pipeline.py --limit 5            only the first 5
python run_pipeline.py --id A013            one alert, with full details
python run_pipeline.py --trust 0            set the trust dial (0, 1 or 2)
python run_pipeline.py --id A013 --email    also email the team about real threats
"""

import argparse
import sys
from collections import Counter

from alert_helper import config, runner
from alert_helper.adapters import FileSource, UploadError

ROW = "{:<8}{:<30}{:<10}{:<6}{:<13}{:<19}{:<13}{}"


def print_row(alert_id, steps):
    """steps holds the latest output of each step."""
    analysis, plan, verdict = (steps.get(name) or {} for name in ("analyst", "actor", "judge"))
    judged = "no verdict"
    if verdict:
        judged = f"{'approved' if verdict['passed'] else 'rejected'} ({verdict['confidence']:.2f})"
    final = steps["finish"]
    print(
        ROW.format(
            alert_id[:7],
            ((steps.get("collector") or {}).get("asset") or "")[:28],
            analysis.get("severity", "-"),
            analysis.get("policy_rule", "-"),
            plan.get("action", "-"),
            judged,
            final["action"],
            final["status"] + (" (corrected)" if final["corrected"] else ""),
        ),
        flush=True,
    )


def print_details(steps):
    analysis, plan, verdict = steps.get("analyst"), steps.get("actor"), steps.get("judge")
    print(f"\nSafety check:  {(steps.get('safety') or {}).get('explanation', '-')}")
    if analysis:
        print(f"Analyst:       {analysis['reason_facts']} {analysis['reason_policy']}")
    if verdict:
        print(f"Judge:         {verdict['summary']}")
        print(f"Policy used:   {verdict['policy_text']}")
    print(f"Final:         {steps['finish']['explanation']}")
    if plan and plan["suggested_fix"]:
        print(f"Next step:     {plan['next_step']}")
        print(f"Suggested fix (not applied):\n{plan['suggested_fix']}")


def main():
    parser = argparse.ArgumentParser(description="Run the alert pipeline on a CSV or JSON file.")
    parser.add_argument("file", nargs="?", default=config.ALERTS_FILE)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--id")
    parser.add_argument("--trust", type=int, choices=[0, 1, 2], default=config.AUTONOMY_LEVEL)
    parser.add_argument("--email", action="store_true")
    args = parser.parse_args()

    if not config.AI_READY:
        sys.exit("No AI connection found. Fill in the .env file first (see the README).")
    try:
        alerts = FileSource(args.file).load()
    except (UploadError, OSError) as error:
        sys.exit(f"Could not read the file. {error}")
    if args.id:
        alerts = [alert for alert in alerts if alert.id == args.id]
        if not alerts:
            sys.exit(f"No alert with id {args.id}.")

    outcomes = []
    print(ROW.format("ID", "ASSET", "SEVERITY", "RULE", "PLAN", "JUDGE", "FINAL", "STATUS"))
    for raw in alerts[: args.limit]:
        steps = {}
        for event in runner.triage(raw, args.trust, email=args.email):
            if event.get("stop_all"):
                sys.exit(f"\nStopped at {raw.id}. {event['error']}")
            if "error" in event:
                print(f"{raw.id:<8}{event['error']}", flush=True)
            else:
                steps[event["step"]] = event["output"]
        if "finish" in steps:
            outcomes.append(steps["finish"])
            print_row(raw.id, steps)
            if "review" in steps and (args.id or args.email):
                print(f"        {steps['review']['message']} {steps['review']['link']}")
            if args.id:
                print_details(steps)

    actions = Counter(outcome["action"] for outcome in outcomes)
    waiting = sum(outcome["status"] == "waiting for human" for outcome in outcomes)
    print(f"\n{len(outcomes)} processed, {waiting} waiting for a human")
    print("Final actions: " + ", ".join(f"{name} {n}" for name, n in actions.most_common()))
    where = "the audit_log table in Supabase" if config.USE_SUPABASE else "storage/audit_log.jsonl"
    print(f"Every step is recorded in {where}.")


if __name__ == "__main__":
    main()
