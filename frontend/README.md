# MailMind frontend

The MailMind dashboard is a React 19 and Vite application for the local FastAPI control plane. It presents account-scoped Gmail processing, health, hybrid search, category lanes, feedback, history, and explicit recovery actions.

The production launcher serves the built application locally. The browser never receives Gmail OAuth credentials, model weights, or provider keys.

## Design

The current interface follows a dark, compact dashboard design with:

- local MailMind logo and favicon assets;
- Lucide React icons;
- section tabs in the top navbar (Inbox, Action Center, Usage, and Money, Ask and Follow-ups when switched on) and one overview of eight KPI cards, plus Risky emails and Spent this month when those features are on;
- the daily brief card, scam badges and **Scam check** panels;
- inbox progress and intake panels;
- non-sticky search and category controls;
- four responsive category lanes;
- single-line email action controls where space permits;
- system-health and account popovers;
- dismissible success/error feedback;
- mobile overflow protection: every section, popover and dialog fits from 320 px phones (portrait and landscape) to 1920 px desktops, with section tabs in a three-a-row grid on portrait phones and wide tables scrolling inside their cards;
- a sticky header whose real height (measured, so larger text and zoom are covered) sets the room kept above a section switched to;
- Framer Motion animations; and
- reduced-motion behavior.

## Motion

Animations use [Framer Motion](https://motion.dev) (the `motion` package). They are there to show what changed, not to decorate:

| Where | What moves | Why |
| --- | --- | --- |
| Power-on (once per sign-in or page load) | The logo flares and a power line sweeps the header; then every block rises into place with a brief glow, top to bottom; numbers spool up and the progress bar charges; the header status lights up last | The system visibly comes alive |
| Section tabs | The selected-tab pill slides to the new tab; the panel fades up | Shows which section you moved to |
| Switching sections | Action Center and Usage scroll smoothly to their start under the navbar; Inbox returns to the top | You land on the section you chose, not on the overview above it |
| Email lanes | Cards fade up in a short stagger; a relabelled email glides to its new lane | Makes a correction visibly land where it went |
| Action Center | Items fade in; completed, snoozed or dismissed items shrink out and the rest close the gap | Confirms the item left this view |
| KPI and usage numbers | Values count from the previous number to the new one | Draws the eye to a number that changed |
| Usage share bars | Bars grow from the baseline, largest first | Reads the ranking in order |
| "Why this category?" | The panel grows open and the chevron turns | Keeps the card from jumping |
| Notifications | Toasts slide in and out | Separates new feedback from the page |

Rules the code keeps:

- Only opacity, transform and height animate, and every animation settles within about 0.6 s on the exact final value.
- Motion sits on wrapper elements, so the cards keep their own CSS hover effects.
- `<MotionConfig reducedMotion='user'>` turns movement off when the operating system asks for reduced motion. Numbers then show their final value at once, and the CSS reduced-motion rules still apply.
- `<LazyMotion>` loads the animation engine as a separate chunk after first paint, and the count-up uses a plain `requestAnimationFrame` loop. First-load JavaScript therefore grows by only about 18 kB gzip.
- Shared timings live in `src/motion.js`. The power-on order is in the `.booting` rules at the end of `src/phase6.css`, and `src/boot.js` only decides when it plays.

## Data flow

~~~mermaid
flowchart LR
  Browser[React dashboard]
  APIClient[Validated API client]
  Hook[Dashboard polling and mutations]
  API[FastAPI on 127.0.0.1:8000]

  Browser --> APIClient
  APIClient --> Hook
  Hook --> API
  API --> Hook
  Hook --> Browser
~~~

- <code>src/api.js</code> owns request timeouts, credentials, CSRF headers, and response validation.
- <code>src/dashboard.js</code> coordinates account-consistent reads and presentation helpers.
- <code>src/hooks/useDashboard.js</code> owns completion-based polling, cancellation, stale-response rejection, and serialized mutations. After a failed refresh it keeps the last data on screen and backs off (5, 10, 20, 40, then 60 s; <code>backoffDelay</code> in <code>src/polling.js</code>), resetting on success.
- Components render all server/email text through React. No raw-HTML rendering sink is used.

The integrated intelligence snapshot loads bounded action summary/page and
token summary reads alongside mail, status, and telemetry. Every response is
bound to the current account and generation. Action or analytics outages remain
section-local, while a session/account mismatch cancels the complete snapshot.

## Main components

| Component | Responsibility |
| --- | --- |
| <code>AppHeader</code> | Brand, system health, connected-account controls |
| <code>HealthPopover</code> | Model, provider, worker, prediction, and refresh state |
| <code>AccountControls</code> | Connect, switch, disconnect, delete, and stop-processing actions |
| <code>DashboardStats</code> | The overview: eight KPI cards in one design (saved, processed, feedback, classification time, open actions, due soon, overdue, tokens today) in two rows of four, plus Risky emails and Spent this month when enabled, then two rows of five |
| <code>SectionTabs</code> | The header tablist; App shows Money, Ask and Follow-ups only when <code>/status</code> reports them enabled |
| <code>RiskPanel</code> | Scam badge and the "Scam check" panel: score meter, each warning sign with its evidence, and "I've checked this email" |
| <code>MoneyPanel</code> | The Money tab: section switcher, month picker with today's date, the working, transactions with categories, decisions, the Paid by filter (Card kept apart from Card bills and payments), a loading overlay while the list reloads and CSV export, and the Investments section with each fund's installments |
| <code>MoneyDashboard</code> | Overview: six figures and the cards (spending by category, what was counted, coming up, last 12 months, subscriptions); every card opens its section; How you paid; Credit cards (next bill due, spent by card, and each statement with its bill: paid with Open payment, or due / overdue with Open statement). Charts load lazily (Recharts) |
| <code>MoneyViews</code> | Subscriptions, the spending calendar (today highlighted), Investments charts and Plan ahead (festival cards with their year, On now, missing dates, trips and the next 30 days) |
| <code>PlanReminders</code> | The one-line reminder bar above every tab, with +N more, Open Plan ahead and Dismiss |
| <code>AskPanel</code> | Question box, job polling, numbered citations that open the source email, the step trace and recent questions (helpers in <code>ask.js</code>) |
| <code>FollowUpsPanel</code> | Sent mail with "No reply" badges, thread summary, editable draft with "Check before sending" notes, Copy and Open in Gmail |
| <code>DailyBrief</code> | The morning brief at the top of the Inbox: section cards with icons and counts, cited sentences, plain-summary items as rows that open their email, a status pill, a progress state while it is written, suggested actions with Approve/Dismiss, and the agent trace |
| <code>SecurityReport</code> | The committed red-team result (<code>redteam-report.json</code>) in the Usage tab |
| <code>SourceEmailDialog</code> | Action Center pop-up showing an action's source email with the evidence highlighted; closes on Esc, the close button or a click outside |
| <code>InboxProgress</code> | Current admitted batch and durable workflow counts |
| <code>InboxIntake</code> | Live sync, bounded historical backlog, and explicit saved-mail intelligence backfill |
| <code>SearchFilters</code> | Debounced hybrid query, category filter, semantic progress, and the source-email hint with its clear action |
| <code>EmailBoard</code> | Important, Updates, Spam, and Review lanes |
| <code>EmailCard</code> | The "Why this category?" explanation (with the full decision story from `describeDecision` in `intelligence.js`), classification details, feedback, history, and recovery |
| <code>Pagination</code> | Stable 20-message pages; paging towards the end loads the next 20 older emails automatically |
| <code>AppFeedback</code> | Persistent outages and timed action notices |
| <code>ConnectivityBanner</code> | Gmail-style system alerts, one at a time: crash-loop warning with a shutdown countdown, offline, service restarting, "Can't reach Gmail" with a retry countdown, "AI free-tier limit reached" or "AI providers are overloaded" with the emails waiting, the next try and **Retry all now**, then "back online" / "running again" / "AI is sorting mail again". Service alerts come from the supervisor status file via <code>useSupervisorStatus</code>, so they work while the API is down |
| <code>ActionCenter</code> | Status filters, a type filter built from the account's type counts, lifecycle controls, snoozing, and source navigation. Cards show no confidence row; tasks the AI was unsure about get a "Double-check this" badge (<code>needsDoubleCheck</code>) |
| <code>ClassificationExplanation</code> | Rendered inside each email card: validated rationale, signals with quoted evidence, source, and model |
| <code>TokenUsagePanel</code> | Gemini and Groq usage only: input, output, total and AI requests, a daily bar chart (Recharts, loaded on first visit) and ranked provider/operation share bars |
| <code>ui/AnimatedCount</code> | Counts a number from its previous value to the new one; shows the final value at once under reduced motion |

## Search behavior

Search input is debounced by approximately 300 ms.

- Short queries use lexical matching.
- Queries of at least three characters can combine lexical and semantic results.
- The current board remains visible while the new request is loading.
- Stale requests are aborted.
- The category filter and Search button remain grouped and aligned across responsive widths.
- The search panel scrolls with the document and is not sticky.
- Semantic failure does not prevent lexical results.

## Account behavior

The trusted loopback browser session opens automatically. There is no pairing-code UI.

Mail data is rendered only while Google is connected, or read-only while a rejected sign-in needs renewing. Account actions have deliberately different meanings:

- stop processing and disconnect retain saved mail; the Google credential is parked unused for 24 hours so Connect Google can reconnect silently, then deleted;
- while Google sign-in needs renewing, saved mail stays visible read-only;
- delete removes managed data for the selected account;
- switch performs a fenced account transition.

A refresh that mixes account generations is rejected.

## Feedback behavior

Confirming or correcting a category saves authoritative feedback before derived vector indexing completes. The card moves to its effective lane after a successful response. Feedback can be edited or undone without deleting prediction or revision history.

Buttons are disabled while their mutation is pending, preventing duplicate actions.

## Install and build

From <code>frontend</code>:

~~~powershell
npm ci
npm test -- --run
npm run lint
npm run build
~~~

The production launcher serves <code>dist</code> through <code>serve.mjs</code>. Rebuild after changing frontend source.

Development server:

~~~powershell
npm run dev
~~~

## Browser tests

~~~powershell
npx playwright install chromium
npm run test:browser
~~~

The browser suite uses synthetic in-browser API fixtures. It exercises account menus, category lanes, search, pagination, feedback, error handling, sync/backlog controls, history, responsive overflow, animations settling on exact values, reduced motion, account transitions, provider display, and local-only behavior.

It does not sign in to Google, read real mail, call live cloud providers, or send Telegram messages.

At the 27 November 2026 verification, the frontend unit suite has 68 passing tests and the browser suite 67 passing scenarios (4 December 2026), covering every new tab, the scam panel, the daily brief, the security report, and the shared panel design (two rows of five overview cards, pills that fit inside their cards). Lint and the production build also pass.

## Live check

`npm run test:live` drives the real dashboard against a running API (no mocks) at desktop and phone sizes; see the [test guide](../tests/README.md#live-check-against-the-real-app).

## Security and privacy

- Requests carry credentials only to the local API.
- Mutations include the session CSRF token.
- The API enforces host, origin, session, account, and generation boundaries.
- React escapes provider and email text.
- Account deletion requires explicit confirmation.
- A failed refresh retains the last snapshot but disables unsafe mutations.
- Local-only mode disables unavailable external controls.
- UI status distinguishes configured providers from observed health.
- Action and usage tabs are only rendered after the connected Google session
  guard succeeds; source-email navigation remains account-scoped.
- Token charts use Recharts with a visible table fallback and never present
  token counts as cost estimates.

The frontend cannot make an untrusted workstation safe. Review the root security and privacy documentation before using real mail.
