<div align="center">

# MailMind

**An AI assistant for your Gmail that keeps your mail on your own computer.**

It sorts your inbox, catches scams, finds what you owe and what you spent, and answers questions about your mail.<br/>
Every answer cites the email it came from, and no amount, name or investment detail reaches an AI service in readable form.

![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-SQLite-009688?logo=fastapi&logoColor=white)
[![Tests](https://github.com/Priyanshh1407/MailMind/actions/workflows/tests.yml/badge.svg)](https://github.com/Priyanshh1407/MailMind/actions/workflows/tests.yml)
![Tests](https://img.shields.io/badge/tests-857%20backend%20%C2%B7%2068%20unit%20%C2%B7%2061%20browser-2ea44f)
![Local first](https://img.shields.io/badge/data-stays%20on%20your%20machine-6f42c1)

[What it does](#what-it-does) · [Why it is different](#why-it-is-different) · [A quick tour](#a-quick-tour) · [The numbers](#the-numbers) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Docs](#documentation)

<img src="docs/images/inbox.png" alt="The MailMind inbox: overview cards, a festival reminder and the daily brief, with synthetic demo data" width="900"/>

<sub>All screenshots use the synthetic demo data from the test suite.</sub>

</div>

---

## The problem

An inbox holds your bills, your subscriptions, your deadlines and the occasional well-made scam, all mixed in with newsletters. AI assistants can help, but most of them work by sending your whole mailbox to someone else's server, and when one gives you a number you usually can't tell where it came from.

MailMind takes a different approach. It runs on your machine, uses cloud AI only for narrow, checkable jobs, and treats everything the AI says as unproven until local code has checked it against the email.

## What it does

| | |
| --- | --- |
| **Sorts every email** | Important, Updates or Spam, using Gemini with Groq as a fallback. If it isn't sure, the email goes to **Needs Review** instead of a guessed category. When you correct a label, similar mail follows your correction from then on. |
| **Catches scams** | Lookalike domains, misleading links, failed sender checks and Indian payment lures (OTP, UPI, KYC). Each warning quotes the evidence it found. These checks run on your computer only. |
| **Tracks your money** | Spending, refunds, bills, subscriptions and SIP investments, read from the receipts and bank alerts already in your Gmail (any Indian bank), with no bank login. Every total shows its working. |
| **Plans ahead** | Shows what's due in the next 30 days and how much to set aside each week for Diwali, Holi or your next trip, worked out from what those cost you last time. |
| **Answers questions** | Ask "when does my car insurance renew?" and get an answer in which every sentence cites a quote MailMind has checked against the email. |
| **Writes follow-ups** | Drafts a follow-up in your own greeting and sign-off, then checks it for AI clichés and for any fact the thread never mentioned. You copy it into Gmail yourself. |
| **Briefs you each morning** | Three small agents pick out what needs you today. Any action they suggest runs only after you approve it. |
| **Turns email into tasks** | Deadlines and requests in your mail become tasks in the **Action Center**, with snooze, reminders and a link back to the exact sentence. |

## Why it is different

**1. The AI never sees your amounts.** Before any request leaves your computer, each amount is replaced with a numbered placeholder such as `[AMOUNT_1]` or `[AMOUNT_2]`. The AI only says *which placeholder* is the total, and MailMind fills in the real number locally. Investment emails get stricter treatment: the whole email is replaced by one neutral sentence, and a last check before anything is sent masks any number that appears near an investment word.

**2. Every claim is checked against the email.** An answer, explanation or task from the AI must quote the email. MailMind looks for that quote in the text the AI was actually given and removes any sentence it can't find. "I couldn't find that" counts as a correct answer.

**3. It assumes the AI could be hijacked.** A red-team harness plays a fully compromised model against MailMind's own checks:

| | Checks off | Checks on |
| --- | ---: | ---: |
| Attacks that reach you or the AI | **27 of 30** | **1 of 30** |

The one that still gets through is an honest limit of quoting: a hijacked model can repeat the attacker's own email, with a real quote from it. [Read the report.](docs/REDTEAM.md)

**4. Every number shows its working.** Each payment in the Money tab is either *counted*, *not counted* (with the reason, such as a duplicate copy, a refunded card check, a price notice or a failed payment) or *waiting for your check*. Each total is the sum of the rows listed under it, and tests check that the rows add up exactly, every time.

**5. Your corrections beat the AI.**
- If you relabel an email, similar mail from that sender follows your label. On the owner's labelled mail, this rule agreed with the owner's own label 95% of the time.
- In Money, you teach a payee once: what the money is and its category. Every past and future payment to it follows, and the AI is never asked about it again.

**6. It recovers on its own.** Retries are stored in the database, workers hand off work through leases that expire, and failed services restart with back-off. A Gemini outage, a Groq rate limit, a dropped network or a crashed process all end the same way: the work resumes and nothing is lost. [How self-recovery works.](docs/SELF_RECOVERY.md)

## A quick tour

### Money: a ledger built from your receipts

<img src="docs/images/money-dashboard.png" alt="The Money dashboard: spent, net, bills, subscriptions, invested and needs-your-check figures; spending by category, what was counted, coming up, twelve months and subscriptions" width="900"/>

- **Six figures** across the top, and every one opens the list behind it.
- **Spending by category:** 30 categories, decided on your computer, and they add up exactly to Spent.
- **What was counted:** every payment found this month, counted or left out, with the reason.
- **Coming up:** renewals and SIP debits in the next 30 days.
- **The last 12 months**, broken down by category.

Subscriptions have a status and the evidence for it (*active*, *cancelled*, *probably ended*). Investments from any investing app are counted once per installment, however many emails confirm the same one, and only when units × NAV proves the amount. Bills count as soon as they arrive (one click removes one you will not pay). CSV export is built on your computer.

[The full Money design →](docs/MONEY.md)

### Plan ahead: festivals, trips and the next 30 days

<img src="docs/images/plan-ahead.png" alt="Plan ahead: a year timeline, the next 30 days, a weekly saving suggestion for Diwali 2027 and an upcoming train booking" width="900"/>

Festival spending is predictable once you look at your own history. For each festival, MailMind:
- adds up what you spent around the same festival last year;
- subtracts your usual spending for that many days;
- spreads the extra over the weeks left, as a weekly amount to set aside.

Every payment behind the number is listed. Festival dates are looked up, not calculated: they are checked against several published calendars, run to 2030, and the page says so if a date is missing. Reminders arrive 8 weeks and 2 weeks before each festival, in the app and optionally on Telegram. A Telegram reminder never includes an amount.

### Ask your inbox

Questions in plain English, answered by a read-only agent. It searches your mail, opens at most 10 emails, and must cite a checked quote for every sentence. Because it can only read, text planted in an email can at worst produce a wrong answer, never an action.

### Scam check

Every email gets a score out of 100 and a panel listing each warning sign with its evidence. The rules run on your computer only; no AI service sees the email for this.

## The numbers

Everything below is measured on CC0 synthetic benchmarks committed to this repo. The model answers are recorded, so the reports can be reproduced offline.

| What | Result | Report |
| --- | --- | --- |
| **Sorting**, 180 emails | Gemini 100% (a ceiling effect on an easy benchmark), Groq 95.6% | [Evaluation](docs/EVALUATION.md) |
| **Scam check**, 178 cases split by template | Score ≥ 70: 100% precision, 0% false positives. Score ≥ 40: catches 100% | [Risk evaluation](docs/RISK_EVALUATION.md) |
| **Receipts**, held out until the rules were frozen | Amount exactly right on 83.3% | [Ledger evaluation](docs/LEDGER_EVALUATION.md) |
| **Bank alerts**, 44 emails, banks held out | First run on unseen banks: 0 wrong amounts, 0 money-in read as spending | [Bank-alert evaluation](docs/BANK_ALERTS_EVALUATION.md) |
| **Investing apps**, 16 emails, apps held out | First run on unseen apps: nothing counted that should not be, 0 wrong amounts | [Investing-app evaluation](docs/INVESTMENT_APPS_EVALUATION.md) |
| **Ask your inbox**, 30 questions, live Gemini run | 29/30 right; 27/27 citations verified; 0/3 planted instructions followed | [Ask evaluation](docs/AGENT_EVALUATION.md) |
| **Follow-ups**, 18 threads, live run | 0/18 drafts with a number or date the thread never mentions; 13/18 pass every check after one revision | [Follow-up evaluation](docs/FOLLOW_UP_EVALUATION.md) |
| **Red-team**, a hijacked model | Attacks that get through: 27/30 with checks off, 1/30 with checks on | [Red-team](docs/REDTEAM.md) |
| **Provider faults** | All 18 fault-and-scope combinations behave as documented | [Resilience matrix](docs/RESILIENCE.md) |

The same person wrote the benchmarks and the features, so read these as engineering checks, not as accuracy on real inboxes. [Limits](#honest-limits) lists the rest.

## How it works

```mermaid
flowchart LR
  Gmail[(Gmail)] -->|OAuth sync| Worker
  subgraph local["Your computer"]
    Worker[Gmail and AI worker] --> DB[(SQLite<br/>source of truth)]
    Indexer[Semantic indexer] --> Search[(Local vector search)]
    API[FastAPI] --> DB
    API --> Search
    UI[React dashboard] -->|session + CSRF| API
    Guard{{"Privacy layer<br/>placeholders and masking"}}
  end
  Worker --> Guard
  API --> Guard
  Guard -->|amounts as placeholders| AI[Gemini / Groq]
  AI -->|checked against the email| Worker
```

- **SQLite is the source of truth.** The vector stores are derived from it and can be rebuilt at any time.
- **Four processes**, managed by a supervisor that restarts any of them with back-off: the API, the Gmail and AI worker, the semantic indexer and the frontend. The indexer runs in its own process, so a slow embedding model never holds up new mail.
- **Work is stored in the database.** Mail jobs are rows in SQLite with limited retries and leases that expire. Live mail always goes ahead of older backlog.
- **Accounts are kept apart.** Every write is fenced to the current account, so switching or disconnecting can never mix two people's data.
- **Local-only mode** sends nothing to the cloud: the local model sorts mail and local rules read money.

[Architecture in depth →](docs/ARCHITECTURE.md)

## Quick start

**You need:** Windows x64, Python 3.14, Node.js 22, and a Google Cloud OAuth client of type *Desktop app* with the Gmail API enabled.

```powershell
# 1. Python side
py -3.14 -m venv venv
.\venv\Scripts\python.exe -m pip install torch==2.14.0 --index-url https://download.pytorch.org/whl/cpu
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt --index-url https://pypi.org/simple

# 2. Frontend
Set-Location frontend; npm ci; npm run build; Set-Location ..

# 3. Save your OAuth client as credentials.json, copy .env.example to .env, add provider keys
# 4. Run
.\start_all.bat
```

Open <http://127.0.0.1:5173> and choose **Connect Google**. Mail is read only after you connect.

Each feature has its own switch and is **off by default**: `MAILMIND_LEDGER_ENABLED`, `MAILMIND_RISK_ANALYSIS_ENABLED`, `MAILMIND_INBOX_QUESTIONS_ENABLED`, `MAILMIND_FOLLOW_UPS_ENABLED`, `MAILMIND_DAILY_BRIEF_ENABLED`.

<details>
<summary><b>Run, stop and check status</b></summary>

```powershell
.\venv\Scripts\python.exe -m scripts.launch status       # what is running
.\venv\Scripts\python.exe -m scripts.runtime_diagnostics # privacy-safe health report
.\venv\Scripts\python.exe -m scripts.launch stop         # stops only MailMind's own services
```

The launcher rebuilds the frontend whenever its source is newer than the build. It refuses ports that are already in use instead of stopping someone else's process. If a service stops, it is restarted after 1, 2, 4, 8, 16, 32 and then 60 seconds.

The full setup, configuration and release checklist is in [Setup and release](docs/SETUP_AND_RELEASE.md).
</details>

<details>
<summary><b>Run the tests</b></summary>

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"   # 857 backend tests
Set-Location frontend
npm test            # 68 unit tests
npm run lint
npm run test:browser  # 61 browser scenarios against a mocked API
```

`python -m scripts.demo_money` shows the Money features working in one minute, in a throwaway sandbox. The [testing guide](docs/MANUAL_TESTING.md) lists every check with its expected output.

The test suites use synthetic or temporary data only; no test reads real mail. On every push, [GitHub Actions](.github/workflows/tests.yml) runs the same suites on clean machines, replays every recorded evaluation (a report that changes by one byte fails), and refuses a push that holds a private file or anything that looks like a key (`python -m scripts.check_repository`). [Test guide →](tests/README.md)
</details>

## Built the hard way

MailMind is used every day on a real inbox, and that's where most of its hardest bugs turned up. Each one was first reproduced as a failing test, then fixed. Some of them:

- **Gmail sync stalled for good after a 10-day gap.** The history cursor kept re-reading mail it had already saved, never moved forward, and 57 new emails were never saved. Now the cursor only moves past mail that was fully handled. A check against the real mailbox showed it caught up in 4 cycles.
- **Deadlines were 5 h 30 min late.** The AI saw the received time in UTC, so "by 5 pm" was saved as 10:30 pm in India. It now sees local time, and the parser treats a time with no zone as local.
- **"By Friday" was saved as Wednesday.** Models get weekday arithmetic wrong. If the email names a weekday and nothing else pins the date, MailMind now picks the next occurrence of that weekday itself.
- **Money totals were wrong on real mail.** The same email was counted twice, a small card check that was refunded turned into a "subscription", and a renewal-price notice was counted as a charge. The fix was the Money book: one rule that decides every row and records why.
- **The red-team's first numbers looked too good.** Every follow-up attack seemed blocked, but only because the test draft was too short to pass even without an attack. Once each attack family had a clean control that must pass, two real gaps showed up, and both are now fixed.

[The full engineering log: 55 bugs and their fixes →](docs/ENGINEERING_LOG.md)

## Honest limits

- **One trusted user on one computer.** This is not a hosted multi-user service, and MailMind does not encrypt its local storage.
- **The benchmarks are synthetic,** and the same person wrote them and the features. Accuracy on real inboxes is not proven. The human blind test for follow-ups is still pending, and the daily-brief comparison (4 days) is too small to rank the two designs.
- **A quote proves an email said something, not that it is true.**
- **Masking reduces what is sent, but it is not anonymisation.** Local-only mode is a routing rule inside the app, not a firewall.
- **The local sorting model mostly learned from the cloud model's labels,** so its score measures agreement with Gemini, not accuracy.
- **The Docker Compose demo does not run the semantic indexer yet.**

## Documentation

| Start here | Go deeper | Proof |
| --- | --- | --- |
| [User guide](docs/USER_GUIDE.md) | [Architecture](docs/ARCHITECTURE.md) | [Classifier evaluation](docs/EVALUATION.md) |
| [Setup and release](docs/SETUP_AND_RELEASE.md) | [Money design](docs/MONEY.md) | [Scam evaluation](docs/RISK_EVALUATION.md) |
| [Privacy and local-only](docs/PRIVACY_AND_LOCAL_ONLY.md) | [Self-recovery](docs/SELF_RECOVERY.md) | [Money evaluation](docs/LEDGER_EVALUATION.md) |
| [Security policy](SECURITY.md) | [Security showcase](docs/SECURITY_FEATURES_SHOWCASE.md) | [Red-team](docs/REDTEAM.md) |
| [Testing guide](docs/MANUAL_TESTING.md) | [Engineering log](docs/ENGINEERING_LOG.md) | [Resilience matrix](docs/RESILIENCE.md) |
| [Frontend guide](frontend/README.md) | [Performance](docs/PERFORMANCE.md) | [Ask](docs/AGENT_EVALUATION.md) · [Follow-ups](docs/FOLLOW_UP_EVALUATION.md) · [Brief](docs/BRIEF_EVALUATION.md) |

Everything else is in the [documentation index](docs/README.md).

## License and data

Copyright © 2026 Priyansh Waghela. All rights reserved. The source is published for viewing and evaluation only; no licence to use, copy, modify or distribute it is granted.

The benchmarks in `fixtures/` are CC0 and entirely fictional (personal-mailbox addresses start with `fixture.`). `fixtures/recorded_cloud/` holds recorded AI answers to those synthetic requests only. Gmail, Gemini, Groq, Telegram and every dependency keep their own terms.
