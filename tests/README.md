# Test guide

All automated tests use synthetic or temporary data. They do not read a real inbox, private model checkpoint, OAuth token, provider credential, or personal database.

## Backend

Run the complete suite:

~~~powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

At the 4 December 2026 verification, all 906 discovered backend tests passed. Each of the 25 earlier test modules passed on its own on 6 October; the eight new modules (`test_signals`, `test_risk`, `test_ledger`, `test_inbox_agent`, `test_follow_ups`, `test_brief`, `test_redteam`, `test_concurrency`, `test_clean_release`) each passed on their own on 20 October.

One full run on 19 October 2026 reported a single error that did not recur in eight later full runs (two in place, six in an isolated copy). Its test name was not captured, so no cause is claimed. If it happens again, keep the run's output: `unittest` prints the failing test's name and traceback.

Regression and contract suites added after the audit:

- `test_audit_regressions.py`: every audit finding reproduced through the real code path (provider failover, shadow authority, grounding, deadlines, explanations, Telegram timing, retry-time repair, deletion errors, configuration messages, the action-type filter).
- `test_provider_faults.py`: 9 provider fault types × 2 scopes against a written contract (rendered to `docs/RESILIENCE.md`).
- `test_cloud_evaluation.py`: the evaluation harness scores recordings exactly as production parses them.
- `test_clean_release.py`: builds the real clean-release snapshot and fails if any committed evaluation report is missing from it.
- `test_concurrency.py`: dashboard reads succeed while another process holds SQLite's write lock (no read waits out the busy timeout), a write inside a read-only guard fails loudly, and real writes still wait their turn and succeed.
- `test_provider_status.py`: the "AI limit reached" alert appears only after consecutive recent provider failures, says whether it is the quota or an overload, and never shows another account's state.
- `test_redteam.py`: hidden text kept out of the body but kept as evidence, multi-letter homoglyph spoofs caught, follow-ups unable to add links or claim actions another party wrote, every layer stopping something, only the documented residual remaining, and the report and dashboard data replaying byte for byte.
- `test_brief.py`: local candidates without spam, the fallback needing no model, only verified facts reaching sentences, invented refs and wrong-kind proposals discarded, the single-agent ablation under the same verification, a brief with providers down, proposals running only on approval (once), rate limits, time and flag validation, purge, migration 20 and the report replay.
- `test_follow_ups.py`: names, amounts, links and addresses masked and restored locally (links without trailing punctuation), greetings that follow how the user addressed people, style learned from sent mail, every AI-tell and invented-fact rule, one revision then problems shown, a fake Gmail that fails the test if anything but a read is called, the sent list, draft job and copy marking, switched-off and local-only modes, purge, migration 19, privacy of every benchmark request, and the report replay.
- `test_inbox_agent.py`: cited answers kept and quotes verified, unread or invented quotes removed, honest abstention vs unverified, step and read limits, other accounts unreachable, money only as local tokens (the provider never sees the number), injected text delivered as data and unable to be cited into a lie, Groq function-call salvage, the question job (trace without email text, history, rate limit), provider failure, local-only and switched-off modes, purge, migration 18 and the report replay.
- `test_plan_reminders.py` (invented data): what is due and when (the nearer festival step first, every festival reminded with or without an amount, nothing too early), reminders kept until Telegram is set up, dates in words, no amount, merchant name or currency in any reminder and the disclaimer in each, every reminder stored once, dismiss and past events hidden, purge, Telegram sent once per reminder and off by default, at most one run an hour, and the settings checks.
- `test_bank_alerts.py` (synthetic): every case of the frozen bank-alert benchmark, banks by domain only (display names and lookalikes prove nothing), a failed sender check marked, helpline numbers, offers, balances and statements never amounts, two amounts or an unknown status never guessed, a date far from arrival not trusted, a payment address never read as the account.
- `test_bank_alert_money.py` (synthetic): alerts scanned with no provider call and stored with their bank facts; wallet top-ups, Jio Platforms as an investment, people, insurance; money received never spending; an unverified sender never counted; an unreadable alert in Needs your check; Teach MailMind once (past, future, cut-short names and masked addresses follow; never asked again; skip remembered); a not-spending category binding the kind both ways; the API; an alert and one receipt merged, two receipts left to you; learned masks in every outgoing request and purged with the account; a real version-23 database upgraded keeping every row.
- `test_investment_apps.py` (synthetic): every case of the frozen investing-app benchmark; an app and the fund house confirming one installment counted once; orders, redemptions and offers never purchases; units × NAV must equal the amount; an amount without units listed not added; a spoofed app email reported; the same email saved twice is one installment.
- `test_check_repository.py` (fake inputs): the repository guard refuses private files and key-like strings in any file, and never prints the secret.
- `scripts/demo_money.py` (not a test, a demonstration): the Money pipeline on synthetic bank, app and bill emails in a temporary database; the testing guide lists its exact expected output.
- `test_festivals.py`: the festival table covers at least a year ahead of the real date (it fails on purpose before the dates run out), the 2028-2030 dates as published, a day the calendars disagree on marked as able to move, windows never overlapping, and a missing date named rather than dropped.
- `test_investment_guard.py` (invented text): the exit guard masks numbers near investment words in plain text and in JSON request bodies, keeps years and unrelated numbers, masks ISINs, and the CSV export writes investment amounts as hidden.
- `test_plan_ahead.py` (invented data): a festival already under way is ongoing with nothing to set aside, no Muslim festivals and the checked dates, no day in two festival windows, the extra over usual spread over the weeks left and rounded up so the weeks cover it, nothing estimated without history, the whole window used and said when there is no usual, nothing to set aside when spending was usual, trip dates read from booking emails with copies merged and cancellations dropped, trip spending without the booking, renewals and SIP debits from a notice or two equal months (no guess otherwise), calendar months, and the route.
- `test_spending_categories.py` (invented data): common merchants with the reason shown, whole-word matching and the most specific rule first, unknown merchants left as not categorised, the kind before the directory and your choice before everything, alcohol as food and dining, a 1,000-month property test that category totals equal Spent and refunds, the choice/undo API applying to every payment from a merchant, the Transactions filters (all months, month, kind, search), the CSV export (same rows, category, status, no spreadsheet formulas), the review queue, purge, and the CORS preflight that lets the browser send Money decisions.
- `test_investment_privacy.py` (invented mail): an investment record reaches a provider as one sentence with no digits or fund details, in classification and its precedents too, while fund-house marketing and scams are sent as usual and a forwarded statement is protected by content; the grounding text is the text the provider saw; any platform covered through fund-house confirmations counted only when units x NAV equals the amount, amounts that cannot be cross-checked held back, the KFintech units label read correctly, orders and public notices not counted, unreadable confirmations listed; the Money scan never sends a record to the cloud; real confirmations in Spam flagged and fake ones called out.
- `test_investments.py` (all emails synthetic, in the distributor's and registrars' layouts): both table layouts read exactly, a table that does not add up to its printed total refused, a confirmation saved twice counted once, a debit notice treated as a schedule, fund-house confirmations attached as proofs (stamp-duty amounts within ₹1) without adding installments, a month without the distributor's email counted from the fund houses with missing funds named and amount-less confirmations listed but not added, months taken from the trade date, adverts, lookalike and spoofed senders and failed authentication never counted, a 500-month property test that the total always equals the distinct installments, and the API route and summary.
- `test_money_book.py`: one decision per row and totals that are sums of listed rows (a 2,000-month property test that nothing is lost or double-counted), duplicates only with proof (shared order number or identical email; different numbers kept; years ignored), bills due once, card checks paired with their own refund, price notices, declined payments and investments left out but a corrected kind never second-guessed, mail you sent yourself and unquoted amounts held for your check, canonical merchants, subscription status (active, ended after grace, cancelled by a later notice but not an earlier one, your overrides), exact monthly shares and calendar renewals, cancellation notices that must say it is done, the scan recording notices and dropping rows that are no longer payments (keeping corrected ones), and the decision API with undo, validation, another account's keys and purge.
- `test_ledger.py`: amounts in Indian and foreign formats (currency before or after), the total cue beating items, subtotals, savings and balances, the placeholder privacy contract on every benchmark request (and a planted leak caught), cloud answers validated and filled in locally, subscriptions from monthly and yearly series but not irregular repeats, migration 17 keeping token rows, one cloud call per cycle, retry then rules fallback, corrections surviving rescans, account fencing, classification request bytes pinned, the routes, purge, and a report that replays byte for byte.
- `test_risk.py`: the scam rules (lookalikes, links, lures, the OTP-warning and statement-password exclusions), the property that adding a red flag never lowers a score, weights that refit identically, a report that replays byte for byte, a train/test split with no shared template, re-scoring when signals or rules change, a scoring failure that never undoes a classification, the high-risk alert prefix, purge, and the routes with the feature on and off.
- `test_signals.py`: security signals (Gmail's authentication verdicts preferred over forged earlier hops, reply paths, links, hidden text) are extracted without changing the visible body, saved with the email, backfilled without side effects, fenced on account switch, purged with the account, and exposed by a CSRF-protected route.

The backend suite covers:

- versioned SQLite migrations;
- account/session isolation and generation fencing;
- OAuth cancellation and account switching;
- MIME and HTML extraction;
- bounded Gmail intake and history-cursor synchronization;
- durable tasks, leases, retries, and notification ambiguity;
- provider fallback and structured output;
- feedback revisions and conservative retrieval;
- local-only routing and asset verification;
- semantic search reconciliation and hybrid ranking;
- supervisor ownership, unlimited restarts with backoff, and warn-before-stop on a startup crash loop;
- prompt-injection and retrieval-poisoning boundaries; and
- privacy-safe failure behavior; and
- configuration errors that name the exact setting to change.
- schema-14 bounded intelligence backfill, queue priority, recovery, side-effect suppression, rollout gating, CSRF, account isolation, and purge.

Focused security checks:

~~~powershell
.\venv\Scripts\python.exe -m unittest tests.test_security_hardening -v
.\venv\Scripts\python.exe -m scripts.audit_dependencies
~~~

The dependency audit sends package names and versions to OSV. Reviewed deployment-specific exceptions are defined in the repository security advisory policy.

## Frontend

~~~powershell
Set-Location frontend
npm test -- --run
npm run lint
npm run build
npm run test:browser
Set-Location ..
~~~

Current verified result:

- 68 Node unit tests passed;
- 67 Playwright browser scenarios passed (4 December 2026), including one that checks every section, popover and dialog at a phone, a phone on its side, a tablet and a laptop size;
- lint passed;
- production build passed.

If Playwright Chromium is unavailable, run <code>npx playwright install chromium</code> or configure a compatible installed Chrome/Chromium executable.

## Live check against the real app

`npm run test:live` (in `frontend/`) drives the real dashboard against a running API, with no mocks, at desktop and phone sizes: every tab renders, no horizontal overflow, no JavaScript errors, no server errors, and only the two expected 4xx responses (`401 /session` before the first session opens, `404 /mailmind-supervisor.json` when the launcher is not running). Start the API and the built UI first. On 20 October 2026 it passed 42 of 42 against a copy of the owner's data.

## Integration helpers

~~~powershell
.\venv\Scripts\python.exe -m scripts.verify_launcher
.\venv\Scripts\python.exe -m scripts.verify_local_only --model <classifier> --embedding-cache <cache>
.\venv\Scripts\python.exe -m scripts.verify_containers
.\venv\Scripts\python.exe -m scripts.check_clean_release
~~~

These helpers have different scopes:

| Helper | Purpose |
| --- | --- |
| <code>verify_launcher</code> | Owned startup, readiness, port conflict, and graceful-stop behavior |
| <code>verify_local_only</code> | Offline asset and provider-blocking behavior |
| <code>verify_containers</code> | Local-only container build/runtime boundary |
| <code>check_clean_release</code> | Private-file-free temporary source installation and verification |

The container verifier uses a unique Compose project and removes only its own resources.

## Live validation

Automated checks do not prove live OAuth, Gmail history behavior, provider retention, cloud-model reliability, Telegram delivery, or real-inbox accuracy.

A deliberate live validation should confirm:

- successful OAuth completion;
- account switching in both directions;
- live-sync timestamp movement;
- controlled new-message discovery and classification;
- continuous Gmail heartbeat during semantic indexing;
- semantic pending/indexed/failed movement;
- search results for known controlled mail;
- queue cap and historical-backlog separation; and
- account disconnect/deletion behavior.
- one explicit action/deadline email, one informational update, and one ambiguous request;
- explanation source labels, action lifecycle persistence, and reminder restart recovery;
- provider-attempt token accounting and day/week/month reconciliation; and
- bounded saved-mail backfill with no historical alert, read-state, or automatic-reminder side effects.

Do not publish live validation logs or screenshots without removing account identifiers and mail content.

## Release rule

Do not describe automated verification as live-provider validation. Resolve every unexpected failure, rerun the affected complete gate, and record live OAuth/Gmail results separately.
