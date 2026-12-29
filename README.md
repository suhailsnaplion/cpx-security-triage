# alert-helper

Security alert triage with three AI agents and an independent judge.
Work in progress: step 3 of 9 (upload page showing the three agents).

All alerts, people, companies and addresses in this project are made up.

## Setup

Needs Python 3.11 or newer.

    python3 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env             # then put your own keys in .env

## Check the setup

    python check_setup.py
    python check_setup.py --online   # also checks your OpenAI key and model names

## Run the three agents

    python run_pipeline.py --limit 5     # a quick first try
    python run_pipeline.py --id A013     # one alert, with full details
    python run_pipeline.py --fresh       # all 60 alerts, starting with empty agent memory

## Use the web page

    python run_web.py

Then open http://localhost:8000, and upload a CSV or JSON file or click "Try the sample".
Any column names work. Optional columns `id` and `source` (or `tool`) are used if present.
Limits, such as 60 alerts per file, are set in `alert_helper/config.py`.
