import { lazy, Suspense, useEffect, useState, useTransition } from 'react';
import { ArrowLeft, Check, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, IndianRupee, ListChecks, Pencil, PiggyBank, Receipt, Repeat, RotateCcw, ShieldCheck, TriangleAlert, Undo2, X } from 'lucide-react';
import { Surface, SectionTitle } from './ui/Surface';
import { SourceEmailDialog } from './SourceEmailDialog';
import { CategorySelect, InvestmentTrend, MyRules, PlanAhead, RenewalCalendar, ReviewQueue, SpendingCalendar, SubscriptionHistory, TransactionFilters } from './MoneyViews';
import { MoneyDashboard, RenewalStrip } from './MoneyDashboard';
import { PaymentLines } from './MoneyBreakdown';
import { FIGURE_ROWS, useMonthEntries } from '../moneyEntries';
import { MORE, SERIES } from '../chartPalette';
import { bankLine, daysUntil, formatDay, formatMoney, KIND_LABELS, METHOD_LABELS, monthLabel, monthlyWorking, OVERRULABLE, parseMoney, shiftMonth, SOURCE_LABELS, STATUS_LABELS, SUBSCRIPTION_STATUS } from '../money';
import { formatEmailTime } from '../dashboard';

const Donut = lazy(() => import('./MoneyCharts').then(module => ({ default: module.Donut })));

// List filters. "Needs your check" is not one of them: it means one thing
// everywhere, the queue across all months (payments and investment
// confirmations), opened by its own button with the same count.
const FILTERS = [['all', 'All'], ['counted', 'Counted'], ['not_counted', 'Not counted']];

// The working behind the month's numbers: what was added, what was left out
// and why. Collapsed by default; "What was counted" on the dashboard opens it.
// Each "Show them" lists, right here, the payments that make that number.
function Calculation({ calculation, totals, bills, needsCheck, api, month, showReview }) {
  const { currency, spent, refunds, not_counted: leftOut } = calculation;
  const money = minor => formatMoney(minor, currency);
  const [open, setOpen] = useState(null);
  const state = useMonthEntries(api, month, open !== null);
  const toggle = key => setOpen(previous => (previous === key ? null : key));
  const rows = key => state.entries.filter(entry => entry.currency === currency && (
    FIGURE_ROWS[key] ? FIGURE_ROWS[key](entry) : entry.status !== 'counted' && entry.reason === key));
  const lines = (key, total, sign) => open === key && <div className='working-lines'>
    {state.status === 'loading' && <p className='usage-note' role='status'><span className='money-spinner' aria-hidden='true' />Loading the payments…</p>}
    {state.status === 'error' && <p className='section-error' role='alert'>{state.error}</p>}
    {state.status === 'ready' && <PaymentLines rows={rows(key)} currency={currency} total={total} sign={sign} />}
  </div>;
  const show = (key, label = 'Show them') => <button type='button' className='link-button' aria-expanded={open === key} onClick={() => toggle(key)}>
    {open === key ? 'Hide' : label}</button>;
  return <details className='money-calculation' id='money-working'>
    <summary><ListChecks size={15} aria-hidden='true' />How these numbers were calculated
      <span className='summary-line'>{money(spent.amount_minor)} spent from {spent.count} payment{spent.count === 1 ? '' : 's'}{leftOut.length ? ` · ${leftOut.reduce((sum, item) => sum + item.count, 0)} left out` : ''}</span>
      <ChevronDown size={14} aria-hidden='true' className='summary-chevron' /></summary>
    <ol className='money-working'>
      <li><span>Spent</span><strong>{money(spent.amount_minor)}</strong>
        <small>The sum of {spent.count} counted payment{spent.count === 1 ? '' : 's'} (purchases, subscription charges, bills and debits). {show('spent')}</small>
        {lines('spent', spent.amount_minor)}</li>
      <li><span>Refunds</span><strong>− {money(refunds.amount_minor)}</strong>
        <small>The sum of {refunds.count} counted refund{refunds.count === 1 ? '' : 's'}. {refunds.count > 0 && show('refunds')}</small>
        {lines('refunds', refunds.amount_minor, '− ')}</li>
      <li className='money-working-total'><span>Net</span><strong>{money(totals.net_minor)}</strong>
        <small>{money(spent.amount_minor)} − {money(refunds.amount_minor)}</small></li>
    </ol>
    {leftOut.length > 0 ? <>
      <h4>Not added to these totals</h4>
      <ul className='money-left-out'>{leftOut.map(item => <li key={item.reason} className={item.needs_check ? 'needs-check' : ''}>
        <div><strong>{item.label}</strong><small>{item.explanation}</small></div>
        <span>{item.reason === 'investment' ? 'Total under Invested' : `${item.count} · ${money(item.amount_minor)}`}</span>
        {item.needs_check ? <button type='button' className='link-button' onClick={showReview}>Check them</button> : show(item.reason, 'Show')}
        {lines(item.reason, item.reason === 'investment' ? undefined : item.amount_minor)}
      </li>)}</ul>
    </> : <p className='breakdown-empty'>Every payment found this month is counted.</p>}
    <p className='money-rules'>Amounts are read from each email on this computer and must appear in the quoted text shown with the payment.
      {bills ? ' Bills are added to spent when they arrive; the later payment of the same bill is its proof, not a second payment, and a credit-card statement is never added (its purchases are). Don’t count removes a bill you will not pay.' : ''}
      {needsCheck ? ` ${needsCheck} payment${needsCheck === 1 ? '' : 's'} across all months wait for your check and stay out of every total until you decide.` : ''}</p>
  </details>;
}

// One payment in two compact lines: what, when, its category (a one-click
// menu) and status, the amount; then why, the quote and the actions.
function EntryRow({ entry, categories, disabled, mutate, onSource }) {
  const [editing, setEditing] = useState(false);
  const [amount, setAmount] = useState((entry.amount_minor / 100).toFixed(2));
  const [merchant, setMerchant] = useState(entry.merchant);
  const [kind, setKind] = useState(entry.kind);
  const minor = parseMoney(amount);
  const decide = decision => mutate('ledger-decision-' + entry.email_id, '/ledger/decisions',
    { method: 'PUT', body: { target: 'entry', key: entry.email_id, decision } });
  const save = async event => {
    event.preventDefault();
    if (minor == null || !merchant.trim()) return;
    const changes = { expected_revision: entry.revision };
    if (minor !== entry.amount_minor) changes.amount_minor = minor;
    if (merchant.trim() !== entry.merchant) changes.merchant = merchant.trim();
    if (kind !== entry.kind) changes.kind = kind;
    if (Object.keys(changes).length === 1) { setEditing(false); return; }
    if (await mutate('ledger-' + entry.entry_id, '/ledger/entries/' + entry.entry_id, { method: 'PATCH', body: changes })) setEditing(false);
  };
  const canCount = !entry.decision && entry.status !== 'counted' && OVERRULABLE.includes(entry.reason);
  const canExclude = !entry.decision && entry.status !== 'not_counted';
  const sign = entry.status === 'counted' && entry.reason === 'refund' ? '+' : '';
  return <li className={'money-entry ' + entry.kind + ' status-' + entry.status}>
    <div className='entry-line'>
      <span className='entry-merchant'><strong>{entry.merchant_display}</strong>
        <small className='money-entry-meta'>{formatEmailTime(entry.occurred_at)} · {KIND_LABELS[entry.kind]}{entry.user_corrected ? ' · corrected by you' : ''}{entry.payee_rule ? ' · your rule' : ''}</small>
        {entry.bank && <small className='money-entry-bank'>{bankLine(entry)}</small>}</span>
      {categories && <CategorySelect entry={entry} categories={categories} disabled={disabled} mutate={mutate} />}
      <span className={'money-status ' + entry.status}><span className='money-status-chip'>{STATUS_LABELS[entry.status]}</span></span>
      <span className='money-amount'>{sign}{formatMoney(entry.amount_minor, entry.currency)}</span>
    </div>
    <div className='entry-detail'>
      <p className='entry-reason'><strong>{entry.reason_label}.</strong> {entry.reason_text}{entry.related_to ? ` (see #${entry.related_to})` : ''}{entry.decision ? ' Your choice.' : ''}
        {entry.evidence ? <q className='entry-quote' title={entry.evidence}>{entry.evidence}</q> : <span className='entry-quote missing'>No quote was found for this amount.</span>}</p>
      <div className='entry-actions'>
        {canCount && <button className='button ghost compact' disabled={disabled} onClick={() => decide('count')}><Check size={13} />Count it</button>}
        {canExclude && <button className='button ghost compact' disabled={disabled} onClick={() => decide('exclude')}><X size={13} />Don&apos;t count</button>}
        {entry.decision && <button className='button ghost compact' disabled={disabled} onClick={() => decide(null)}><RotateCcw size={13} />Undo my choice</button>}
        <button className='button ghost compact' onClick={() => onSource(entry)}><Receipt size={13} />Open source</button>
        <button className='button ghost compact' disabled={disabled} aria-expanded={editing} onClick={() => setEditing(value => !value)}><Pencil size={13} />{editing ? 'Cancel' : 'Correct'}</button>
        <span className='money-source' title='How this amount was found'>{SOURCE_LABELS[entry.source]}</span>
      </div>
    </div>
    {editing && <form className='money-edit' onSubmit={save} onKeyDown={event => { if (event.key === 'Escape') setEditing(false); }}>
      <label>Amount ({entry.currency})<input inputMode='decimal' value={amount} onChange={event => setAmount(event.target.value)} aria-invalid={minor == null} /></label>
      <label>Merchant<input value={merchant} maxLength={80} onChange={event => setMerchant(event.target.value)} /></label>
      <label>Kind<select value={kind} onChange={event => setKind(event.target.value)}>
        {Object.entries(KIND_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <button type='submit' className='button primary compact' disabled={disabled || minor == null || !merchant.trim()}>Save correction</button>
    </form>}
  </li>;
}

function SubscriptionRow({ item, disabled, mutate, onSource }) {
  const decide = decision => mutate('ledger-subscription-' + item.key, '/ledger/decisions',
    { method: 'PUT', body: { target: 'subscription', key: item.key, decision } });
  const days = daysUntil(item.renews_on);
  return <li className={'money-subscription ' + item.status}>
    <div className='money-subscription-main'>
      <div>
        <strong>{item.merchant}</strong>
        <small>{monthlyWorking(item)} · {item.basis} · {item.charges} charge{item.charges === 1 ? '' : 's'} seen</small>
      </div>
      <span className={'money-status-chip ' + item.status}>{SUBSCRIPTION_STATUS[item.status]}</span>
    </div>
    <p className='money-entry-meta'>{item.status_reason}{item.status === 'active' ? ` Renews ${formatDay(item.renews_on)}${days >= 0 ? ` (in ${days} day${days === 1 ? '' : 's'})` : ''}.` : ''}</p>
    {item.cancel_evidence && <q className='signal-evidence'>{item.cancel_evidence}</q>}
    <div className='actions money-entry-actions'>
      {item.status === 'active' && !item.decision && <>
        <button className='button ghost compact' disabled={disabled} onClick={() => decide('cancelled')}><X size={13} />I cancelled it</button>
        <button className='button ghost compact' disabled={disabled} onClick={() => decide('not_subscription')}><CircleHelp size={13} />Not a subscription</button>
      </>}
      {['ended', 'cancelled'].includes(item.status) && !item.decision && <button className='button ghost compact' disabled={disabled} onClick={() => decide('active')}><Check size={13} />Still paying</button>}
      {item.decision && <button className='button ghost compact' disabled={disabled} onClick={() => decide(null)}><RotateCcw size={13} />Undo my choice</button>}
      <button className='button ghost compact' onClick={() => onSource({ email_id: item.email_id, evidence: item.evidence })}><Receipt size={13} />Last charge</button>
      {item.cancel_email_id && <button className='button ghost compact' onClick={() => onSource({ email_id: item.cancel_email_id, evidence: item.cancel_evidence })}><Receipt size={13} />Cancellation email</button>}
    </div>
  </li>;
}

const SOURCE_NAMES = { distributor: 'Distributor confirmation', registrar: 'Fund house confirmation', platform: 'Investing app confirmation' };
const CHECKS = { 'printed total': "matches the table's printed total", 'units x NAV': 'units × NAV equals the amount' };

// SIPs and fund purchases, counted once per installment from the
// confirmations (the distributor's table and the fund houses' own emails).
function Investments({ data, onSource }) {
  if (!data) return null;
  const money = minor => formatMoney(minor, 'INR');
  const month = monthLabel(data.month);
  const proofCount = data.installments.reduce((sum, item) => sum + item.proofs.length, 0);
  return <section className='money-investments' aria-label='Invested'>
    <h3><PiggyBank size={16} aria-hidden='true' />Invested in {month} <strong>{money(data.invested_minor)}</strong></h3>
    {data.count > 0 || data.unstated > 0 ? <>
      <p className='money-equation'>
        {data.funds.map(item => item.fund + ' ' + money(item.amount_minor)).join(' + ')}{data.funds.length ? ' = ' : ''}<strong>{money(data.invested_minor)}</strong>
        <small>{data.count} installment{data.count === 1 ? '' : 's'} in {data.funds.length} fund{data.funds.length === 1 ? '' : 's'}, proved by {proofCount} confirmation email{proofCount === 1 ? '' : 's'}. Each installment is counted once however many emails confirm it, and only when its amount is proved: a distributor's table must add up to the total printed in it, and a fund house's or investing app's confirmation must satisfy units × NAV = amount. Everything is read on this computer; investment emails reach AI services only as "an investment record". Investments are never added to spent.</small>
      </p>
      {/* Each fund with its installments: a fund's total is several SIPs, never one payment. */}
      <ul className='invest-funds' aria-label='Each fund and its installments'>{data.funds.map(fund => {
        const parts = data.installments.filter(item => item.counted && item.fund === fund.fund && item.amount_minor !== null);
        return <li key={fund.fund}>
          <span className='invest-fund-name'><strong>{fund.fund}</strong><small>{fund.count} SIP installment{fund.count === 1 ? '' : 's'}</small></span>
          <span className='invest-fund-parts'>{parts.length > 1 ? parts.map(item => money(item.amount_minor)).join(' + ') + ' =' : ''}</span>
          <strong className='money-amount'>{money(fund.amount_minor)}</strong>
        </li>;
      })}</ul>
      {data.incomplete && <p className='money-warning' role='status'><TriangleAlert size={14} aria-hidden='true' />
        Incomplete: {data.incomplete.found} of your usual {data.incomplete.usual} installments have a confirmation saved for {month}{data.incomplete.missing_funds.length ? ` (no confirmation found for ${data.incomplete.missing_funds.join(', ')})` : ''}. Missing installments are not estimated.</p>}
      {data.unstated > 0 && <p className='money-warning'><TriangleAlert size={14} aria-hidden='true' />
        {data.unstated_emails} confirmation email{data.unstated_emails === 1 ? '' : 's'} do not state an amount (the fund house leaves it out), so {data.unstated === 1 ? 'that installment is' : 'those installments are'} listed but not added.</p>}
      {data.unverified > 0 && <p className='money-warning'><TriangleAlert size={14} aria-hidden='true' />
        {data.unverified} confirmation{data.unverified === 1 ? ' states an amount that' : 's state amounts that'} could not be cross-checked (no units and NAV, and no distributor table), so {data.unverified === 1 ? 'it is' : 'they are'} listed but not added. Open the email to check it.</p>}
      {data.net_of_stamp_duty && <p className='money-rules'>Where only the fund house confirmed an installment, its amount is the one it states, which is after stamp duty (a few paise less than the installment).</p>}
      <details className='money-installments'>
        <summary>All {data.installments.length} installment{data.installments.length === 1 ? '' : 's'} with their proof</summary>
        <ul>{data.installments.map((item, index) => <li key={index}>
          <div><strong>{item.fund}</strong><small>{item.scheme} · folio {item.folio} · {formatDay(item.trade_date)}{item.reference ? ' · transaction ' + item.reference : ''}
            {item.check ? ' · ' + CHECKS[item.check] : ''}{!item.counted ? ' · not added' : ''}</small></div>
          <span className={'money-amount' + (item.counted ? '' : ' muted')}>{item.amount_minor === null ? 'Amount not stated' : money(item.amount_minor)}</span>
          <div className='actions'>{item.proofs.map(proof => <button key={proof.email_id} className='button ghost compact' onClick={() => onSource(proof)}><Receipt size={13} />{SOURCE_NAMES[proof.source]}</button>)}</div>
        </li>)}</ul>
      </details>
    </> : <p className='breakdown-empty'>No investment confirmations found for {month}.</p>}
    {data.in_spam?.length > 0 && <p className='money-warning' role='status'><TriangleAlert size={14} aria-hidden='true' />
      {data.in_spam.length} investment record{data.in_spam.length === 1 ? ' was' : 's were'} sorted into Spam. {data.in_spam.length === 1 ? 'It is' : 'They are'} still counted here; check {data.in_spam.length === 1 ? 'it' : 'them'} in Inbox under Spam, and correct the label so similar mail is not marked as spam again.
      <button type='button' className='link-button' onClick={() => onSource({ email_id: data.in_spam[0].email_id, evidence: '' })}>Open the latest</button></p>}
    {data.schedule && <p className='money-rules'>Last SIP debit notice: {money(data.schedule.amount_minor)} for {data.schedule.installments} installments, debited on {formatDay(data.schedule.debit_on)}. A notice is a schedule, never counted. <button type='button' className='link-button' onClick={() => onSource({ email_id: data.schedule.email_id, evidence: data.schedule.evidence })}>Open notice</button></p>}
    {data.unrecognised.length > 0 && <ul className='money-left-out'>{data.unrecognised.map(item => <li key={item.email_id} className='needs-check'>
      <div><strong>Needs your check: a confirmation MailMind cannot read yet</strong><small>{item.description}. Its layout is not one MailMind knows, so it is not counted rather than guessed.</small></div>
      <button type='button' className='link-button' onClick={() => onSource({ email_id: item.email_id, evidence: '' })}>Open</button>
    </li>)}</ul>}
    {data.bank_payments?.length > 0 && <section className='money-bank-payments' aria-label='Paid to funds from your bank'>
      <h4>Paid to funds from your bank ({data.bank_payments.length})</h4>
      <p className='money-rules'>Bank alerts for payments to a fund or broker. They are never added to Invested: only the fund&apos;s own confirmation is. A payment with a matching confirmation (same amount within 3 days) names its fund.</p>
      <ul className='money-left-out'>{data.bank_payments.map(item => <li key={item.email_id}>
        <div><strong>{item.payee}</strong><small>{item.bank} · {formatDay(item.day)} · {item.confirmed_fund ? 'confirmed: ' + item.confirmed_fund : 'no fund confirmation found yet'}</small></div>
        <span className='money-amount'>{money(item.amount_minor)}</span>
        <button type='button' className='link-button' onClick={() => onSource({ email_id: item.email_id, evidence: '' })}>Open</button>
      </li>)}</ul>
    </section>}
    {data.orders > 0 && <p className='money-rules'>{data.orders} platform order email{data.orders === 1 ? '' : 's'} (for example "SIP order placed") {data.orders === 1 ? 'is' : 'are'} not counted: an order is not an allotment, and the fund house's own confirmation is what counts.</p>}
    {data.problems.length > 0 && <ul className='money-left-out'>{data.problems.map(item => <li key={item.email_id} className='needs-check'>
      <div><strong>Not used: {item.subject}</strong><small>{item.why}</small></div>
      <button type='button' className='link-button' onClick={() => onSource({ email_id: item.email_id, evidence: '' })}>Open</button>
    </li>)}</ul>}
  </section>;
}

function Subscriptions({ data, currency, disabled, mutate, onSource }) {
  const all = data?.subscriptions || [];
  const active = all.filter(item => item.status === 'active');
  const rest = all.filter(item => item.status !== 'active');
  const total = (data?.totals || []).find(item => item.currency === currency);
  const parts = active.filter(item => item.currency === currency);
  return <section className='usage-breakdown money-subscriptions-section'>
    <h3>Subscriptions</h3>
    <p className='money-equation' aria-label='Monthly subscription total'>
      {parts.length ? <>{parts.map(item => formatMoney(item.monthly_minor, currency)).join(' + ')} = <strong>{formatMoney(total?.monthly_minor ?? 0, currency)} a month</strong></>
        : <>No active subscriptions: <strong>{formatMoney(0, currency)} a month</strong></>}
      <small>Only active subscriptions are added. A cancelled or ended one stops counting from the day it ended; its past charges stay in the months they were paid.</small>
    </p>
    {(data?.insights || []).map(item => <p key={item.category} className='money-insight'><Repeat size={13} aria-hidden='true' />You pay for {item.merchants.length} {item.category} services ({item.merchants.join(', ')}): {formatMoney(item.monthly_minor, item.currency)} a month.</p>)}
    {active.length ? <ul className='money-subscriptions'>{active.map(item => <SubscriptionRow key={item.key + (item.decision || '')} item={item} disabled={disabled} mutate={mutate} onSource={onSource} />)}</ul>
      : <p className='breakdown-empty'>No active recurring charges found.</p>}
    {rest.length > 0 && <details className='money-ended'>
      <summary>Ended, cancelled or removed ({rest.length}): not in the total</summary>
      <ul className='money-subscriptions'>{rest.map(item => <SubscriptionRow key={item.key + (item.decision || '')} item={item} disabled={disabled} mutate={mutate} onSource={onSource} />)}</ul>
    </details>}
  </section>;
}

const VIEWS = [['overview', 'Overview'], ['transactions', 'Transactions'], ['subscriptions', 'Subscriptions'], ['investments', 'Investments'], ['plan', 'Plan ahead'], ['review', 'Needs your check']];

// Subscriptions on their own page: the share of each, and when they renew.
function SubscriptionShare({ data, currency }) {
  const active = (data?.subscriptions || []).filter(item => item.status === 'active' && item.currency === currency)
    .sort((a, b) => b.monthly_minor - a.monthly_minor || a.key.localeCompare(b.key));
  if (!active.length) return null;
  const total = active.reduce((sum, item) => sum + item.monthly_minor, 0);
  // Every subscription its own slice (none folded into "Other").
  const parts = active.map((item, index) => ({ key: item.key, label: item.merchant, value: item.monthly_minor, color: SERIES[index] || MORE }));
  return <section className='dash-tile' aria-label='Subscription share'>
    <header><h3>Where the {formatMoney(total, currency)} a month goes</h3></header>
    <div className='share-row'>
      <Suspense fallback={null}><Donut parts={parts} total={total} currency={currency} centre='a month' label={'Active subscriptions: ' + formatMoney(total, currency) + ' a month'} /></Suspense>
      <div><h4 className='dash-subhead'>Next 12 months</h4><RenewalStrip subscriptions={active} /></div>
    </div>
  </section>;
}

export function MoneyPanel({ snapshot, loading = false, query, setQuery, disabled, mutate, api, openSource }) {
  const ledger = snapshot.ledger;
  const [source, setSource] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const [exportNote, setExportNote] = useState('');
  const [day, setDay] = useState('');
  // Switching sections renders a new view; the old one stays until it is ready.
  const [switching, startSwitch] = useTransition();
  const month = ledger?.summary?.month;
  const view = query.ledgerView || 'overview';
  // Keyboard: Left and Right change the month (not while typing).
  useEffect(() => {
    if (!month) return undefined;
    const onKey = event => {
      if (!['ArrowLeft', 'ArrowRight'].includes(event.key) || event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.target.closest('input, select, textarea, [role="tab"], [contenteditable="true"]')) return;
      if (document.getElementById('panel-money')?.hidden || ['review', 'plan'].includes(view)) return;
      event.preventDefault();
      setQuery(previous => ({ ...previous, ledgerMonth: shiftMonth(month, event.key === 'ArrowLeft' ? -1 : 1), ledgerOffset: 0 }));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [month, view, setQuery]);
  if (!ledger || ledger.state === 'disabled') return <Surface className='money-panel'><p className='empty-state'>The Money tab is switched off. Set MAILMIND_LEDGER_ENABLED=true and restart MailMind.</p></Surface>;
  if (ledger.state === 'unavailable') return <Surface className='money-panel'><p className='empty-state'>Connect Google to see this account&apos;s spending.</p></Surface>;
  if (ledger.state === 'error' || !ledger.summary) return <Surface className='money-panel'><div className='section-error' role='alert'><strong>Spending could not be loaded.</strong><p>{ledger.error?.message}</p></div></Surface>;
  const summary = ledger.summary;
  const currency = summary.currency;
  const categories = summary.categories;
  const totals = summary.totals[currency] || { spent_minor: 0, refunds_minor: 0, bills_minor: 0, net_minor: 0, count: 0 };
  const subscriptionData = ledger.subscriptions;
  const active = (subscriptionData?.subscriptions || []).filter(item => item.status === 'active' && item.currency === currency);
  const monthly = (subscriptionData?.totals || []).find(item => item.currency === currency)?.monthly_minor ?? 0;
  const status = FILTERS.some(([value]) => value === query.ledgerStatus) ? query.ledgerStatus : 'all';
  // One number from the server, the same as the queue's length.
  const reviewCount = summary.needs_check;
  const top = () => {
    const panel = document.getElementById('panel-money');
    if (panel && panel.getBoundingClientRect().top < 0) {
      const calm = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      panel.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' });
    }
  };
  const setView = value => { setDay(''); startSwitch(() => setQuery(previous => ({ ...previous, ledgerView: value, ledgerOffset: 0 }))); top(); };
  const listBusy = loading || switching;
  // Dashboard drill-down: open Transactions with exactly these filters.
  const drill = ({ status: wanted = 'all', category = '', kind = '', search = '', method = '', allMonths = false }) => {
    setDay('');
    setQuery(previous => ({ ...previous, ledgerView: 'transactions', ledgerStatus: wanted, ledgerCategory: category, ledgerKind: kind,
      ledgerSearch: search, ledgerMethod: method, ledgerAllMonths: allMonths, ledgerOffset: 0 }));
    top();
  };
  const goMonth = delta => setQuery(previous => ({ ...previous, ledgerMonth: shiftMonth(month, delta), ledgerOffset: 0 }));
  const exportCsv = async () => {
    setExporting(true); setExportError(''); setExportNote('');
    const params = new URLSearchParams();
    // A month with no payments would give a file with headers only: export
    // every month instead, and say so (the list shows the same filters).
    const emptyMonth = !query.ledgerAllMonths && (ledger.entries?.total ?? 0) === 0;
    if (!query.ledgerAllMonths && !emptyMonth) params.set('month', month);
    if (status !== 'all') params.set('status', status);
    if (query.ledgerCategory) params.set('category', query.ledgerCategory);
    if (query.ledgerKind) params.set('kind', query.ledgerKind);
    if (query.ledgerMethod) params.set('method', query.ledgerMethod);
    if (query.ledgerSearch) params.set('search', query.ledgerSearch);
    try {
      const { blob, name } = await api.download('/ledger/export.csv?' + params);
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob); link.download = name;
      document.body.appendChild(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      if (emptyMonth) setExportNote('Nothing in ' + monthLabel(month) + ' with these filters, so the file has every month.');
    } catch (failure) { setExportError(failure.message); } finally { setExporting(false); }
  };
  const others = Object.entries(summary.totals).filter(([key]) => key !== currency);
  const labelOf = key => categories.find(item => item.key === key)?.label || key;
  // The filters in force, each removable with one click.
  const chips = [
    status !== 'all' && { key: 'status', label: STATUS_LABELS[status], clear: { ledgerStatus: 'all' } },
    query.ledgerCategory && { key: 'category', label: labelOf(query.ledgerCategory), clear: { ledgerCategory: '' } },
    query.ledgerKind && { key: 'kind', label: KIND_LABELS[query.ledgerKind], clear: { ledgerKind: '' } },
    query.ledgerMethod && { key: 'method', label: 'Paid by ' + (METHOD_LABELS[query.ledgerMethod] || query.ledgerMethod), clear: { ledgerMethod: '' } },
    query.ledgerSearch && { key: 'search', label: '"' + query.ledgerSearch + '"', clear: { ledgerSearch: '' } },
    query.ledgerAllMonths && { key: 'months', label: 'All months', clear: { ledgerAllMonths: false } },
    day && { key: 'day', label: formatDay(day), clear: null },
  ].filter(Boolean);
  const allEntries = ledger.entries?.entries || [];
  const entries = day ? allEntries.filter(entry => new Date(entry.occurred_at).toLocaleDateString('en-CA') === day) : allEntries;
  const statusChips = <div className='window-selector money-filters' role='group' aria-label='Show transactions'>
    {FILTERS.map(([value, label]) => <button key={value} className={'filter-chip' + (status === value ? ' active' : '')} aria-pressed={status === value}
      onClick={() => setQuery(previous => ({ ...previous, ledgerStatus: value, ledgerOffset: 0 }))}>{label}</button>)}
    <button type='button' className='filter-chip money-review-link' onClick={() => setView('review')}
      title='Payments from every month and investment confirmations that are in no total until you decide'>Needs your check<span className='money-count'>{reviewCount}</span></button>
  </div>;
  const entryList = (title, full) => <section className='money-entries' id='money-transactions' aria-label='Transactions'>
    {full && <div className='money-back'>
      <button type='button' className='link-button' onClick={() => setView('overview')}><ArrowLeft size={13} aria-hidden='true' />Overview</button>
    </div>}
    {full && !query.ledgerAllMonths && <SpendingCalendar summary={summary} selected={day} onDay={value => setDay(previous => previous === value ? '' : value)} />}
    <h3>{title} <small>({day ? entries.length : ledger.entries?.total ?? 0}{status === 'all' ? '' : ' ' + STATUS_LABELS[status].toLowerCase()})</small></h3>
    {/* One row: which payments (All, Counted, Not counted), then search and the filters beside them. */}
    {full && <TransactionFilters query={query} setQuery={setQuery} categories={categories} kinds={KIND_LABELS}
      methods={[...(summary.by_method || []), { method: 'card_bill', count: summary.cards?.card_bill_rows || 0 }]} methodLabels={METHOD_LABELS} onExport={exportCsv} exporting={exporting}>
      {statusChips}
    </TransactionFilters>}
    {/* The filters in force sit with the filters, each removable with one click. */}
    {full && chips.length > 0 && <div className='filters-in-use'>
      <span>Showing:</span>
      <ul className='filter-chips' aria-label='Filters in use'>{chips.map(chip => <li key={chip.key}>
        <button type='button' onClick={() => chip.clear ? setQuery(previous => ({ ...previous, ...chip.clear, ledgerOffset: 0 })) : setDay('')} aria-label={'Remove filter: ' + chip.label}>{chip.label}<X size={12} aria-hidden='true' /></button>
      </li>)}</ul>
      <button type='button' className='link-button' onClick={() => { setDay(''); setQuery(previous => ({ ...previous, ledgerStatus: 'all', ledgerCategory: '', ledgerKind: '', ledgerMethod: '', ledgerSearch: '', ledgerAllMonths: false, ledgerOffset: 0 })); }}>Clear all</button>
    </div>}
    {!full && statusChips}
    {exportError && <p className='section-error' role='alert'>{exportError}</p>}
    {exportNote && <p className='usage-note' role='status'>{exportNote}</p>}
    {/* While payments load (a filter, the month or a page changed) the rows are covered;
        the search and filters above stay usable. */}
    <div className={'money-list-area' + (listBusy ? ' loading' : '')} aria-busy={listBusy}>
    {listBusy && <div className='money-list-loading' role='status'><span className='money-spinner large' aria-hidden='true' />Loading transactions…</div>}
    {entries.length ? <ul>{entries.map(entry => <EntryRow key={[entry.entry_id, entry.revision, entry.status, entry.decision, entry.category].join(':')} entry={entry} categories={categories} disabled={disabled} mutate={mutate} onSource={setSource} />)}</ul>
      : <p className='breakdown-empty'>{status === 'all' && !query.ledgerCategory && !query.ledgerSearch && !query.ledgerKind && !query.ledgerMethod && !day ? 'No transactions found in this month’s saved mail.' : 'Nothing matches these filters.'}</p>}
    {!day && ledger.entries && ledger.entries.total > ledger.entries.limit && <div className='actions'>
      <button className='button ghost compact' disabled={!query.ledgerOffset} onClick={() => setQuery(previous => ({ ...previous, ledgerOffset: Math.max(0, previous.ledgerOffset - 50) }))}><Undo2 size={13} />Newer</button>
      <button className='button ghost compact' disabled={ledger.entries.offset + ledger.entries.limit >= ledger.entries.total} onClick={() => setQuery(previous => ({ ...previous, ledgerOffset: previous.ledgerOffset + 50 }))}>Older</button>
    </div>}
    </div>
  </section>;
  return <Surface className='money-panel'>
    <SectionTitle icon={<IndianRupee size={18} />} eyebrow='From your receipts' title='Money' aside={<span className='assurance-badge'><ShieldCheck size={12} aria-hidden='true' />Amounts never leave this computer</span>} />
    <div className={'money-updating' + (loading ? ' visible' : '')} role='status' aria-live='polite'>{loading ? <><span className='money-spinner' aria-hidden='true' />Updating...</> : ''}</div>
    <div className='money-toolbar'>
      <nav className='money-views' aria-label='Money sections'>
        {VIEWS.map(([value, label]) => <button key={value} type='button' className={'filter-chip' + (view === value ? ' active' : '')} aria-pressed={view === value} onClick={() => setView(value)}>
          {label}{value === 'review' && reviewCount ? <span className='money-count'>{reviewCount}</span> : null}</button>)}
      </nav>
      {!['review', 'plan'].includes(view) && <div className='window-selector money-month' role='group' aria-label='Month'>
        <button className='filter-chip' aria-label='Previous month' title='Previous month (Left arrow)' onClick={() => goMonth(-1)}><ChevronLeft size={14} /></button>
        <strong>{monthLabel(month)}</strong>
        <button className='filter-chip' aria-label='Next month' title='Next month (Right arrow)' onClick={() => goMonth(1)}><ChevronRight size={14} /></button>
        {summary.today && <span className='money-today'>Today, <time dateTime={summary.today}>{formatDay(summary.today)}</time>
          {summary.today.slice(0, 7) !== month && <button type='button' className='link-button' onClick={() => setQuery(previous => ({ ...previous, ledgerMonth: summary.today.slice(0, 7), ledgerOffset: 0 }))}>This month</button>}</span>}
      </div>}
    </div>
    <div className={'money-body' + (loading && view !== 'transactions' ? ' busy' : '')} aria-busy={loading || switching}>
    {view === 'overview' && <MoneyDashboard summary={summary} ledger={ledger} monthly={monthly} activeCount={active.length} reviewCount={reviewCount} onSource={setSource}
      drill={drill} setView={setView} api={api} setMonth={value => setQuery(previous => ({ ...previous, ledgerMonth: value, ledgerOffset: 0 }))}>
      {others.length > 0 && <p className='usage-note'>Also this month: {others.map(([key, value]) => formatMoney(value.spent_minor, key) + ' spent').join(', ')} (other currencies are never added together).</p>}
      <Calculation calculation={summary.calculation} totals={totals} bills={totals.bills_minor} needsCheck={summary.needs_check_payments}
        api={api} month={month} showReview={() => setView('review')} />
      <p className='usage-note'>Scanned {summary.scan.done + summary.scan.not_transaction} saved emails{summary.scan.waiting ? `, ${summary.scan.waiting} waiting` : ''}. Each amount is found on this computer and hidden from AI providers as a numbered placeholder; the provider only says which placeholder is the total.</p>
    </MoneyDashboard>}
    {view === 'transactions' && entryList(query.ledgerAllMonths ? 'All transactions' : 'Transactions in ' + monthLabel(month), true)}
    {view === 'transactions' && <MyRules rules={ledger.rules} disabled={disabled} mutate={mutate} />}
    {view === 'subscriptions' && <>
      <SubscriptionShare data={subscriptionData} currency={currency} />
      <RenewalCalendar data={subscriptionData} currency={currency} />
      <Subscriptions data={subscriptionData} currency={currency} disabled={disabled} mutate={mutate} onSource={setSource} />
      <SubscriptionHistory data={subscriptionData} onSource={setSource} />
    </>}
    {view === 'investments' && <>
      <Investments data={ledger.investments} onSource={setSource} />
      <InvestmentTrend data={ledger.investments} />
    </>}
    {view === 'plan' && <PlanAhead plan={ledger.plan} onSource={setSource} />}
    {view === 'review' && <ReviewQueue review={ledger.review} teach={ledger.teach} categories={categories} disabled={disabled} mutate={mutate} onSource={setSource}
      renderEntry={entry => <EntryRow key={[entry.entry_id, entry.revision, entry.status, entry.decision, entry.category].join(':')} entry={entry} categories={categories} disabled={disabled} mutate={mutate} onSource={setSource} />} />}
    </div>
    {source && <SourceEmailDialog api={api} emailId={source.email_id} evidence={source.evidence} generation={snapshot.session.generation}
      onClose={() => setSource(null)} onOpenInInbox={() => { setSource(null); openSource(source.email_id); }} />}
  </Surface>;
}
