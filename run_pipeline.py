"""Run the three agents on a file of alerts and print a table.

python run_pipeline.py                      all alerts in data/alerts.json
python run_pipeline.py my_alerts.csv        another file, CSV or JSON
python run_pipeline.py --limit 5            only the first 5
python run_pipeline.py --id A013            one alert, with full details
python run_pipeline.py --fresh              forget what the collector and analyst learned before
"""

import argparse
import json
import sys
from collections import Counter

from alert_helper import config
from alert_helper.adapters import FileSource, UploadError
from alert_helper.agents import analyst, collector
from alert_helper.llm import explain_setup_error
from alert_helper.pipeline import build_pipeline

ROW = "{:<6}{:<21}{:<32}{:<10}{:<6}{:<6}{:<13}{}"


def print_row(state):
    alert, analysis, result = state["alert"], state["analysis"], state["result"]
    print(
        ROW.format(
            alert.id,
            alert.source,
            alert.asset[:30],
            analysis.severity,
            analysis.policy_rule,
            f"{analysis.confidence:.2f}",
            result.action,
            result.status,
        ),
        flush=True,
    )


def print_details(state):
    alert, analysis, result = state["alert"], state["analysis"], state["result"]
    print(f"\nAlert text:   {alert.raw_text}")
    print(f"Reason:       {analysis.reason_facts}\n              {analysis.reason_policy}")
    print(f"Unsure:       {'yes' if analysis.unsure else 'no'}")
    print(f"Actor:        {result.explanation}")
    if result.suggested_fix:
        print(f"Next step:    {result.next_step}")
        print(f"Suggested fix (not applied):\n{result.suggested_fix}")


def main():
    parser = argparse.ArgumentParser(description="Run the alert pipeline on a CSV or JSON file.")
    parser.add_argument("file", nargs="?", default=config.ALERTS_FILE)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--id")
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()

    if not config.AI_READY:
        sys.exit("No AI connection found. Fill in the .env file first (see the README).")
    if args.fresh:
        collector.memory.clear()
        analyst.memory.clear()

    try:
        alerts = FileSource(args.file).load()
    except (UploadError, OSError) as error:
        sys.exit(f"Could not read the file. {error}")
    if args.id:
        alerts = [alert for alert in alerts if alert.id == args.id]
        if not alerts:
            sys.exit(f"No alert with id {args.id}.")
    alerts = alerts[: args.limit]

    pipeline = build_pipeline()
    finished, failed = [], []
    print(ROW.format("ID", "SOURCE", "ASSET", "SEVERITY", "RULE", "CONF", "ACTION", "STATUS"))
    for raw in alerts:
        try:
            state = pipeline.invoke({"raw": raw, "tokens": []})
        except Exception as error:  # one bad alert must not stop the others
            if message := explain_setup_error(error):
                sys.exit(f"\nStopped at {raw.id}. {message}")
            failed.append(raw.id)
            print(f"{raw.id:<6}FAILED, needs a human ({type(error).__name__})", flush=True)
            continue
        finished.append(state)
        print_row(state)

    if args.id and finished:
        print_details(finished[0])

    actions = Counter(state["result"].action for state in finished)
    waiting = sum(state["result"].status == "waiting for human" for state in finished)
    tokens = sum(t["input"] + t["output"] for state in finished for t in state["tokens"])
    print(f"\n{len(finished)} processed, {len(failed)} failed")
    print("Actions: " + ", ".join(f"{name} {count}" for name, count in actions.most_common()))
    print(f"Waiting for a human: {waiting}   Tokens used: {tokens}")

    config.STORAGE_DIR.mkdir(exist_ok=True)
    report = [
        {
            "alert": state["alert"].model_dump(mode="json"),
            "analysis": state["analysis"].model_dump(),
            "result": state["result"].model_dump(),
            "tokens": state["tokens"],
        }
        for state in finished
    ]
    report_file = config.STORAGE_DIR / "last_run.json"
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Full details, including reasons and suggested fixes: storage/last_run.json")


if __name__ == "__main__":
    main()
