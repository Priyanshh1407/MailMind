# Privacy and local-only policy

## Summary

MailMind is local-first, not exclusively local in normal mode. Gmail already hosts the inbox, and configured cloud providers may receive minimized, masked text for classification. Semantic search and feedback retrieval use local embedded stores.

No account mail is accessed before successful Google OAuth connection. The semantic-indexer process may be running, but it waits without reading saved mail, loading embeddings, or opening the search collection until the selected account is connected.

## Data destinations in normal mode

| Destination | Purpose | Data involved |
| --- | --- | --- |
| Google Gmail | OAuth, profile, message discovery/read, optional mark-read | OAuth requests, account/message identifiers, Gmail content, and optional read-state changes |
| Gemini | Primary and fallback classification | Sender omitted or replaced; masked and bounded subject/body; optionally bounded masked feedback examples |
| Groq | Provider fallback | The same minimized classification payload |
| Gemini / Groq (Money tab, optional) | Which amount in a receipt is the total, its kind and merchant | The masked email text with **every amount replaced by a numbered placeholder** and the received date; the sender is omitted. Real amounts never leave the computer |
| Gemini / Groq (Ask tab, optional) | Answering your question about saved mail | Your question; for each email the agent chooses to read (at most 10), the same minimised text classification sends; sender **domains** only (never names or addresses); dates; amounts as `{{amount:N}}` and `{{ledger:...}}` tokens filled in locally |
| Gmail (Follow-ups tab, optional) | Listing sent mail and reading the thread you pick | Sent-mail headers (To, Subject, Date) and Gmail's preview; the full thread only for the email you choose. MailMind never sends mail or creates drafts |
| Gemini / Groq (Follow-ups tab, optional) | Writing the follow-up | The thread with names in its From/To headers and the names you addressed replaced by `{{recipient_name}}` / `{{my_name}}`, and amounts, email addresses, links and long numbers as numbered placeholders, all restored locally; style settings learned locally (greeting, sign-off, spelling), never your other sent emails |
| Gemini / Groq (daily brief, optional) | Choosing, researching and writing the brief | Short item lines (category and sender **domain**, subject, due date); for items the research agent opens, the same minimised text classification sends, with amounts as `{{amount:N}}` tokens filled in locally |
| Gmail (security signals backfill, explicit) | Re-reading saved messages once to capture their headers and links | The same message reads as ordinary intake; only the signals row is written, with no new tasks, alerts or read-state changes |
| Telegram | Optional Important alerts | Minimized masked subject and short body snippet plus delivery identifiers |
| Telegram (brief note, optional) | Telling you the brief is ready | Counts only (overdue, due this week, possible scams, waiting for replies); no email text |
| Local API/browser | Dashboard and controls | Account-scoped saved data over loopback |
| Embedded Chroma | Feedback retrieval and semantic search | Local account-scoped derived text and embeddings |

Provider keys are carried through configuration or authorization mechanisms, not inserted into email prompts.

Scam checks and security signals never leave the computer: both are computed locally from data Gmail already returned. Text styled to be invisible is not saved as body text, so no provider receives it.

## Masking

The shared privacy policy in <code>src/privacy.py</code> applies best-effort masking before supported external classification, Telegram, and export flows. It targets email addresses, payment handles, phone and long numeric identifiers, supported currency-prefixed values, PAN-shaped identifiers, and web links.

Sender identity is omitted from supported outgoing email payloads.

The Money tab goes further for amounts: `src/ledger.py` finds every amount locally, replaces each with `[AMOUNT_1]`, `[AMOUNT_2]`, ... and keeps the values in a local map; the provider answers only which placeholder is the total, and the real number is filled in on this computer. The evaluation recorder asserts that no amount appears in any request (`scripts/evaluate_ledger.py`). Digits inside other text, such as a coupon code `TREAT150`, are not amounts and stay as written.

Investment amounts have a second, wider net at every exit (`guard_text` and `guard_payload` in `src/investment_privacy.py`): whatever path text took, just before it goes to Gemini, Groq or Telegram, any number near an investment word (SIP, fund, folio, NAV, units, scheme and so on) becomes `[AMOUNT]` and any ISIN becomes `[ISIN]`. Fund names and the fact of an investment may go out; the amount never does. Ask sees investment amounts only as placeholder tokens filled in on this computer, and the CSV export keeps investment rows but writes their amount as `Hidden (investment)`.

**Bank alerts never reach a provider.** Every email from a bank domain is read on this computer. One that cannot be read fully waits for your check instead of going to an AI.

**Masking learns from what MailMind reads.** The bank-alert reader remembers the values that must never leave:
- transaction references and UTRs;
- the names of people you paid or who paid you;
- unmasked payment addresses;
- payees that are investments.

They are stored on this computer (`ledger_learned_masks`, deleted with the account). The same final check that guards investment amounts applies them to every request to Gemini, Groq or Telegram, whatever path the text took.

**Fixed patterns now also cover:**
- account and card endings ("ending 1234", "XX5521");
- references after their label (UTR, RRN, transaction ID, authorisation code);
- bank branch codes (IFSC).

**Investment mail never leaves the computer in readable form** (`src/investment_privacy.py`). Usual masking would still reveal which funds you hold, units, NAVs and dates, so before any provider call (sorting, its precedent examples, Ask, the daily brief, Money extraction) and before a Telegram alert, an email that records your investments is replaced by one neutral sentence such as "an investment transaction confirmation from a mutual fund registrar". It applies to mail from registrars, depositories, exchanges, distributors, investing platforms and fund houses that confirms a transaction, a statement or a debit, and to any email whose content reads like such a record (a forwarded statement). Marketing from those senders records nothing about you and is sent as usual, so it can still be sorted as promotional, and a scam promising returns is not a record, so it is still caught. The investment calculations never call a provider. Credit-card statements are read on this computer too and are never sent to a provider for Money extraction.

Masking is minimization, not anonymization. Names inside subjects or bodies, addresses, short identifiers, attachments, unusual formats, and contextual clues can remain. Regex can also produce false positives. Review provider policies before using sensitive mail.

## Local retention

SQLite stores account-scoped source mail, ingestion cursors, predictions, feedback, processing attempts, notification state, semantic-index reconciliation, source-labelled analysis, Action Center rows, reminders, token-usage events, intelligence-backfill state, and worker/account runtime state. With the October features it also keeps security signals, scam reports, ledger entries (amounts, merchants, evidence quotes), Ask questions with their answers and step traces, a cache of sent-mail headers and previews, follow-up drafts with a learned style profile, and daily briefs with their traces. Traces record tool names, counts and timings, never email text.

Token events contain provider/operation/outcome categories and non-negative counts when available. They do not contain prompts, email text, action text, or provider responses. Only Gemini and Groq usage is recorded; local processing records no token events.

Embedded Chroma stores:

- <code>data/chroma_db</code> for feedback retrieval;
- <code>data/search_chroma_db</code> for semantic inbox search.

The search embedding document is capped at 6,000 characters. This does not shorten the source email stored in SQLite or the classification input.

OAuth credentials are stored in account-specific local files. MailMind does not encrypt these stores at the application layer.

## Retention and deletion

MailMind has no automatic expiry policy.

| Action | Local effect |
| --- | --- |
| Stop processing | Pauses work and ends the local session; mail remains, and the OAuth credential is parked unused for 24 hours, then deleted |
| Disconnect Google | Parks the selected account’s OAuth credential unused for 24 hours (so Connect Google can reconnect silently), then deletes it; saved mail and feedback remain. Delete account data removes it at once |
| Delete this account data | Removes that account’s managed mail, jobs, histories, vectors, credentials, and every feature table (signals, scam reports, ledger, questions, sent-mail cache, drafts, briefs) |
| Delete old unassigned data | Separately removes explicit legacy and unassigned storage |

Google-side permission revocation must be performed separately. Application deletion cannot remove backups, snapshots, manual exports, copied models or datasets, delivered Telegram messages, or earlier provider requests.

## Account switching

Switching accounts advances the generation fence before the new account becomes active. Old asynchronous work cannot commit into the new generation. Dashboard responses and vector candidates are rechecked against the selected account.

Only one account is active in the dashboard at a time.

## Local-only contract

Set <code>MAILMIND_LOCAL_ONLY=true</code> in the process environment before startup for the strongest documented boundary.

Local-only mode:

- does not authenticate to or read Gmail;
- does not construct or send Gemini or Groq prompts;
- does not initialize cloud provider clients;
- does not send Telegram alerts;
- rejects Google and inbox actions through the API;
- uses explicitly prepared local model and embedding assets;
- disables cloud fallback;
- reports external providers as disabled;
- keeps scam checks working (they are local) and the Money tab on rules only;
- turns off Ask and Follow-ups, which need a provider; and
- always shows the plain fallback brief, with no Telegram note.

The UI and API still communicate over localhost. Local-only mode is an application routing boundary, not an operating-system firewall.

## Local-only saved work

Local-only mode can process eligible already-saved tasks for an existing account when local runtime state permits it. It cannot fetch new Gmail mail.

Important items whose alert cannot be delivered remain blocked or reviewable. They are not falsely marked notified or read.

Switching back to normal mode does not blindly repeat ambiguous external sends. Inspect the saved recovery state and use explicit recovery controls.

## Verified assets

The asset packager copies an explicitly selected classifier and cached embedding package into a new directory. Its manifest records paths and SHA-256 hashes.

Verification establishes that required files exist, paths remain inside the asset root, and files match recorded hashes. It does not establish upstream authenticity, licensing, or model accuracy.

Missing or modified required assets fail closed. No cloud fallback is used in local-only mode.

## Exports

Safe export tooling requires an explicit database, assigned account, fresh output path, and human-labelled rows.

Exports omit sender, account/message identifiers, credentials, timestamps, histories, and provider metadata. Subject and body are masked, and spreadsheet formula prefixes are neutralized. Review every export before sharing.

## Semantic-index privacy

Semantic indexing is local derived work. It starts only after Google connection, operates on the selected account, and is fenced during account, authentication, and deletion transitions.

Semantic embeddings are not sent to Gemini or Groq. Search falls back to lexical SQLite matching when the derived store is unavailable.

## Saved-mail intelligence backfill

Backfill is explicit and bounded. It reads eligible mail already saved in the selected account's SQLite database; the backfill admission endpoint itself does not call Gmail. In normal mode, classification may send the same bounded, minimized, masked content to configured Gemini or Groq providers, so backfill is not an offline operation.

Backfill does not send historical Telegram alerts, mark Gmail messages read, or schedule automatic action reminders. It can create local analysis, action, and privacy-safe token rows. Local-only mode keeps cloud providers disabled, but requires verified local assets and compatible saved work.

## Operator responsibilities

- Protect the workstation with OS access controls and disk encryption.
- Keep configuration, logs, databases, and private data outside version control.
- Review screenshots and logs before sharing.
- Check current provider retention and account settings.
- Revoke Google access separately when required.
- Treat masking as exposure reduction, not a privacy guarantee.
- Do not claim production model quality without independent evaluation.

