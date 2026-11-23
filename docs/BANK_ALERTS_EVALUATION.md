# Bank alerts: evaluation

MailMind reads transaction alerts from any Indian bank with **one reader** (`src/bank_alerts.py`), not one parser per bank layout. This page shows how it was measured and what the numbers do and do not prove.

```powershell
.\venv\Scripts\python.exe -m scripts.evaluate_bank_alerts            # both splits
.\venv\Scripts\python.exe -m scripts.evaluate_bank_alerts --details  # every mismatch
```

## The benchmark

`fixtures/bank_alerts_benchmark/` (CC0) holds **44 synthetic alert emails**. Every name, account ending, payment address and reference in them is invented.

- **Where the layouts come from:**
  - **HDFC UPI layout:** real alerts the owner shared (from a relative's account). Only the structure was kept; every value was replaced.
  - **ICICI, SBI, SBI Card, Axis and Kotak:** wordings from public descriptions in an open-source parser ([akhilnarang/bank-email-parser](https://github.com/akhilnarang/bank-email-parser), MIT licence), rewritten with new values.
  - **Yes Bank and IDFC FIRST:** written without any tuning case at all.
- **What the set covers:**
  - UPI out and in, card spends and reversals, NEFT, IMPS, auto-debits (NACH and e-mandate), ATM withdrawals, refunds, salary credits, declined payments and card bill payments;
  - label-and-value "card" layouts (Axis), tables (SBI debit card) and inline labels (HDFC reversal);
  - offers, statements, a lookalike sender domain and two senders that fail SPF and DMARC.
- **The two splits:**
  - **Tuning (24): HDFC and ICICI.** The reader was built and adjusted only on these.
  - **Held out (20):** Kotak, SBI, SBI Card, Axis, Yes Bank, IDFC FIRST and a lookalike sender.
- **Frozen first.** The benchmark was committed (`0c9147d`) **before the reader existed**, so the held-out cases could not shape it.

## What matters

| Error | Why it matters | Allowed |
| --- | --- | --- |
| A wrong amount | It silently changes a total | **Never** |
| Money in read as money out (or the reverse) | It counts a salary as spending | **Never** |
| An offer, statement or fake sender counted | It invents spending | **Never** |
| A fact reported missing | The alert waits in **Needs your check** | Always allowed |

## Results

### First run on the held-out banks (the honest number)

This is the first and only run before any fix, on banks the reader had never seen:

| | Result |
| --- | --- |
| Emails classified correctly (alert or not) | 19 / 20 |
| Wrong amounts | **0** |
| Wrong direction / money in read as out | **0 / 0** |
| Sender check (SPF/DMARC) right | 17 / 17 |
| Amount, currency, method, date, reference | 17 / 17 each |
| Payee | 16 / 17 |
| Account ending | 14 / 17 |

**What it got wrong:**

| Miss | Cause |
| --- | --- |
| The SBI debit-card **table** was not recognised as an alert | Its label `Amount (INR):` has a bracket before the colon |
| 3 account endings were missed (Axis) | "Card No.**.** XX8818" and "A/c no**.** XX9702": the full stop after "No" stopped the search |
| 1 payee read as "UPI payment to BHARTI AIRTEL LTD" (IDFC) | The words before the name were kept |

**Fixes:** I fixed all three with general rules: labels may end in `)` or `.`, a full stop after "No" is allowed, and the words "UPI payment to" are removed from the front of a payee name. None of the fixes names a bank.

### After those fixes

| Split | Emails classified correctly | Wrong amounts | Wrong direction | Every field right |
| --- | --- | --- | --- | --- |
| Tuning | 24 / 24 | 0 | 0 | 21 / 21 alerts |
| Held out | 20 / 20 | 0 | 0 | 18 / 18 alerts |

Because the held-out cases were looked at to make those fixes, **the second held-out line is no longer a test on unseen banks.** The first run above is the honest measure of how the reader handles a bank it has never seen.

## Safety checks beyond the benchmark

These are covered by `tests/test_bank_alerts.py` and `tests/test_bank_alert_money.py`:

- **Never treated as the amount:** helpline numbers, banners, balances, credit limits, minimum dues and offers.
- **Never guessed:**
  - two different amounts in one sentence;
  - a status word the reader does not know (for example "ON HOLD");
  - a date more than 60 days from the email's arrival.

  Each of these is reported as missing.
- **The sender name proves nothing.** The bank is recognised by its domain only. "HDFC Bank <alerts@gmail.com>" and lookalike domains are rejected; any `.bank.in` domain counts, because only RBI-regulated banks can register one.
- **No AI provider sees a bank alert.** The Money scan reads every bank email on this computer. An alert that cannot be proved goes to **Needs your check**; it is never sent to a provider.

## Limits

- **All 44 emails are synthetic.** The owner's own mailbox has no bank alerts, so the reader has not yet met a real one end to end. The HDFC layout is real in structure only.
- **One author.** The same person wrote the benchmark and the reader. The held-out split limits how much the reader could be fitted to the test, but it does not remove that bias.
- **Banks change their wording.** A new wording that the shared words do not cover is reported as missing (Needs your check), not misread. Each such case should be added to the benchmark when it is found.
