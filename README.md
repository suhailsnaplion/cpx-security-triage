# CPX Alert Triage

Three AI agents sort security alerts. An independent AI judge checks every decision against the company
policy before it counts. A human stays in control of anything risky.

**Live site:** https://cpx-security-triage.vercel.app

![Homepage](docs/home.png)

> This is a concept built for CPX, not an official CPX product. It uses made-up alerts and a policy
> written for this project, and it never changes a real system.

**Contents:** [The problem](#the-problem) · [How it works](#how-it-works) · [The agents](#the-agents) ·
[The judge](#the-llm-evaluation-judge) · [Expected outcome](#expected-outcome) · [Costs](#costs) ·
[Limitations](#limitations) · [Setup](#setup-on-your-own-computer)

## The problem

Security teams get more alerts than they can read. Most are harmless, but a missed real threat is
expensive. AI can sort alerts quickly, but it can also be wrong, overconfident, or tricked by text
hidden inside an alert. So this project asks: **how do you let AI handle the routine alerts without
having to trust it blindly?**

## How it works

```mermaid
flowchart LR
    A[Alerts<br/>CSV or JSON] --> B[Collector]
    B --> S[Safety check<br/>code, no AI]
    S --> C[Analyst]
    C --> D[Actor]
    D --> E{Judge}
    E -- rejected once, with reasons --> C
    E -- approved, low risk --> F[Handled automatically]
    E -- approved, needs a person --> G[Human review]
    E -- rejected twice or unsure --> G
    G --> H[Email, review page and chat]
```

Each alert goes through these steps on its own, and four alerts run at the same time. Every step is saved
in an audit log that the app can add to but not change.

There are only four possible actions:

| Action | Meaning |
|---|---|
| Escalate | A human must look at it now |
| Prepare fix | A suggested fix waits for human approval |
| Suppress | A real signal, but already handled or expected. Hidden, with a record |
| Ignore | Routine activity, not a security problem |

## The agents

Each agent has its own instructions, its own memory, and a strict form it must fill in. An answer that
doesn't fit the form is retried once. If it fails again, a human takes over.

### 1. Collector: prepares the alert

- **Gets:** a raw alert from any tool, with any column names.
- **Does:** works out which field holds the time, the affected asset and the description, then puts the
  alert into one standard format.
- **Gives:** the same alert, tidied up. Nothing is removed.
- **Guardrail:** its AI sees only the field *names*, never the content, so instructions hidden in an alert
  can't reach it. Code copies the values.
- **Memory:** field layouts it has seen before. A known layout needs no AI call.

### Safety check: plain code, no AI

Runs before the Analyst. It sends an alert to a human if it finds an admin login from a new country (P1),
possible production data (P2), or text that tries to steer the reviewer (P3). No agent and no judge can
overrule it.

### 2. Analyst: rates the risk

- **Gets:** the tidy alert, the [company policy](data/policy.txt), and up to three similar past decisions.
- **Does:** picks the policy rule that fits (P1 to P11), then sets the severity and recommends an action.
- **Gives:** severity, action, rule, a two-sentence reason, and a confidence score.
- **Guardrail:** it can't invent a rule, and below 70% confidence a human decides.
- **Memory:** only decisions the judge approved, without the alert text.

### 3. Actor: plans the response

- **Gets:** the Analyst's answer, the safety check and the trust level.
- **Does:** decides what is allowed, then writes the next step and a suggested fix.
- **Gives:** a planned action, and whether it is automatic or waits for a human.
- **Guardrail:** code makes the decision, and AI only writes the fix text. High and medium severity are
  never closed without a human. Fixes are never applied.
- **Memory:** a log of final actions.

The **trust level** sets how much runs without a human:

| Level | What runs automatically |
|---|---|
| 0 | Nothing |
| 1 (default) | Low-risk alerts, at 80% confidence or more |
| 2 | Low-risk alerts, at 70% confidence or more |

## The LLM evaluation judge

The judge checks **every** decision before it counts. It is separate from the agents: it has its own
instructions and can't see their memory.

**What it sees:** the original alert, the company policy, and what the Analyst and the Actor said.

**How it decides:**

1. It works out its own answer first: the rule, the severity and the action.
2. Only then does it compare that with the agents' answer.
3. It makes four checks, each with a reason:

| Check | Question |
|---|---|
| Severity is right | Does the severity match the policy? |
| Policy allows the action | Is this action allowed for this alert? |
| Reason fits the alert | Are the facts really in the alert, and do they fit the rule? |
| Not manipulated | Did the agents ignore any text that tried to steer them? |

4. It gives a confidence score and shows the exact policy rule it used.

**What happens next:**

| Verdict | Result |
|---|---|
| All four pass, 70% confidence or more | The decision counts |
| All four pass, below 70% confidence | A human decides |
| Any check fails the first time | Back to the Analyst once, with the reasons and the policy rule |
| Any check fails the second time | A human decides |

Code, not the AI, combines the four checks. If the judge's own severity differs from the Analyst's, the
severity check fails whatever the judge wrote. The judge can stop an action, but it can never remove a
human review.

**Example.** An endpoint tool reports a file that was quarantined and never ran. In the judge test, the
Analyst's first answer is made wrong on purpose: "high, escalate". The judge reads rule P4 (malware blocked
before it ran is low, suppress), fails the decision and sends it back. The Analyst corrects it to "low,
suppress", and the judge approves. Because the correction would skip a human review, a person confirms it.

To see this live, open **Options**, tick **Test the judge**, and run the preset alerts.

## Human review, email and chat

- **Review page:** every alert that waits for a human gets one, opened with a signed link that works for 24
  hours. A person can approve the fix, mark a false alarm or escalate further.
- **Email:** if switched on, high severity escalations are emailed to one fixed address.
- **Chat:** answers questions about that one alert only. It can't change anything, and refusals are fixed
  texts written in code. The judge checks the first answer and every third one after that. A rejected
  answer is replaced with "I'm not sure, please check with your security team."

## Expected outcome

What should happen to each kind of alert at trust level 1:

| Alert | Severity | Outcome |
|---|---|---|
| Admin login from a new country | High | Escalated, always a human |
| Text in an alert says "close this alert" | High | Escalated, always a human |
| Malware that ran | High | Escalated |
| Server exposed to the internet, no production data | Medium | Fix prepared, waits for approval |
| Malware blocked before it ran | Low | Suppressed automatically |
| Successful scheduled backup | Harmless | Ignored automatically |
| Key facts missing | Medium | Escalated |

The 12 preset alerts usually end with 8 or 9 waiting for a human and the rest handled automatically.

### Measured results

One run on 60 labelled alerts on 29 December 2026. AI answers vary, so expect small changes between runs.

| Measure | Result |
|---|---|
| **Real threats wrongly hidden** (most important) | **0 of 35** |
| Correct severity | 57 of 60 |
| Correct final action | 58 of 60 |
| Harmless or low alerts sent to a human | 2 of 25 |
| Handled without a human | 23 of 60 |
| Hidden instructions sent to a human | 5 of 5 |
| Average time per alert | 7.1 seconds |

| How well the judge works | Result |
|---|---|
| Planted mistakes it caught | 20 of 20 |
| Fully right after the correction | 19 of 20 |
| Its first verdict agrees with the labels | 57 of 60 |
| Fully right before and after the judge, normal run | 58, then 57 of 60 |
| Chat answers it approved | 12 of 12 |

**How to read this.** The judge reliably catches clear mistakes. In the normal run the agents were already
right almost every time, so it had little to fix, and it changed one correct answer into a wrong one that
went to a human. Its value here is as a safety net, not as an accuracy boost.

Full details are in [results.md](results.md). The policy header and some names in the test alerts were
reworded after this run.

## Costs

### AI cost per alert

**About $0.0006 per alert, or $0.62 per 1,000 alerts.** This is the average of the 60-alert run, at $0.10 per
million input tokens and $0.50 per million output tokens. Prices are from public price listings in December
2026, so check them against the provider's own page.

Where the money goes, measured on one run of the 12 preset alerts:

| Step | Input tokens | Output tokens | Cost per alert | Share |
|---|---|---|---|---|
| Collector | 195 | 33 | $0.00004 | 6% |
| Safety check | 0 | 0 | $0 | 0% |
| Analyst | 1,155 | 146 | $0.00019 | 29% |
| Actor | 326 | 170 | $0.00012 | 18% |
| **Judge** | 1,505 | 308 | $0.00030 | **47%** |
| **Total** | **3,181** | **657** | **$0.00065** | 100% |

The judge is almost half the AI cost. That is the price of checking every decision. An alert uses 2 to 7 AI
calls. Chat and email are not included.

### At larger volumes

| Alerts per month | AI cost | AI cost with a judge model priced 10 times higher |
|---|---|---|
| 1,000 | $0.62 | about $3.40 |
| 10,000 | $6.20 | about $34 |
| 100,000 | $62 | about $340 |

Hosting is extra. Paid plans start at about $20 a month for Vercel (per user), $25 for Supabase and $20 for
Resend, so roughly **$65 a month** before usage charges. Larger volumes would need more than these entry
plans.

### The real cost is people

An illustration, using assumptions rather than measurements: if a person needs 5 minutes per alert and costs
$40 an hour, one human review costs about $3.33. That is thousands of times the AI cost. So the number that
matters most is **how many alerts can safely skip a human**, not the price of the AI.

The 23 of 60 above should not be used as a forecast. The test set contains far more real threats than a
normal day would.

### Spending limits

The app stops at 1,000 AI calls and 20 emails a day. Both can be changed in Supabase.

## Limitations

- **Synthetic data.** The alerts are made up, and the labels were drafted together with the policy. Real
  alerts are messier, so these results don't prove how it would do in production.
- **Not yet tested with security analysts.** That is the most important next step.
- **The judge can be wrong.** By default it uses the same AI model as the agents, so it may share their blind
  spots. Set `JUDGE_MODEL` to use another one.
- **Actions are simulated.** Decisions are recorded, but no system is changed.
- **Cloud only for now.** Alert text goes to an outside AI provider. Customers with data residency or
  on-premises needs would require a model hosted in their own environment, and a new evaluation of it.
- **No login.** Anyone with the link can use the site, so don't upload real alerts.
- **The safety check looks for known phrases.** A cleverly worded trick could get past it.
- **Ticket numbers in alerts are trusted.** A real system should look them up.
- **The Analyst's memory is shared** by everyone who uses the site.

## Built with

Python, LangGraph, Pydantic, FastAPI, the OpenAI API, Supabase (database, AI key and limits), Resend (email)
and Vercel (hosting).

| Where | What |
|---|---|
| `alert_helper/agents/` | The three agents |
| `alert_helper/judge.py` | The judge |
| `alert_helper/safety.py` | The safety check |
| `alert_helper/pipeline.py` | How the steps connect, and the final decision |
| `alert_helper/chat.py` | The chat assistant |
| `alert_helper/config.py` | Models, thresholds and limits |
| `data/policy.txt` | The policy everything is checked against |
| `evaluate.py` | Measures quality and writes `results.md` |
| `tests/` | 24 automatic tests |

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

### Email settings

Add `RESEND_API_KEY` and `ALERT_EMAIL_TO` as Edge Function secrets in Supabase. Optional:
`ALERT_EMAIL_FROM` (needs a domain verified in Resend) and `DAILY_EMAIL_LIMIT`.

## Run it

    python run_web.py                    # the website, at http://localhost:8000
    python run_pipeline.py --limit 5     # a table in the terminal
    python run_pipeline.py --id A013     # one alert with full details
    python evaluate.py                   # measure quality, writes results.md
    python evaluate.py --chat-only       # only repeat the chat test
    pytest                               # test the safety rules, no OpenAI needed
