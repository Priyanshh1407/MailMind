# Money in MailMind

The **Money** tab turns the receipts, bills, refunds, subscription and investment emails already in your Gmail into a ledger, without a bank login, a statement upload or an app on your phone. Every number shows its working, and nothing about your money leaves your computer in readable form.

This page is the full design. For how to use the tab, see the [user guide](USER_GUIDE.md#money); for the code, see [architecture](ARCHITECTURE.md).

Switched on with `MAILMIND_LEDGER_ENABLED=true`. The **Money** tab shows spending, refunds, bills due, top merchants and recurring charges from saved receipts, with the sentence each amount came from and an editable correction that rescans never overwrite.

**Every total shows its working.** One deterministic module, the Money book (`src/money_book.py`), gives every stored payment exactly one decision: *counted* (spent or refunded), *not counted* with its reason, or *needs your check*. Every total in the tab, in Ask and in the daily brief is the sum of the rows the book counts, and the tab lists them under **How these numbers were calculated**:

| Not counted, and why | Rule |
| --- | --- |
| Duplicate copy | Same merchant and amount within 2 days **and** the same order/transaction number, or the same email word for word. Different numbers are two real payments; no proof either way goes to *needs your check* |
| Card check, refunded | A charge of ₹2 or less refunded by the same merchant within 10 days; each refund pairs with the charge carrying its own order code |
| Price notice | A subscription email that states a price or future renewal ("will renew at ₹1,999/month") without saying money was taken |
| Failed or declined payment | The email says the payment was declined or failed |
| Credit-card statement | A card statement's total is never added: its purchases are counted one by one, and paying it is a transfer. Statements are read on this computer and never sent to an AI, so one is always listed (as not added, with its Total Amount Due, never the minimum due or a payment it mentions) whatever a provider would answer |
| Payment of a counted bill | A bill is counted when it arrives (`Don't count` removes one you will not pay). The later receipt or bank alert for the same amount and payee, within 45 days, is its proof, not a second payment |
| Investment / transfer | Mutual-fund units, SIPs, shares and deposits; moves between your own accounts and credit-card bill payments |
| Needs your check | Mail you sent yourself (a forward may repeat a counted payment), a quote that does not show the amount, a possible duplicate |
| Excluded by you | **Don't count** on any payment; **Undo my choice** reverses it, and totals recalculate on the next read |

**Invested** is a separate total, never added to spent (`src/investments.py`), and it is the only investment figure on the dashboard: the *What was counted* bar leaves investments out and points to it, because the payment list sees one email at a time and would show a single installment as if it were the month. Each fund is shown as its installments and how they add up ("2 SIP installments: ₹a + ₹b = ₹total"), so two installments of the same size are never read as one payment. It is read on this computer from investment confirmations, including mail sorted into Spam, and each installment is counted once however many emails confirm it, and only when its amount is proved.

Any platform is covered through the fund houses. Whichever app or distributor placed the order, the units are allotted by the fund house, and its registrar (CAMS or KFintech) or the fund house itself confirms them by email. A fund-house confirmation is counted on its own only when units × NAV equals the stated amount (allowing for units rounded to three decimals, stamp duty and paise). A distributor's own table is read by an adapter (one is built; others plug in the same way) and must add up to its printed total. A platform's order email ("SIP order placed") is an order, not an allotment, and is never counted. A confirmation in a layout no reader knows is listed for your check, never guessed, and a dividend declaration or other notice to every investor is ignored.

- the distributor's table is used only when its rows add up to the total printed in it;
- a fund house's own confirmation (often after stamp duty, a few paise less than the installment) becomes a second proof of the matching line (same folio, trade date within 3 days, amount within ₹1), not a second installment;
- a debit notice ("will be debited on <date>") is a schedule, never counted;
- the month is the trade date written in the email, not the day it was saved;
- a confirmation that states no amount is listed, not guessed; a month with fewer installments than the latest confirmed month says which funds have no confirmation; an email that failed sender authentication is never counted.

**A real investment confirmation sorted into Spam is flagged.** The Inbox card says it looks like a genuine confirmation from a known sender and asks you to check it before treating it as spam (Money counts it either way); one that claims to be from a fund house but failed the sender checks is called out as a possible scam. The Money tab lists how many investment records are in Spam.

**Any investing app, one reader** (`parse_app`). Whatever the app (Groww, Zerodha Coin, Kuvera, Paytm Money, ET Money, INDmoney, a fund house ...), a purchase confirmation states:
- the fund;
- the amount;
- the units allotted;
- the NAV;
- the date.

The reader finds each one by words these emails share. An installment is counted only when units × NAV equals the amount:
- **An amount without units and NAV** is listed, not added.
- **A mismatch** is reported.
- **Orders, redemptions and offers** are never installments.

An app's confirmation and the fund house's confirmation of the same installment (same fund house, amount within ₹1, within 3 days) are one installment with two proofs. Measured on a frozen synthetic benchmark with apps held out: see the [investing-app evaluation](INVESTMENT_APPS_EVALUATION.md).

**Investment mail never leaves the computer in readable form** (`src/investment_privacy.py`). There are two layers. First, Usual masking would still reveal which funds you hold, units, NAVs and dates, so before any provider call (sorting, its precedent examples, Ask, the daily brief, Money extraction) and before a Telegram alert, an email that records your investments is replaced by one neutral sentence such as "an investment transaction confirmation from a mutual fund registrar". It applies to mail from registrars, depositories, exchanges, distributors, investing platforms and fund houses that confirms a transaction, a statement or a debit, and to any email whose content reads like such a record (a forwarded statement). Marketing from those senders records nothing about you and is sent as usual, so it can still be sorted as promotional, and a scam promising returns is not a record, so it is still caught. The investment calculations never call a provider. Second, an exit guard (`guard_text`, `guard_payload`) runs on every request just before it goes to Gemini, Groq or Telegram, whatever path the text took: any number near an investment word (SIP, fund, folio, NAV, units, scheme...) becomes `[AMOUNT]` and any ISIN becomes `[ISIN]`. Fund names and the fact of an investment may go out; an investment amount never does. The CSV export keeps investment rows but writes their amount as `Hidden (investment)`.

## Bank alerts from any bank

`src/bank_alerts.py` reads transaction alerts with **one reader for every bank**, not one parser per layout. Whatever the wording, an alert states the same few facts, and each one is found by words banks share.

**The facts it looks for:**

| Fact | Found by |
| --- | --- |
| Amount | `Rs.`, `INR` or `₹` next to a number, in the sentence with the money word. A balance, limit, minimum due or offer is never the amount |
| Direction | **Out:** debited, spent, used, paid, withdrawn. **In:** credited, received, refund, reversal. A declined payment is not a transaction |
| Account or card | "account ending 1234", "Card XX5521", "A/c no. XX9702", a "Card No." label. Only the last digits are kept |
| Payee | The name in brackets after a payment address, a "Merchant Name" or "Sender" label, an "Info:" narration, or "towards / at / to payee / from" |
| Method | UPI, card, NEFT, IMPS, RTGS, auto-debit (NACH, e-mandate), ATM, cheque, net banking |
| Date and reference | Common Indian date formats, within 60 days of the email's arrival; UPI reference, UTR, RRN, transaction ID, authorisation code |

**It handles four layouts:** sentences, inline labels ("From Merchant: X Date Time: Y"), label lines ("Amount: Rs. 1,200.00"), and a label above its value (an HTML card turned into text).

**Before any of that, three checks:**
1. **The sender is a bank,** by domain only: a list of Indian banks, plus any `.bank.in` domain, since only RBI-regulated banks can register one. The display name proves nothing.
2. **The sender passed SPF and DMARC.** If not, the payment is shown as *Sender not verified* and never counted unless you count it.
3. **It states a money movement.** Offers and statements go to the receipt reader instead; a card statement becomes a bill.

**It never guesses.**
- Two different amounts in one sentence, an unknown status (for example "ON HOLD") or an unproved direction mean nothing is stored. The email appears in **Needs your check** as *a bank alert MailMind could not read*.
- No bank email is ever sent to an AI provider.

**What kind of money it is:**

| The alert shows | It becomes |
| --- | --- |
| Money in | A refund (refund, reversal), a card bill payment (a transfer), or **Money received**: listed under Money in, never part of spending |
| Money out to a fund house, broker, registrar or **Jio Platforms** | An investment |
| Money out to a wallet load (Amazon Pay balance, Paytm wallet ...) | **Wallet top-ups**, counted. What you buy from the wallet is counted too, and the card says the two can overlap |
| Money out to a name with no company words, by UPI or bank transfer | **Paid to people**, counted; change it once if it is a business |

**One payment, counted once.** A bank alert and a receipt for the same payment are merged when they have the same amount, are within 2 days, and name the same payee.
- With exactly one such receipt, the receipt is counted and the alert becomes its proof (*Same payment as a receipt*).
- With two possible receipts, you decide.
- Without a name match, nothing is merged: a real payment merged away would be worse than one shown twice.

**Bank payments to funds** are listed in Investments, each with the confirmed installment it pays for, but never added to Invested; only the fund's own confirmation is.

Measured on a frozen, synthetic 44-email benchmark with banks held out: on the first run on the unseen banks, 0 wrong amounts and 0 wrong directions. See the [bank-alert evaluation](BANK_ALERTS_EVALUATION.md).

## You teach it once; it never asks again

**Your rules come first.** The order is: your rule for the payee, then MailMind's built-in rules, then nothing. No AI provider is ever asked about a payee, so a mistake you correct cannot come back.

**What a rule can say:**
- the company name to show;
- what the money is: spending, an investment, a transfer between your accounts, or money received;
- its category.

**What counts as the same payee:**
- other spellings, including a name the bank cut short ("Jio Platforms Limite" is "Jio Platforms Limited");
- the payment address, matched on the part the bank did not mask ("********lity@okpayaxis").

**Where rules come from:**

| Where | What happens |
| --- | --- |
| **Teach MailMind** (inside Needs your check) | Each payee MailMind cannot place appears once, with its number of payments and total. **Save for every payment** sets a rule; **Skip, don't ask again** is remembered. The payee is never put in front of you again. Its payments are counted meanwhile, under Not categorised yet |
| **The category menu** on any payment | One choice applies to every payment from that payee. A not-spending category (Investments, Transfers to yourself, Credit-card bill payments) also makes every payment from it that kind of money, and a spending category undoes that |
| **My rules** (under Transactions) | Every rule, what it covers, and **Undo** |

**Values learned for masking** (`src/learned_masks.py`). The reader also remembers values that must never reach an AI provider:
- transaction references and UTRs;
- the names of people you paid or who paid you;
- unmasked payment addresses;
- investment payees.

They are applied at the final check before every request to Gemini, Groq or Telegram:
- references become `[REFERENCE]`;
- people become `[PERSON]`;
- numbers near an investment payee (for example Jio Platforms) become `[AMOUNT]`, as numbers near "SIP" or "fund" already do.

They are stored on this computer and deleted with the account.

**What the money was spent on** (`src/spending_categories.py`). Every payment gets one of 30 categories (food and dining, food delivery, groceries, fuel, rent, utilities, cabs, travel, shopping, entertainment and subscriptions, medical, EMIs, insurance, taxes and more; alcohol counts as food and dining), decided on this computer with the reason shown: your choice for that merchant first (one choice applies to every past and future payment from it and can be undone), then the payment's kind (investments, transfers to yourself and credit-card bill payments are never spending), then a directory of common Indian merchants matched as whole words, most specific first ("Swiggy Instamart" is groceries, "Swiggy" is food delivery, "Apollo Tyres" is not a pharmacy). A ticket, ride or booking takes its category from what it is for, whichever app or operator sold it: a metro, local-train or city-bus ticket, pass or card recharge is **Public transport** (a metro ticket from ixigo, Rapido, Paytm, Uber or the metro itself), a cab, auto or bike-taxi ride is **Cabs and auto**, and a train, flight, hotel or long-distance bus booking is **Travel**. That applies when the seller sells trips or a bit of everything (booking, cab, payments and shopping apps, or an unknown seller); a seller that is clearly something else keeps its category ("booking hotels" in a course title is not a stay). Tickets are read like receipts: "Total Fare" and "booking is successful" count as a payment, a bare "Trip fare" never beats the "Total", and fare offers stay out (`tests/test_ticket_receipts.py`, 30 synthetic emails from 26 senders). Anything else is shown as **Not categorised yet** with its total, never hidden in Miscellaneous. The category totals add up exactly to Spent, which a 1,000-month property test checks.

The Money tab has six sections, with the month picker beside them (← and → also change the month): **Overview** is a dashboard where every card and chart opens the section behind it (each card is described in the [user guide](USER_GUIDE.md#the-money-dashboard-card-by-card)): the month's figures (Spent, Net and Bills each open a pop-up of the exact payments that make them, with the sum written out), a donut of spending with every category as its own slice (nothing folded into Other; a click highlights one and dims the rest), what was counted as one bar with everything left out listed apart and tagged *not added* (investments excluded: they have their own figure), the top five merchants with **Show all**, how the month was paid (UPI, card, net banking... with counts and amounts, a filter in Transactions too), a **Credit cards** tile with the next bill due, spending by card and the month's statements, what is coming up in the next 30 days (a festival appears there only in the 3 weeks before its day), twelve months stacked with every category, and the subscriptions' share with their renewals; the working sits underneath, folded to one line, and each **Show them** lists that line's payments in place. The summary sends every category of the twelve months, largest first, so a category keeps the same colour in every chart (eight validated colours, then grey). Today's date comes from the server clock and is shown beside the month picker. **Transactions** has a calendar of the month's spending (click a day to see its payments; today is highlighted and festival days are outlined), compact rows whose category chip is itself the menu (one click changes the category for that merchant), filters by month or all months, category, kind and status, search, and export as CSV built on this computer: readable headings, words rather than internal codes, the amount as a plain number a spreadsheet adds up, each quote on one line, the totals at the end, and spreadsheet formulas neutralised. A month with no payments exports every month rather than an empty file, and says so; **Subscriptions** (renewals in the next 60 days and every subscription's charge history with price changes); **Investments** (the month's installments with proof, twelve months of invested totals, and the month by fund and folio); **Plan ahead** (above), and **Needs your check** (one queue across all months for payments and investment confirmations that are in no total until you decide).

**Plan ahead** (`src/plan_ahead.py`, `src/festivals.py`) looks at the next twelve months and only ever uses your own history, saying how each number was made:

- **Festivals** (Makar Sankranti/Pongal, Holi, Onam, Raksha Bandhan, Ganesh Chaturthi, Navratri and Dussehra, Diwali, Christmas and New Year; dates for 2026 to 2030 looked up on several published calendars and kept only where they agree; where they differ by a day, the New Delhi panchang day is used and the card says the date can move by a day. The dates are looked up rather than calculated because these festivals follow the Hindu lunisolar calendar, whose day depends on regional rules, so a local calculation is easily a day out. A festival whose next date is not in the table is named on the page, never dropped silently, and a test fails once the table covers less than a year ahead). Every card shows the festival's year, and a festival already under way is shown as **On now**, with nothing to set aside. For each, last year's window around the same festival is added up from your counted payments (each listed), minus your usual spending for that many days (the daily average of the 90 days before, festival days left out). The extra, spread over the weeks left, is what to set aside each week, rounded up to the paisa so the weeks always cover it. Two festivals never share a day. If your saved mail does not reach back to last year's festival, nothing is estimated.
- **Credit-card bills** (`src/card_bills.py`): each statement is read on this computer for its total due, minimum due and payment due date (never guessed: a statement with no readable date says so; a date stated without a year, as in a reminder's "by 2 December", is the one nearest the day the email arrived). A card is named by its bank; when no bank is named and the sender's name is not a bank's or a card's, it is called "Credit card", never after a person. A credit-card bill payment of at least the minimum, made after the statement and by the due date plus 5 days, marks it paid (the same card first, by its bank, read from the sender's bank address or the email's own words, never the sender's display name). Only a payment from a bank's own address or the statement's own organisation (on Gmail, Outlook and other public mail services: the very address that sent the statement), that has not failed the sender checks, can settle a bill: marking a bill paid stops its reminders, so a forged "payment received" must not. A statement stays a statement whatever rule you saved for its sender's name, and a reminder to pay the card's bill is treated as a statement (never spending). **Paid by** keeps purchases made with a card (**Card**) apart from the card's statements and bill payments (**Card bills and payments**); where no bank alert says how a payment was made, the receipt's quote, subject or first lines decide ("paid via UPI", "spent on your credit card"), never a footer. Unpaid bills due in the next 30 days are in **The next 30 days**, and reminders come 5 days before, the day before and on the day; the Telegram text names neither the card nor the amount.
- **Trips**: flight, train, bus and hotel booking emails are read for the journey or check-in date (cancellations dropped, a booking's several emails counted once): those from known travel sites, and any booking counted under Travel whoever sold it, named by its seller. An upcoming trip gets a weekly amount only if past trips exist: their average spending in the seven days from departure, not counting the booking.
- **The next 30 days**: active subscription renewals at their last price, and SIP debits from the debit notice, or marked "expected" when the last two months were the same amount.

**Reminders** (`src/plan_reminders.py`): the worker creates each one once (every festival at 8 weeks and again at 2 weeks before its spending window: with an amount to set aside it points to it, without one it says the festival is approaching, may bring extra expenses, and to check the budget and be ready; a renewal 3 days before, an SIP debit 2 days before, a trip 14 days before). Titles say the real distance ("Christmas and New Year is about 5 weeks away"). They show in a one-line bar above every tab with **Open Plan ahead** and **Dismiss**, and with `MAILMIND_PLAN_REMINDERS_TELEGRAM_ENABLED=true` (off by default) also on Telegram, where a reminder carries no amount and no merchant name, only the event and where to look. Every projection and reminder says it is calculated from previous spending habits, may differ from what you actually spend, and is not financial advice.

Subscriptions come from counted charges only, each with a status and its proof: *active*, *cancelled* (you said so, or a "your subscription has been cancelled" email arrived after the last charge), *probably ended* (no charge within a grace period after the expected renewal), or *not a subscription* (you said so). Only active ones are in the monthly total, which is shown as a sum (`₹649 + ₹119 = ₹768 a month`); a yearly price is divided exactly (`₹1,499 a year ÷ 12 = ₹124.92 a month`). Amounts are whole paise throughout, and a property test checks over 2,000 random months that the counted rows, the refunds and every left-out bucket add up to exactly the rows stored.

**Amounts never leave the computer.** Each amount is replaced by a numbered placeholder (`[AMOUNT_1]`, ...) before a provider call; the provider only answers which placeholder is the total, and the number is filled in locally. The evaluation recorder asserts this for every request.

On the CC0 receipts benchmark, with recorded Gemini answers replayable offline ([full report](LEDGER_EVALUATION.md)):

| Held-out receipts (written after the rules were frozen) | Detected | Amount exact | Merchant |
| --- | ---: | ---: | ---: |
| Local rules only (local-only mode) | 77.8% | 72.2% | 61.1% |
| Production path (rules gate + provider picks the placeholder) | 83.3% | 83.3% | 83.3% |

No advert or price alert was mistaken for a transaction. The remaining misses are receipts the local keyword gate never passes to the provider ("Total Payable", "To pay"); widening that gate when a provider is configured is the next step, to be measured on a fresh holdout.
