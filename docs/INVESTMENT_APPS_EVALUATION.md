# Investing apps: evaluation

Every Indian investing app and fund house confirms a mutual-fund purchase with the same facts:
- the fund;
- the amount;
- the units allotted;
- the NAV;
- the date.

MailMind reads them with **one generic reader** (`parse_app` in `src/investments.py`) instead of one reader per app. An installment is counted only when **units × NAV equals the amount**:
- **No units or NAV given:** the purchase is listed but not added.
- **The numbers do not agree:** the email is reported, never counted.
- **Orders, redemptions, offers and newsletters** are never treated as installments.

```powershell
.\venv\Scripts\python.exe -m scripts.evaluate_investment_apps            # both splits
.\venv\Scripts\python.exe -m scripts.evaluate_investment_apps --details  # every mismatch
```

## The benchmark

`fixtures/investment_apps_benchmark/` (CC0): **16 invented confirmations**, written in the common shape these emails take; no real email was copied.

- **Tuning (7): Groww and Kuvera.** Each case is one of:
  - a confirmed SIP;
  - an order placed;
  - an offer;
  - a units × NAV mismatch;
  - a redemption;
  - a purchase with no units.
- **Held out (9):** Zerodha Coin, Paytm Money, ET Money, INDmoney, Upstox, a fund house confirming the same installment as a Groww email, and a Groww email that failed SPF and DMARC.
- **Frozen first:** the set was committed (`922bfea`) **before the reader was written**.

## Results

| Split | Right | Counted when it should not be | Wrong amounts | Installments missed |
| --- | --- | --- | --- | --- |
| Tuning, first run | 7 / 7 | 0 | 0 | 0 |
| Held out, first run | 8 / 9 | 0 | 0 | 0 |
| Held out, after fixing the scorer | 9 / 9 | 0 | 0 | 0 |

**The one first-run miss was the scorer, not the reader.** The fund house's email and the Groww email were correctly read as **one** installment with two proofs. The scorer expected the Groww email to be listed first, but either order means "counted once". The scorer now checks that both emails sit on the same installment; the reader was not changed.

## On real mail

The owner's real investment emails (a distributor's statement and fund-house confirmations) were run through the old and the new reader. The results were identical: the same 45 installments and the same Invested total for every month. Only that comparison was looked at, never the amounts.

## Limits

- **Synthetic emails, one author.** The held-out split limits fitting to the test, but the wording is still the author's idea of what these apps send.
- **Only known senders are read.** An app must be on the list of investment senders (`INVESTMENT_SENDERS` in `src/investment_privacy.py`, 30+ platforms and 40+ fund houses). An app that is not listed is not read.
- **An app that gives no units or NAV** can never be proved, so its purchases stay listed and are not added. This is deliberate.
