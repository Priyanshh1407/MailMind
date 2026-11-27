// The loopback session stays in an HttpOnly cookie and opens automatically.
export function createApi(baseUrl, transport = fetch) {
  let csrf = '';
  return {
    setCsrf(value) { csrf = value || ''; },
    async request(path, { method = 'GET', body, signal, timeout = 15000 } = {}) {
      const controller = new AbortController();
      let timedOut = false;
      const abort = () => controller.abort();
      signal?.addEventListener('abort', abort, { once: true });
      if (signal?.aborted) abort();
      const timer = setTimeout(() => { timedOut = true; abort(); }, timeout);
      try {
        const response = await transport(baseUrl + path, {
          method, credentials: 'include', signal: controller.signal,
          headers: { 'Content-Type': 'application/json', ...(method === 'GET' ? {} : { 'X-CSRF-Token': csrf }) },
          ...(body === undefined ? {} : { body: JSON.stringify(body) }),
        });
        let data;
        try { data = await response.json(); } catch { data = null; }
        if (controller.signal.aborted) throw new DOMException('Request cancelled', 'AbortError');
        if (!response.ok) {
          const error = new Error(typeof data?.detail === 'string' ? data.detail : response.status === 422 ? 'Please check your input and try again.' : 'The server could not finish this request. Refresh and try again.');
          error.status = response.status;
          throw error;
        }
        validateResponse(path, method, data);
        return data;
      } catch (error) {
        if (timedOut) throw new Error('The request took too long. Refresh to check whether your action was saved before trying again.');
        if (error.name === 'AbortError' || error.status || error.message.startsWith('Unexpected')) throw error;
        throw new Error('Cannot reach MailMind. Check that the local API is running, then retry.');
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener('abort', abort);
      }
    },
    // A file built by the API (the Money CSV): returned as a blob, never parsed.
    async download(path, { timeout = 30000 } = {}) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeout);
      try {
        const response = await transport(baseUrl + path, { method: 'GET', credentials: 'include', signal: controller.signal });
        if (!response.ok) {
          let detail = null;
          try { detail = (await response.json())?.detail; } catch { detail = null; }
          const error = new Error(typeof detail === 'string' ? detail : 'The file could not be prepared. Refresh and try again.');
          error.status = response.status;
          throw error;
        }
        const disposition = response.headers.get('content-disposition') || '';
        const name = /filename="([^"]+)"/.exec(disposition)?.[1] || 'mailmind-transactions.csv';
        return { blob: await response.blob(), name };
      } catch (error) {
        if (error.name === 'AbortError') throw new Error('Preparing the file took too long. Try a single month.');
        if (error.status) throw error;
        throw new Error('Cannot reach MailMind. Check that the local API is running, then retry.');
      } finally {
        clearTimeout(timer);
      }
    },
  };
}
const record = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const integer = value => Number.isInteger(value) && value >= 0;
const positiveInteger = value => Number.isInteger(value) && value > 0;
const identity = value => record(value) && integer(value.generation) && (value.account_id === null || typeof value.account_id === 'string');
const timestamp = value => typeof value === 'string' && value.length <= 64 && /(?:Z|[+-]\d\d:\d\d)$/.test(value) && Number.isFinite(Date.parse(value));
const nullableTimestamp = value => value === null || timestamp(value);
const keysAreIntegers = (value, keys) => record(value) && keys.every(key => integer(value[key]));
const ACTION_STATUSES = ['open', 'completed', 'dismissed', 'snoozed'];
export const ACTION_TYPES = ['reply_required', 'approval_required', 'payment_required', 'document_required', 'meeting', 'review_required', 'follow_up_required', 'general_task'];
const REMINDER_STATUSES = ['scheduled', 'claimed', 'delivered', 'dismissed', 'retry', 'dead'];
const TOKEN_PROVIDERS = ['gemini', 'groq', 'local', 'embedding'];
const TOKEN_OPERATIONS = ['classification_analysis', 'local_shadow', 'document_embedding', 'query_embedding', 'manual_prediction', 'action_reanalysis', 'ledger_extraction', 'inbox_question', 'follow_up_draft', 'daily_brief'];
const TOKEN_COUNT_METHODS = ['provider_reported', 'tokenizer_counted', 'estimated', 'unavailable'];
const TOKEN_OUTCOMES = ['success', 'failed', 'timeout', 'cancelled'];
const ANALYSIS_SOURCES = ['gemini', 'groq', 'local_heuristic', 'system'];
const EXPLANATION_SIGNALS = [
  'direct_request', 'deadline', 'approval_request', 'payment_request',
  'document_request', 'meeting_request', 'follow_up_request',
  'review_request', 'transactional_update', 'delivery_update',
  'no_response_requested', 'promotional_content', 'unsolicited_claim',
  'credential_request', 'feedback_precedent', 'local_model_signal',
];

const DECISION_CATEGORIES = ['IMPORTANT', 'UPDATES', 'SPAM'];
function validDecision(decision) {
  return decision === null || (record(decision)
    && ['model', 'you'].includes(decision.decided_by)
    && DECISION_CATEGORIES.includes(decision.category)
    && ['primary', 'fallback', 'groq', 'gemini', 'local', 'unknown'].includes(decision.route)
    && (decision.model_version === null || typeof decision.model_version === 'string')
    && record(decision.precedents) && integer(decision.precedents.used)
    && ['used', 'none_close_enough', 'unavailable', 'not_applicable'].includes(decision.precedents.lookup)
    && (decision.second_opinion === null || (record(decision.second_opinion)
      && DECISION_CATEGORIES.includes(decision.second_opinion.category)
      && typeof decision.second_opinion.agrees === 'boolean'))
    && (decision.elapsed_ms === null || (typeof decision.elapsed_ms === 'number' && decision.elapsed_ms >= 0))
    && (decision.your_label === null || DECISION_CATEGORIES.includes(decision.your_label)));
}

function validAnalysis(analysis) {
  return analysis === null || (record(analysis)
    && typeof analysis.analysis_version === 'string'
    && [null, 'IMPORTANT', 'UPDATES', 'SPAM'].includes(analysis.predicted_category)
    && typeof analysis.explanation_summary === 'string'
    && analysis.explanation_summary.length > 0
    && ANALYSIS_SOURCES.includes(analysis.source)
    && (analysis.model_version === null || typeof analysis.model_version === 'string')
    && typeof analysis.retrieval_used === 'boolean'
    && Array.isArray(analysis.signals) && analysis.signals.length <= 3
    && analysis.signals.every(item => record(item)
      && EXPLANATION_SIGNALS.includes(item.signal)
      && (item.evidence === undefined || typeof item.evidence === 'string')));
}

const RISK_BAND_VALUES = ['low', 'medium', 'high'];
function validRisk(risk) {
  return risk === null || (record(risk) && integer(risk.score) && risk.score <= 100
    && RISK_BAND_VALUES.includes(risk.band) && ['full', 'content_only'].includes(risk.evidence_level)
    && nullableTimestamp(risk.reviewed_at) && Array.isArray(risk.findings)
    && risk.findings.every(item => record(item) && typeof item.signal === 'string' && typeof item.evidence === 'string'));
}

const CURRENCIES = ['INR', 'USD', 'EUR', 'GBP'];
const LEDGER_KINDS = ['purchase', 'subscription', 'refund', 'bill', 'debit', 'investment', 'transfer', 'credit'];
const RULE_KINDS = ['spending', 'investment', 'transfer', 'money_in'];
const optionalText = value => value === undefined || value === null || typeof value === 'string';
const LEDGER_PERIODS = ['weekly', 'monthly', 'quarterly', 'yearly'];
const LEDGER_STATUSES = ['counted', 'not_counted', 'needs_check'];
const SUBSCRIPTION_STATUSES = ['active', 'ended', 'cancelled', 'removed'];
// The Money book's decision on a row (present on every row the API returns).
function validBookDecision(entry) {
  return typeof entry.category === 'string' && typeof entry.category_label === 'string' && typeof entry.category_reason === 'string'
    && ['you', 'kind', 'directory', 'none'].includes(entry.category_source) && typeof entry.merchant_key === 'string'
    && LEDGER_STATUSES.includes(entry.status) && typeof entry.reason === 'string' && typeof entry.reason_label === 'string'
    && typeof entry.reason_text === 'string' && typeof entry.merchant_display === 'string'
    && (entry.related_to === null || positiveInteger(entry.related_to)) && [null, 'count', 'exclude'].includes(entry.decision);
}
function validCalculation(value) {
  return record(value) && CURRENCIES.includes(value.currency) && ['spent', 'refunds'].every(key => keysAreIntegers(value[key], ['count', 'amount_minor']))
    && Array.isArray(value.not_counted) && value.not_counted.every(item => record(item) && typeof item.reason === 'string' && typeof item.label === 'string'
      && typeof item.explanation === 'string' && integer(item.count) && integer(item.amount_minor) && typeof item.needs_check === 'boolean');
}
function validSubscription(row) {
  return record(row) && typeof row.key === 'string' && typeof row.merchant === 'string' && CURRENCIES.includes(row.currency) && LEDGER_PERIODS.includes(row.period)
    && positiveInteger(row.amount_minor) && integer(row.monthly_minor) && integer(row.counted_monthly_minor) && /^\d{4}-\d{2}-\d{2}$/.test(row.renews_on)
    && positiveInteger(row.charges) && typeof row.email_id === 'string' && typeof row.evidence === 'string' && typeof row.basis === 'string'
    && SUBSCRIPTION_STATUSES.includes(row.status) && typeof row.status_reason === 'string' && typeof row.spending_category === 'string' && [null, 'active', 'cancelled', 'not_subscription'].includes(row.decision)
    && (row.cancel_email_id === null || typeof row.cancel_email_id === 'string') && Array.isArray(row.history)
    && row.history.every(item => record(item) && positiveInteger(item.entry_id) && typeof item.email_id === 'string' && positiveInteger(item.amount_minor));
}
function validInvestments(data) {
  const day = value => /^\d{4}-\d{2}-\d{2}$/.test(value);
  return identity(data) && /^\d{4}-\d{2}$/.test(data.month) && ['invested_minor', 'count', 'unstated', 'unstated_emails', 'unverified', 'orders'].every(key => integer(data[key]))
    && typeof data.net_of_stamp_duty === 'boolean'
    && Array.isArray(data.funds) && data.funds.every(row => record(row) && typeof row.fund === 'string' && integer(row.count) && integer(row.amount_minor))
    && Array.isArray(data.installments) && data.installments.every(row => record(row) && typeof row.fund === 'string' && typeof row.folio === 'string'
      && day(row.trade_date) && (row.amount_minor === null || integer(row.amount_minor)) && ['distributor', 'registrar', 'platform'].includes(row.source)
      && typeof row.counted === 'boolean' && (row.check === null || ['printed total', 'units x NAV'].includes(row.check))
      && Array.isArray(row.proofs) && row.proofs.length > 0 && row.proofs.every(proof => record(proof) && typeof proof.email_id === 'string' && typeof proof.evidence === 'string'))
    && Array.isArray(data.unrecognised) && data.unrecognised.every(row => record(row) && typeof row.email_id === 'string' && typeof row.description === 'string')
    && (data.schedule === null || (record(data.schedule) && day(data.schedule.debit_on) && integer(data.schedule.amount_minor) && integer(data.schedule.installments) && typeof data.schedule.email_id === 'string'))
    && (data.incomplete === null || (record(data.incomplete) && integer(data.incomplete.found) && integer(data.incomplete.usual) && Array.isArray(data.incomplete.missing_funds)))
    && Array.isArray(data.problems) && data.problems.every(row => record(row) && typeof row.email_id === 'string' && typeof row.why === 'string')
    && Array.isArray(data.trend) && data.trend.every(row => record(row) && /^\d{4}-\d{2}$/.test(row.month) && integer(row.invested_minor))
    && Array.isArray(data.in_spam) && data.in_spam.every(row => record(row) && typeof row.email_id === 'string' && typeof row.description === 'string')
    && Array.isArray(data.by_folio) && data.by_folio.every(row => record(row) && typeof row.fund === 'string' && typeof row.folio === 'string' && integer(row.count) && integer(row.amount_minor));
}
// A credit-card bill: its statement, due date (or none stated), amounts and whether it is paid.
export function validCardBill(bill) {
  const day = value => /^\d{4}-\d{2}-\d{2}$/.test(value);
  return record(bill) && typeof bill.email_id === 'string' && typeof bill.issuer === 'string' && day(bill.statement_day)
    && (bill.due_on === null || day(bill.due_on)) && integer(bill.total_minor) && (bill.minimum_minor === null || integer(bill.minimum_minor))
    && ['paid', 'due', 'overdue', 'no_date'].includes(bill.status) && (bill.paid_minor === null || integer(bill.paid_minor));
}
function validPlan(data) {
  const day = value => /^\d{4}-\d{2}-\d{2}$/.test(value);
  const tip = value => value === null || (record(value) && ['amount_minor', 'weekly_minor', 'covers_minor', 'weeks'].every(key => integer(value[key])) && value.covers_minor >= value.amount_minor);
  const gaps = data.festival_dates_missing;
  return identity(data) && day(data.today) && day(data.first_mail) && day(data.festival_dates_checked_on) && typeof data.disclaimer === 'string'
    && (gaps === undefined || (Array.isArray(gaps) && gaps.every(item => record(item) && typeof item.name === 'string' && integer(item.known_until))))
    && Array.isArray(data.festivals) && data.festivals.every(item => record(item) && typeof item.name === 'string' && day(item.day) && integer(item.days_away)
      && typeof item.moon === 'boolean' && tip(item.suggestion) && (item.why_none === null || typeof item.why_none === 'string')
      && (item.last === null || (record(item.last) && day(item.last.day) && day(item.last.from) && day(item.last.to))))
    && record(data.trips) && Array.isArray(data.trips.upcoming) && data.trips.upcoming.every(trip => record(trip) && day(trip.day) && typeof trip.email_id === 'string' && tip(trip.suggestion))
    && Array.isArray(data.trips.past) && record(data.upcoming) && Array.isArray(data.upcoming.items)
    && data.upcoming.items.every(item => record(item) && ['renewal', 'sip', 'card_bill'].includes(item.kind) && day(item.day) && integer(item.amount_minor))
    && integer(data.upcoming.total_minor) && data.upcoming.total_minor === data.upcoming.items.reduce((sum, item) => sum + item.amount_minor, 0)
    && (data.card_bills === undefined || (Array.isArray(data.card_bills) && data.card_bills.every(validCardBill)));
}
function validLedgerEntry(entry) {
  return record(entry) && positiveInteger(entry.entry_id) && typeof entry.email_id === 'string' && validBookDecision(entry)
    && LEDGER_KINDS.includes(entry.kind) && positiveInteger(entry.amount_minor) && CURRENCIES.includes(entry.currency)
    && typeof entry.merchant === 'string' && timestamp(entry.occurred_at)
    && (entry.renews_on === null || /^\d{4}-\d{2}-\d{2}$/.test(entry.renews_on))
    && (entry.period === null || LEDGER_PERIODS.includes(entry.period)) && typeof entry.evidence === 'string'
    && ['local', 'gemini', 'groq'].includes(entry.source) && integer(entry.revision) && typeof entry.user_corrected === 'boolean'
    && ['bank', 'method', 'account_hint', 'reference', 'payee_address'].every(key => optionalText(entry[key]));
}

const QUESTION_STATUSES = ['running', 'answered', 'unanswerable', 'unverified', 'failed', 'cancelled'];
function validQuestion(item) {
  const answer = item.answer;
  return record(item) && positiveInteger(item.question_id) && typeof item.question === 'string'
    && QUESTION_STATUSES.includes(item.status) && Array.isArray(item.trace)
    && item.trace.every(step => record(step) && integer(step.step) && typeof step.action === 'string')
    && (answer === null || (record(answer) && Array.isArray(answer.sentences) && typeof answer.unanswerable === 'boolean'
      && ['dropped_sentences', 'citations_total', 'citations_verified'].every(key => integer(answer[key]))
      && answer.sentences.every(sentence => record(sentence) && typeof sentence.text === 'string' && Array.isArray(sentence.citations)
        && sentence.citations.length > 0 && sentence.citations.every(citation => record(citation)
          && typeof citation.email_id === 'string' && typeof citation.quote === 'string'))))
    && (item.total_tokens === null || integer(item.total_tokens)) && (item.latency_ms === null || integer(item.latency_ms))
    && timestamp(item.created_at);
}

const BRIEF_STATUSES = ['running', 'ready', 'partial', 'fallback', 'failed'];
const PROPOSAL_TYPES = ['complete_action', 'snooze_action', 'draft_follow_up', 'mark_risky_reviewed'];
function validBrief(row) {
  const brief = row.brief;
  return record(row) && positiveInteger(row.brief_id) && typeof row.brief_date === 'string' && BRIEF_STATUSES.includes(row.status)
    && Array.isArray(row.trace) && (brief === null || (record(brief) && ['agents', 'fallback', 'empty', 'single'].includes(brief.mode)
      && Array.isArray(brief.sections) && brief.sections.every(section => record(section) && typeof section.title === 'string'
        && Array.isArray(section.sentences) && section.sentences.every(sentence => record(sentence) && typeof sentence.text === 'string'
          && Array.isArray(sentence.citations) && (brief.mode === 'fallback' || sentence.citations.length > 0)))
      && Array.isArray(brief.proposals) && brief.proposals.every(item => record(item) && PROPOSAL_TYPES.includes(item.type)
        && ['proposed', 'approved', 'dismissed'].includes(item.state) && typeof item.label === 'string')));
}

function validAction(action) {
  return record(action) && positiveInteger(action.action_id) && typeof action.account_id === 'string' && typeof action.email_id === 'string' && typeof action.fingerprint === 'string'
    && ACTION_TYPES.includes(action.action_type) && typeof action.title === 'string' && typeof action.description === 'string' && typeof action.evidence === 'string'
    && nullableTimestamp(action.due_at) && ['exact_time', 'date_only', 'relative', 'unknown'].includes(action.due_precision)
    && ['low', 'medium', 'high'].includes(action.confidence) && ['gemini', 'groq', 'local_heuristic', 'system'].includes(action.extraction_source)
    && ACTION_STATUSES.includes(action.status) && nullableTimestamp(action.snoozed_until) && integer(action.revision)
    && timestamp(action.created_at) && timestamp(action.updated_at) && nullableTimestamp(action.completed_at)
    && nullableTimestamp(action.analysis_revision) && nullableTimestamp(action.next_reminder_at) && integer(action.delivered_reminder_count);
}

function validActionMutation(action) {
  return record(action) && positiveInteger(action.action_id)
    && typeof action.account_id === 'string' && typeof action.email_id === 'string'
    && ACTION_STATUSES.includes(action.status) && integer(action.revision)
    && nullableTimestamp(action.snoozed_until)
    && nullableTimestamp(action.completed_at) && timestamp(action.updated_at);
}

function validTokenBreakdown(rows, allowedKeys) {
  return Array.isArray(rows) && rows.every(row => record(row) && allowedKeys.includes(row.key)
    && keysAreIntegers(row, ['event_count', 'input_tokens', 'output_tokens', 'total_tokens', 'unknown_events']));
}

function validDailyTrend(rows) {
  return Array.isArray(rows) && rows.length >= 1 && rows.length <= 31
    && rows.every(row => record(row)
      && /^\d{4}-\d{2}-\d{2}$/.test(row.date)
      && timestamp(row.start_at) && timestamp(row.end_at)
      && Date.parse(row.start_at) < Date.parse(row.end_at)
      && keysAreIntegers(row, [
        'event_count', 'input_tokens', 'output_tokens', 'total_tokens',
        'unknown_events', 'provider_billed_tokens',
      ]));
}

export function validateResponse(path, method, data) {
  const route = path.split('?')[0];
  let valid = record(data);
  if (valid && route === '/session') valid = typeof data.csrf_token === 'string' && (method !== 'GET' || (integer(data.generation) && typeof data.connected === 'boolean' && (data.email === null || typeof data.email === 'string') && (data.read_only === undefined || typeof data.read_only === 'boolean')));
  if (valid && method === 'GET' && route === '/status' && data.connectivity !== undefined) valid = record(data.connectivity) && ['ok', 'unreachable'].includes(data.connectivity.gmail) && integer(data.connectivity.failed_checks) && (data.connectivity.retry_in_seconds === null || integer(data.connectivity.retry_in_seconds));
  if (valid && method === 'GET' && route === '/status' && data.ai !== undefined) valid = record(data.ai) && ['ok', 'limited'].includes(data.ai.state) && [null, 'quota', 'busy'].includes(data.ai.reason) && integer(data.ai.waiting) && (data.ai.retry_in_seconds === null || integer(data.ai.retry_in_seconds));
  if (valid && method === 'GET' && route === '/status') valid = identity(data) && ['connected','is_polling','auth_in_progress','purge_pending','auto_mark_read'].every(key => typeof data[key] === 'boolean') && record(data.processing_counts) && record(data.notification_counts) && Array.isArray(data.ingestion_failures);
  if (valid && method === 'GET' && route === '/status') valid = ['ingestion_paused','fetch_next_available','live_monitoring'].every(key => typeof data[key] === 'boolean') && ['active_pending_tasks','live_pending_tasks','backlog_pending_tasks','max_pending_tasks','resume_pending_tasks','current_batch_target_tasks','current_batch_admitted_tasks','workflow_total_tasks','workflow_finished_tasks'].every(key => integer(data[key]));
  if (valid && method === 'GET' && route === '/status') valid = record(data.intelligence_backfill) && typeof data.intelligence_backfill.enabled === 'boolean' && ['eligible','queued','running','retry','complete','dead'].every(key => integer(data.intelligence_backfill[key]));
  if (valid && method === 'GET' && route === '/status' && data.risk !== undefined) valid = record(data.risk) && typeof data.risk.enabled === 'boolean' && ['high','medium','low','high_unreviewed','unscored'].every(key => integer(data.risk[key]));
  if (valid && method === 'GET' && /^\/emails\/[^/]+\/risk$/.test(route)) valid = identity(data) && typeof data.email_id === 'string' && validRisk(data.risk);
  if (valid && method === 'GET' && route === '/status' && data.signals !== undefined) valid = ['captured','eligible','queued','running','retry','complete','dead'].every(key => integer(data.signals[key]));
  if (valid && method === 'POST' && route === '/tasks/retry-all') valid = typeof data.message === 'string' && integer(data.tasks) && integer(data.downloads);
  if (valid && method === 'POST' && route === '/signals/backfill') valid = typeof data.message === 'string' && positiveInteger(data.admitted) && integer(data.eligible);
  if (valid && method === 'GET' && route === '/emails') valid = identity(data) && Array.isArray(data.emails) && data.emails.every(email => record(email) && typeof email.id === 'string' && typeof email.subject === 'string' && typeof email.sender === 'string' && typeof email.created_at === 'string' && [null,'IMPORTANT','UPDATES','SPAM'].includes(email.effective_category) && (email.review_reason === null || (record(email.review_reason) && typeof email.review_reason.code === 'string' && typeof email.review_reason.message === 'string')) && (email.analysis === undefined || validAnalysis(email.analysis)) && (email.decision === undefined || validDecision(email.decision)) && (email.risk === undefined || validRisk(email.risk)) && (email.investment === undefined || email.investment === null || (record(email.investment) && typeof email.investment.description === 'string' && typeof email.investment.known_sender === 'boolean' && typeof email.investment.auth_failed === 'boolean'))) && ['total','limit','offset'].every(key => integer(data[key])) && typeof data.has_more === 'boolean' && ['text','hybrid'].includes(data.search_mode) && typeof data.semantic_available === 'boolean' && record(data.semantic_index) && ['pending','indexed','failed'].every(key => integer(data.semantic_index[key]));
  if (valid && method === 'GET' && route === '/telemetry') valid = identity(data) && record(data.totals) && ['saved','completed','labelled','corrected','confirmed','feedback_events','prediction_attempts'].every(key => integer(data.totals[key])) && record(data.local_model) && typeof data.local_model.ready === 'boolean' && record(data.providers) && record(data.classification_timing) && integer(data.classification_timing.sample_count) && (data.classification_timing.mean_ms === null || (typeof data.classification_timing.mean_ms === 'number' && Number.isFinite(data.classification_timing.mean_ms) && data.classification_timing.mean_ms >= 0));
  if (valid && method === 'GET' && route.endsWith('/history')) valid = identity(data) && Array.isArray(data.feedback) && Array.isArray(data.processing);
  if (valid && ((method === 'POST' && ['/authenticate','/inbox/sync','/ingestion/fetch-next','/intelligence/backfill','/signals/backfill'].includes(route)) || route.startsWith('/jobs/'))) valid = ['string','number'].includes(typeof data.job_id) && typeof data.status === 'string';
  if (valid && method === 'POST' && route === '/intelligence/backfill') valid = typeof data.message === 'string' && ['requested','admitted','eligible','capacity'].every(key => integer(data[key])) && data.requested >= 1 && data.requested <= 100 && data.admitted >= 1 && data.admitted <= data.requested && data.capacity <= 1000;
  if (valid && method === 'GET' && route === '/ledger/summary') valid = identity(data) && /^\d{4}-\d{2}$/.test(data.month) && CURRENCIES.includes(data.currency) && record(data.totals) && Object.entries(data.totals).every(([key, value]) => CURRENCIES.includes(key) && keysAreIntegers(value, ['spent_minor', 'refunds_minor', 'bills_minor', 'count']) && Number.isInteger(value.net_minor) && (value.money_in_minor === undefined || integer(value.money_in_minor))) && Array.isArray(data.trend) && data.trend.every(row => record(row) && /^\d{4}-\d{2}$/.test(row.month) && integer(row.spent_minor) && integer(row.refunds_minor)) && Array.isArray(data.merchants) && data.merchants.every(row => record(row) && typeof row.merchant === 'string' && CURRENCIES.includes(row.currency) && integer(row.spent_minor) && integer(row.count)) && keysAreIntegers(data.scan, ['done', 'not_transaction', 'retry', 'waiting']) && validCalculation(data.calculation) && integer(data.needs_check) && integer(data.needs_check_payments) && (data.today === undefined || /^\d{4}-\d{2}-\d{2}$/.test(data.today))
    && Array.isArray(data.categories) && data.categories.every(row => record(row) && ['key', 'label', 'group'].every(key => typeof row[key] === 'string'))
    && Array.isArray(data.by_category) && data.by_category.every(row => record(row) && typeof row.category === 'string' && typeof row.label === 'string'
      && ['spent_minor', 'refunds_minor', 'count'].every(key => integer(row[key])) && Number.isInteger(row.net_minor))
    && keysAreIntegers(data.invested, ['amount_minor', 'count', 'unstated', 'problems', 'needs_check']) && typeof data.invested.incomplete === 'boolean';
  if (valid && method === 'GET' && route === '/ledger/investments') valid = validInvestments(data);
  if (valid && method === 'GET' && route === '/ledger/entries') valid = identity(data) && Array.isArray(data.entries) && data.entries.every(validLedgerEntry) && ['total', 'limit', 'offset'].every(key => integer(data[key])) && ['all', ...LEDGER_STATUSES].includes(data.status);
  if (valid && method === 'PUT' && route === '/ledger/categories') valid = identity(data) && typeof data.merchant_key === 'string' && (data.category === null || typeof data.category === 'string') && typeof data.message === 'string';
  if (valid && method === 'GET' && route === '/ledger/plan') valid = validPlan(data);
  if (valid && method === 'GET' && route === '/ledger/reminders') valid = identity(data) && typeof data.disclaimer === 'string' && Array.isArray(data.reminders)
    && data.reminders.every(item => record(item) && typeof item.reminder_key === 'string' && ['festival', 'renewal', 'sip', 'trip', 'card_bill'].includes(item.kind)
      && typeof item.title === 'string' && typeof item.body === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(item.event_day));
  if (valid && method === 'POST' && /^\/ledger\/reminders\/.+\/dismiss$/.test(route)) valid = identity(data) && typeof data.message === 'string';
  if (valid && method === 'GET' && route === '/ledger/review') valid = identity(data) && Array.isArray(data.entries) && data.entries.every(validLedgerEntry) && Array.isArray(data.investments)
    && data.investments.every(row => record(row) && ['unstated', 'unverified', 'problem', 'unrecognised'].includes(row.kind) && typeof row.email_id === 'string' && typeof row.why === 'string' && (row.amount_minor === null || integer(row.amount_minor))) && integer(data.total)
    && (data.alerts === undefined || (Array.isArray(data.alerts) && data.alerts.every(row => record(row) && typeof row.email_id === 'string' && typeof row.why === 'string')));
  if (valid && method === 'GET' && route === '/ledger/teach') valid = identity(data) && Array.isArray(data.items) && integer(data.total)
    && data.items.every(item => record(item) && typeof item.payee_key === 'string' && typeof item.name === 'string' && positiveInteger(item.count)
      && record(item.totals) && Object.entries(item.totals).every(([key, value]) => CURRENCIES.includes(key) && integer(value)) && Array.isArray(item.email_ids));
  if (valid && method === 'PUT' && route === '/ledger/teach') valid = identity(data) && typeof data.payee_key === 'string' && ['answer', 'skip'].includes(data.action) && typeof data.message === 'string';
  if (valid && method === 'GET' && route === '/ledger/rules') valid = identity(data) && Array.isArray(data.rules) && integer(data.total)
    && data.rules.every(rule => record(rule) && typeof rule.payee_key === 'string' && typeof rule.name === 'string' && (rule.kind === null || RULE_KINDS.includes(rule.kind))
      && (rule.category === null || typeof rule.category === 'string') && integer(rule.payments) && Array.isArray(rule.aliases));
  if (valid && method === 'DELETE' && /^\/ledger\/rules\/.+$/.test(route)) valid = identity(data) && typeof data.message === 'string';
  if (valid && method === 'PUT' && route === '/ledger/decisions') valid = identity(data) && ['entry', 'subscription'].includes(data.target) && typeof data.key === 'string' && typeof data.message === 'string';
  if (valid && method === 'PATCH' && /^\/ledger\/entries\/\d+$/.test(route)) valid = identity(data) && validLedgerEntry(data.entry) && typeof data.message === 'string';
  if (valid && method === 'GET' && route === '/ledger/subscriptions') valid = identity(data) && Array.isArray(data.subscriptions) && data.subscriptions.every(validSubscription) && Array.isArray(data.insights) && data.insights.every(row => record(row) && typeof row.category === 'string' && Array.isArray(row.merchants) && integer(row.monthly_minor)) && Array.isArray(data.totals) && data.totals.every(row => record(row) && CURRENCIES.includes(row.currency) && integer(row.monthly_minor) && integer(row.count));
  if (valid && method === 'POST' && route === '/questions') valid = positiveInteger(data.question_id) && data.status === 'running' && typeof data.message === 'string';
  if (valid && method === 'GET' && /^\/questions\/\d+$/.test(route)) valid = identity(data) && validQuestion(data);
  if (valid && method === 'GET' && route === '/questions') valid = identity(data) && Array.isArray(data.questions) && data.questions.every(validQuestion);
  if (valid && method === 'GET' && route === '/follow-ups/sent') valid = identity(data) && Array.isArray(data.messages) && data.messages.every(row => record(row) && typeof row.message_id === 'string' && typeof row.thread_id === 'string' && typeof row.subject === 'string' && integer(row.sent_at) && [null, 'waiting', 'replied'].includes(row.reply_state) && (row.waiting_days === null || integer(row.waiting_days))) && typeof data.refreshing === 'boolean' && typeof data.has_more === 'boolean' && integer(data.total);
  if (valid && method === 'GET' && /^\/follow-ups\/drafts\/\d+$/.test(route)) valid = identity(data) && positiveInteger(data.follow_up_id) && ['running', 'drafted', 'copied', 'dismissed', 'failed'].includes(data.status) && (data.text === null || typeof data.text === 'string') && Array.isArray(data.issues) && data.issues.every(item => typeof item === 'string') && Array.isArray(data.summary) && typeof data.thread_id === 'string';
  if (valid && method === 'POST' && route === '/follow-ups/drafts') valid = positiveInteger(data.follow_up_id) && typeof data.message === 'string';
  if (valid && method === 'GET' && route === '/briefs/today') valid = identity(data) && typeof data.scheduled_time === 'string' && (data.brief === null || validBrief(data.brief));
  if (valid && method === 'POST' && route === '/briefs') valid = positiveInteger(data.brief_id) && typeof data.message === 'string';
  const actionMutation = /^\/actions\/\d+(?:\/snooze)?$/.test(route);
  if (valid && actionMutation && ['PATCH', 'POST'].includes(method)) {
    valid = validActionMutation(data);
  }
  if (valid && method !== 'GET' && !actionMutation && !['/session','/authenticate','/inbox/sync','/ingestion/fetch-next','/intelligence/backfill','/feedback/reconcile'].includes(route)) valid = typeof data.message === 'string';
  if (valid && route.startsWith('/jobs/')) valid = ['queued','running','complete','failed','cancelled'].includes(data.status);
  if (valid && method === 'GET' && route === '/telemetry') valid = ['gemini','groq'].every(key => ['unconfigured','configured_unverified','disabled_local_only'].includes(data.providers[key]));
  if (valid && method === 'GET' && route === '/actions') valid = identity(data) && Array.isArray(data.actions) && data.actions.every(validAction) && integer(data.limit) && data.limit >= 1 && data.limit <= 200 && integer(data.offset) && data.offset <= 1000000;
  if (valid && method === 'GET' && route === '/actions/summary') valid = identity(data) && integer(data.total) && integer(data.overdue) && integer(data.due_soon) && keysAreIntegers(data.status_counts, ACTION_STATUSES) && keysAreIntegers(data.reminder_counts, REMINDER_STATUSES) && data.total === ACTION_STATUSES.reduce((sum, key) => sum + data.status_counts[key], 0);
  // Only action types the account has; each a known type with an integer count.
  if (valid && method === 'GET' && route === '/actions/summary' && data.type_counts !== undefined) valid = record(data.type_counts) && Object.entries(data.type_counts).every(([key, value]) => ACTION_TYPES.includes(key) && integer(value));
  if (valid && method === 'GET' && route === '/analytics/tokens') valid = identity(data) && ['day', 'week', 'month'].includes(data.window) && typeof data.timezone === 'string' && timestamp(data.start_at) && timestamp(data.end_at) && Date.parse(data.start_at) < Date.parse(data.end_at) && keysAreIntegers(data.totals, ['event_count', 'input_tokens', 'output_tokens', 'total_tokens', 'unknown_events']) && integer(data.provider_billed_tokens) && validTokenBreakdown(data.providers, TOKEN_PROVIDERS) && validTokenBreakdown(data.operations, TOKEN_OPERATIONS) && validTokenBreakdown(data.count_methods, TOKEN_COUNT_METHODS) && validTokenBreakdown(data.outcomes, TOKEN_OUTCOMES) && validDailyTrend(data.daily);
  if (valid && method === 'GET' && route === '/status') valid = [data.processing_counts,data.notification_counts].every(counts => Object.values(counts).every(integer)) && data.ingestion_failures.every(row => record(row) && typeof row.email_id === 'string' && typeof row.error_code === 'string' && integer(row.attempt_count) && ['retry','dead'].includes(row.status));
  if (valid && method === 'GET' && route === '/status') valid = record(data.semantic_search_index) && ['pending','indexed','failed'].every(key => integer(data.semantic_search_index[key]));
  if (valid && method === 'GET' && route.endsWith('/history')) valid = data.feedback.every(row => record(row) && integer(row.revision_id) && [null,'IMPORTANT','UPDATES','SPAM'].includes(row.label) && typeof row.created_at === 'string' && ['pending','indexed','failed'].includes(row.indexing_state)) && data.processing.every(row => record(row) && typeof row.stage === 'string' && typeof row.outcome === 'string' && typeof row.created_at === 'string');
  if (valid && method === 'GET' && route === '/telemetry' && data.mode !== undefined) valid = record(data.mode) && typeof data.mode.local_only === 'boolean';
  if (valid && method === 'GET' && route === '/telemetry') valid = ['gemini','groq'].every(key => data.providers[key] === 'disabled_local_only' ? data.mode?.local_only === true : data.mode?.local_only !== true);
  if (!valid) throw new Error('Unexpected server response. Refresh the page; the frontend and API may need restarting together.');
}
