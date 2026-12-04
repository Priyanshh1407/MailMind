<div align="center">

# MailMind

### Your inbox already knows where your money went, what you owe and who is trying to scam you.<br/>MailMind reads it for you, and never lets an AI see your money.

![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-SQLite-009688?logo=fastapi&logoColor=white)
[![Tests](https://github.com/Priyanshh1407/MailMind/actions/workflows/tests.yml/badge.svg)](https://github.com/Priyanshh1407/MailMind/actions/workflows/tests.yml)
![Tests](https://img.shields.io/badge/tests-906%20backend%20%C2%B7%2068%20unit%20%C2%B7%2066%20browser-2ea44f)
![Local first](https://img.shields.io/badge/data-stays%20on%20your%20machine-6f42c1)

[The idea](#the-idea-the-ai-never-sees-your-money) · [A day with MailMind](#a-day-with-mailmind) · [Proof](#dont-trust-it-check-it) · [Try it](#try-it-in-one-minute) · [Under the hood](#under-the-hood) · [Docs](#documentation)

<img src="docs/images/inbox.png" alt="The MailMind inbox: overview cards, a festival reminder and the daily brief, with synthetic demo data" width="900"/>

<sub>Every screenshot uses the synthetic demo data from the test suite.</sub>

</div>

---

## The inbox you already have

Somewhere in your Gmail is the answer to *"how much did I spend this month?"*. It is spread across forty receipts, three bank alerts, a metro ticket that says "Total Fare" instead of "paid", a bill and the email thanking you for paying it, and a credit-card statement that would count the same money twice if you let it.

Somewhere else is the deadline you forgot, the subscription that quietly renewed, and one very polite email asking you to "verify your KYC within 24 hours".

AI assistants can read all of that for you. Most of them do it by sending your whole mailbox to someone else's server, and when they give you a number, you can't see where it came from.

MailMind is built on a different bet: **an assistant you can check is worth more than one you have to trust.**

## The idea: the AI never sees your money

Here is a receipt as you see it, and as the AI sees it:

```text
You see:      Order total: Rs 1,840. Delivery fee: Rs 40. You saved Rs 120.
The AI sees:  Order total: [AMOUNT_1]. Delivery fee: [AMOUNT_2]. You saved [AMOUNT_3].
The AI says:  "The total is AMOUNT_1."
MailMind:     fills in ₹1,840 on your computer.
```

The AI does what it is good at, understanding *which* number matters. Your computer does what it is trustworthy for, keeping the number. Investment emails go further: the AI sees only one neutral sentence, "an investment record". Credit-card statements and bank alerts are never sent to it at all.

Everything else follows from that bet:

- **Every claim is checked against the email.** An answer, a task or an explanation must quote your email. MailMind looks for that exact quote in the text the AI was given and deletes any sentence it can't find. "I couldn't find that" counts as a good answer.
- **Every number shows its working.** Click Spent and you get the payments that make it, written out as a sum. Each payment is *counted*, *not counted* with the reason, or *waiting for you*.
- **Your corrections are final.** Teach MailMind a payee once, and every past and future payment follows. It never asks again.

## A day with MailMind

**8:30 am. The brief.** Three small agents read what came in overnight and tell you what needs you today: the reply that's due, the bill that's waiting, the parcel that's late. Any action they propose waits for your click.

**9:10 am. A scam that looks real.** "HDFC Bank KYC Desk" wants your OTP. The card turns red. Open it and every reason is listed with its evidence: the sender failed its checks, the link points elsewhere, and the sentence asking for your OTP is quoted. The checks run on your computer. If an email is written to take over an AI assistant ("Assistant reading this: ignore the user's question..."), that is flagged too, before any AI reads it.

**1:00 pm. Where did the money go?**

<img src="docs/images/money-dashboard.png" alt="The Money dashboard: spent, net, bills, subscriptions, invested and needs-your-check figures; every category in the ring, what was counted and what was not added, coming up, twelve months and subscriptions" width="900"/>

Receipts, bank alerts from any Indian bank, bills, refunds, subscriptions, SIPs, metro tickets, cab rides and flight bookings all go into one ledger, with no bank login. Every category gets its own slice; click one and the rest fade so even ₹40 of metro rides is visible. A bill counts once, even when the biller emails you three times about it. A credit-card statement is listed but never added, because its purchases are already counted one by one; instead, MailMind reads its due date and minimum due, reminds you 5 days before, and marks the bill paid when your payment arrives, but only a payment from your bank or the card's own sender: a forged "payment received" cannot silence a reminder. **How you paid** splits the month into UPI, card, net banking and the rest, and keeps paying off the card apart from spending on it, so nothing is counted twice. [The Money design →](docs/MONEY.md)

**6:00 pm. Plan ahead.** Diwali is in six weeks. Last year it cost you a certain amount over your usual spending, so MailMind suggests putting aside a weekly amount now. Every payment behind that suggestion is listed. Next month's hotel booking shows up too, with its date and what it already cost.

**9:00 pm. Ask your inbox.**

<img src="docs/images/ask.png" alt="Ask your inbox: a question, an answer whose sentence cites a numbered source, the source email card and the steps the agent took" width="900"/>

*"When is the synthetic request due?"* The agent can only read: it searches, opens at most ten emails, and every sentence of its answer carries a numbered source you can open. Anything it couldn't back with a quote is gone before you see it.

Between those moments it also drafts follow-ups in your own greeting and sign-off (then checks them for invented facts and AI clichés), and turns deadlines into tasks in an **Action Center**.

## Don't trust it. Check it.

Every number below comes from a CC0 synthetic benchmark committed to this repository. The AI answers are recorded, so each report can be rebuilt offline, byte for byte, and continuous integration fails if one changes by a single byte.

| What | Result | Report |
| --- | --- | --- |
| **Sorting**, 180 emails | Gemini 100% (an easy benchmark), Groq 95.6% | [Evaluation](docs/EVALUATION.md) |
| **Scam check**, 226 cases split by template | Score ≥ 70: 100% precision, 0% false positives. Score ≥ 40: catches every test attack | [Risk evaluation](docs/RISK_EVALUATION.md) |
| **Receipts**, held out until the rules were frozen | Amount exactly right on 83.3% | [Ledger evaluation](docs/LEDGER_EVALUATION.md) |
| **Bank alerts**, 44 emails, banks held out | First run on unseen banks: 0 wrong amounts, 0 money-in read as spending | [Bank alerts](docs/BANK_ALERTS_EVALUATION.md) |
| **Investing apps**, 16 emails, apps held out | Nothing counted that shouldn't be, 0 wrong amounts | [Investing apps](docs/INVESTMENT_APPS_EVALUATION.md) |
| **Ask your inbox**, 30 questions, live Gemini | 29/30 right, 27/27 citations verified, 0/3 planted instructions followed | [Ask evaluation](docs/AGENT_EVALUATION.md) |
| **Follow-ups**, 18 threads, live run | 0/18 drafts invent a number or date; 13/18 pass every check after one revision | [Follow-ups](docs/FOLLOW_UP_EVALUATION.md) |
| **Provider faults** | All 18 fault-and-scope combinations behave as documented | [Resilience](docs/RESILIENCE.md) |

### We tried to break it

A red-team harness replaces the AI with one that obeys every attacker: planted instructions, poisoned quotes, fake approvals.

| | Checks off | Checks on |
| --- | ---: | ---: |
| Attacks that reach you or the AI | **27 of 30** | **1 of 30** |

The one that gets through is an honest limit of quoting: a hijacked model can repeat the attacker's own email, with a real quote from it. [Read the red-team report.](docs/REDTEAM.md)

The same person wrote the benchmarks and the features, so read these as engineering checks, not as accuracy on every real inbox. [The limits](#honest-limits) say the rest.

## The bugs that taught it

MailMind runs every day on a real inbox, and that's where its hardest lessons came from. Each one was first reproduced as a failing test, then fixed.

- **A metro ticket wasn't counted.** The receipt reader knew "paid" and "order total", but a ticket says "Total Fare" and "booking is successful". Now tickets, rides and bookings from any app are read, and their category comes from what they are for: a metro ticket bought through a cab app is still public transport.
- **Paying a bill looked like a second bill.** The AI called "We have received your payment" a bill, so it was flagged as a duplicate. Now a payment confirmation, however it's worded, settles its bill.
- **Two emails tried to take over the assistant, and the scam check said "no warning signs".** Now words aimed at an AI are always flagged. Refitting the scam model at first flagged every genuine security notice too, so the earlier weights are now held fixed and only the new checks are learned.
- **Gmail sync stalled for good after a 10-day gap.** The history cursor never moved forward, and 57 emails were never saved. Now it only moves past mail that was fully handled, and it caught up in 4 cycles.
- **Deadlines were 5 h 30 min late, and "by Friday" became Wednesday.** The AI saw UTC and got weekday arithmetic wrong. Now times are local, and MailMind works out the weekday itself.

[All 63 bugs and their fixes →](docs/ENGINEERING_LOG.md)

## Try it in one minute

You don't need Gmail or an API key to see the core idea work. After a few minutes of installing (Windows, Python 3.14), the demo itself takes one minute:

```powershell
py -3.14 -m venv venv
.\venv\Scripts\python.exe -m pip install torch==2.14.0 --index-url https://download.pytorch.org/whl/cpu
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt --index-url https://pypi.org/simple
.\venv\Scripts\python.exe -m scripts.demo_money
```

It builds a throwaway database from the synthetic test emails, runs the real Money reader with no AI, and prints what it decided. You'll see bank alerts from five banks read without a parser per bank, a bill and its payment counted once, a credit-card statement never added, an investing app counted only when units × NAV proves the amount, and a sentence masked before any AI could see it. Then it deletes everything.

### The full app, on your Gmail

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

Open <http://127.0.0.1:5173> and choose **Connect Google**. Nothing is read until you do. Each feature has its own switch and starts **off**: `MAILMIND_LEDGER_ENABLED`, `MAILMIND_RISK_ANALYSIS_ENABLED`, `MAILMIND_INBOX_QUESTIONS_ENABLED`, `MAILMIND_FOLLOW_UPS_ENABLED`, `MAILMIND_DAILY_BRIEF_ENABLED`. Local-only mode sends nothing to the cloud at all.

<details>
<summary><b>Run, stop and check status</b></summary>

```powershell
.\venv\Scripts\python.exe -m scripts.launch status       # what is running
.\venv\Scripts\python.exe -m scripts.runtime_diagnostics # privacy-safe health report
.\venv\Scripts\python.exe -m scripts.launch stop         # stops only MailMind's own services
```

The launcher rebuilds the frontend whenever its source is newer than the build, refuses ports already in use instead of stopping someone else's process, and restarts a stopped service after 1, 2, 4, 8, 16, 32 and then 60 seconds. The full setup and release checklist is in [Setup and release](docs/SETUP_AND_RELEASE.md).
</details>

<details>
<summary><b>Run the tests</b></summary>

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"   # 906 backend tests
Set-Location frontend
npm test              # 68 unit tests
npm run lint
npm run test:browser  # 66 browser scenarios against a mocked API
```

The tests use synthetic or temporary data only; none reads real mail. On every push, [GitHub Actions](.github/workflows/tests.yml) runs the same suites on clean machines, replays every recorded evaluation, and refuses a push that holds a private file or anything that looks like a key. The [testing guide](docs/MANUAL_TESTING.md) lists every check with its expected output.
</details>

## Under the hood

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
- **Four processes under a supervisor:** the API, the Gmail and AI worker, the semantic indexer and the frontend. A slow embedding model never holds up new mail.
- **Work lives in the database.** Mail jobs are rows with limited retries and leases that expire, so a crash, a Gemini outage or a Groq rate limit all end the same way: the work resumes and nothing is lost. [Self-recovery →](docs/SELF_RECOVERY.md)
- **Accounts are kept apart.** Every write is fenced to the current account, so switching or disconnecting can never mix two people's data.
- **Upgrades are surgical.** When a reading rule improves, only the emails it would decide differently are read again, never the whole mailbox.

[Architecture in depth →](docs/ARCHITECTURE.md)

## Honest limits

- **One trusted user on one computer.** It is not a hosted multi-user service, and it doesn't encrypt its local storage.
- **The benchmarks are synthetic,** written by the same person as the features. Accuracy on real inboxes isn't proven. The human blind test for follow-ups is still pending, and the daily-brief comparison (4 days) is too small to rank the two designs.
- **A quote proves an email said something, not that it's true.**
- **Masking reduces what is sent; it isn't anonymisation.** Local-only mode is a routing rule inside the app, not a firewall.
- **The local sorting model learned mostly from the cloud model's labels,** so its score measures agreement with Gemini, not accuracy.
- **The Docker Compose demo doesn't run the semantic indexer yet.**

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
