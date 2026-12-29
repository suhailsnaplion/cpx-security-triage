# CPX Alert Triage

Security alert triage with three AI agents and an independent AI judge.
Live site: https://cpx-security-triage.vercel.app

## How it works

    Collector -> Safety check -> Analyst -> Actor -> Judge -> Final decision
                                    ^                  |
                                    +-- one correction +

1. **Collector** puts every alert into the same shape. Its AI sees only field names, never the content.
2. **Safety check** is plain code. It forces manipulation text, admin logins from a new country and
   production data to a human, whatever the AI says.
3. **Analyst** rates the alert using the company policy (`data/policy.txt`).
4. **Actor** plans the action and writes a suggested fix. Fixes are never applied.
5. **Judge** is separate from the agents and sees only the original alert, the policy, and what the
   Analyst and the Actor said. It works out its own answer, makes four checks, and gives a confidence
   score. A failed decision goes back to the Analyst once. If it fails again, a human decides.
   The judge can never remove a human review.

Each agent has its own prompt, typed input and output, and its own memory table.

## Guardrails

- Every AI answer must fit a strict form. A bad answer is retried once, then a human takes over.
- Only four actions exist: escalate, suppress, ignore, prepare_fix.
- Trust dial: 0 = recommend only, 1 = handle low risk automatically, 2 = more freedom.
- Every step is written to an audit log that the app can add to but not change.
- A daily limit on AI calls protects the budget.

## Email

When a high severity alert is escalated and email is switched on, the alert is saved and an email
goes out through Resend. Its link is signed, random and works for 24 hours. On your own computer, without
Supabase, the email is written to `outbox/` instead.

Set these as Edge Function secrets in Supabase: `RESEND_API_KEY` and `ALERT_EMAIL_TO`.
Optional: `ALERT_EMAIL_FROM` (needs a domain verified in Resend) and `DAILY_EMAIL_LIMIT` (default 20).

## Review page and chat

Every alert that waits for a human gets its own review page, opened with a signed link. It shows the
alert, the reasoning, the suggested fix, the judge's check and the audit trail. A human can approve the
fix, mark a false alarm or escalate further. The choice is recorded, and no system is changed.

The chat there answers only about that one alert. It cannot change anything, refusals are fixed texts
written in code, and the judge checks a sample of answers before they are shown. A rejected answer is
replaced with "I'm not sure, please check with your security team."

## Branding

Colours are at the top of `alert_helper/static/cpx.css`. The CPX wordmark is text, set in `drawFrame` in
`alert_helper/static/common.js`. Replace it there with the official logo file.

## Setup on your own computer

Needs Python 3.11 or newer.

    python3 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env             # then fill in the two Supabase settings
    python check_setup.py --online

### Where the keys live

- **OpenAI key:** only in Supabase, as an Edge Function secret called `OPENAI_API_KEY`.
  The function in `supabase/functions/openai` makes the calls and enforces a daily limit
  (1,000 AI calls, or set `DAILY_CALL_LIMIT` as another secret).
- **`SUPABASE_URL` and `SUPABASE_SECRET_KEY`:** in Vercel's environment variables for the live
  site, and in `.env` on your computer. The secret key must never be used in a web page.

## Run it

    python run_web.py                    # the website, at http://localhost:8000
    python run_pipeline.py --limit 5     # a table in the terminal
    python run_pipeline.py --id A013     # one alert with full details
    python evaluate.py                   # measure quality, writes results.md
    python evaluate.py --chat-only       # only repeat the chat test
    pytest                               # test the safety rules, no OpenAI needed

The latest measurements are in [results.md](results.md).

## Limitations

- All actions are simulated: decisions are recorded, but nothing is changed on any system.
- The policy in `data/policy.txt` was written for this project. Replace it with the approved company policy.
- The data is synthetic, and the labels were drafted together with the policy. Real alerts are messier.
- The judge is an AI and makes mistakes. See results.md for how often it agrees with the labels.
  By default it uses the same AI model as the agents, so it may share their blind spots.
  Set `JUDGE_MODEL` to use another model.
- The safety check looks for known phrases. A cleverly worded trick could get past it.
- The policy trusts ticket numbers written in an alert. A real system should look them up.
- The Analyst's memory is shared by everyone who uses the site, though it keeps only judge-approved
  decisions and never the alert text.
