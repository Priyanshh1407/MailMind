import { lazy, Suspense, useState } from 'react';
import { ArrowRight, Check, ChevronDown, CircleHelp, IndianRupee, PiggyBank, Receipt, Repeat, Scale } from 'lucide-react';
import { allParts, categoryColor, MORE, SERIES } from '../chartPalette';
import { daysUntil, formatDay, formatMoney, METHOD_LABELS, monthLabel } from '../money';
import { BreakdownDialog } from './MoneyBreakdown';

// Recharts loads on demand, shared with the other charts.
const Donut = lazy(() => import('./MoneyCharts').then(module => ({ default: module.Donut })));
const StackedMonths = lazy(() => import('./MoneyCharts').then(module => ({ default: module.StackedMonths })));

const chartFallback = <p className='usage-note' role='status'><span className='money-spinner' aria-hidden='true' />Loading chart...</p>;

function Tile({ title, link, onLink, children, className = '', label }) {
  return <section className={'dash-tile ' + className} aria-label={label || title}>
    <header><h3>{title}</h3>{link && <button type='button' className='dash-link' onClick={onLink}>{link}<ArrowRight size={13} aria-hidden='true' /></button>}</header>
    {children}
  </section>;
}

function Figure({ icon: Icon, label, value, note, tone = '', onClick }) {
  return <button type='button' className={'money-metric ' + tone} onClick={onClick}>
    <Icon size={16} aria-hidden='true' /><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}
  </button>;
}

// "What was counted": the bar holds only what is in the month's totals (spent
// and refunds). Everything left out is listed under it, apart and marked "not
// added", so a credit-card statement's total is never read as counted.
// Investments are not spending and have their own figure (Invested, built
// from the distributor's statement), so they are left out of this list too:
// one investment number on the dashboard, never two that disagree.
// Money received is not a payment either: it is noted on the Net figure.
const APART = ['investment', 'money_in'];

function CountedBar({ calculation, onPick, onInvested }) {
  const money = minor => formatMoney(minor, calculation.currency);
  const counted = [
    { key: 'spent', label: 'Counted as spent', amount: calculation.spent.amount_minor, tone: 'counted', status: 'counted' },
    { key: 'refunds', label: 'Refunds (taken off)', amount: calculation.refunds.amount_minor, tone: 'refund', status: 'counted' },
  ].filter(item => item.amount > 0);
  const leftOut = calculation.not_counted.filter(item => !APART.includes(item.reason) && item.amount_minor > 0);
  const total = counted.reduce((sum, item) => sum + item.amount, 0);
  const invested = calculation.not_counted.some(item => item.reason === 'investment');
  const note = invested && <p className='usage-note counted-invest-note'>Investments are not spending, so they are not here.{' '}
    <button type='button' className='link-button' onClick={onInvested}>See Invested</button></p>;
  return <div className='counted'>
    {total ? <>
      <div className='counted-bar' role='img' aria-label={'Added to this month: ' + counted.map(item => item.label + ' ' + money(item.amount)).join(', ')}>
        {counted.map(item => <button key={item.key} type='button' className={'counted-seg ' + item.tone} style={{ flexGrow: item.amount }}
          title={item.label + ': ' + money(item.amount)} aria-label={item.label + ': ' + money(item.amount) + ', show these payments'} onClick={() => onPick(item.status)} />)}
      </div>
      <ul className='counted-legend'>{counted.map(item => <li key={item.key}>
        <span className={'swatch ' + item.tone} aria-hidden='true' />{item.label}<strong>{money(item.amount)}</strong>
      </li>)}</ul>
    </> : <p className='breakdown-empty'>No spending payments found this month.</p>}
    {leftOut.length > 0 && <div className='counted-apart'>
      <h4 className='dash-subhead'>Not added to any total</h4>
      <ul className='counted-legend apart'>{leftOut.map(item => <li key={item.reason}>
        <button type='button' className='link-button' onClick={() => onPick(item.needs_check ? 'needs_check' : 'not_counted')}>
          {item.label}{item.count > 1 ? ` (${item.count})` : ''}</button>
        <span className='not-added'>{money(item.amount_minor)}<em>not added</em></span>
      </li>)}</ul>
    </div>}
    {note}
  </div>;
}

const TOP_MERCHANTS = 5;

function MerchantBars({ merchants, onPick }) {
  const [all, setAll] = useState(false);
  if (!merchants.length) return <p className='breakdown-empty'>No counted spending this month.</p>;
  const largest = Math.max(...merchants.map(row => row.spent_minor));
  const shown = all ? merchants : merchants.slice(0, TOP_MERCHANTS);
  return <><ul className='merchant-bars'>{shown.map(row => <li key={row.merchant + row.currency}>
    <button type='button' onClick={() => onPick(row.merchant)} aria-label={`${row.merchant}: ${formatMoney(row.spent_minor, row.currency)}, show these payments`}>
      <span className='merchant-name'>{row.merchant}<small>{row.count} payment{row.count === 1 ? '' : 's'}</small></span>
      <span className='merchant-track' aria-hidden='true'><span style={{ width: Math.max(3, (row.spent_minor / largest) * 100) + '%' }} /></span>
      <strong>{formatMoney(row.spent_minor, row.currency)}</strong>
    </button>
  </li>)}</ul>
  {merchants.length > TOP_MERCHANTS && <button type='button' className='link-button merchants-toggle' aria-expanded={all} onClick={() => setAll(value => !value)}>
    {all ? 'Show the top ' + TOP_MERCHANTS : `Show all ${merchants.length} merchants`}<ChevronDown size={13} aria-hidden='true' className={all ? 'flip' : ''} /></button>}
  </>;
}

// How the month's spending was paid: UPI, card, net banking..., each with how
// many payments and how much, from the bank alerts. A receipt that does not
// say how is "not stated". Click one to see those payments.
function PaidBy({ methods, currency, onPick }) {
  if (!methods.length) return <p className='breakdown-empty'>No counted spending this month.</p>;
  const largest = Math.max(...methods.map(row => row.spent_minor));
  return <ul className='merchant-bars paid-by'>{methods.map(row => <li key={row.method}>
    <button type='button' onClick={() => onPick(row.method)} aria-label={`${METHOD_LABELS[row.method] || row.method}: ${row.count} payments, ${formatMoney(row.spent_minor, currency)}, show these payments`}>
      <span className='merchant-name'>{METHOD_LABELS[row.method] || row.method}<small>{row.count} payment{row.count === 1 ? '' : 's'}</small></span>
      <span className='merchant-track' aria-hidden='true'><span style={{ width: Math.max(3, (row.spent_minor / largest) * 100) + '%' }} /></span>
      <strong>{formatMoney(row.spent_minor, currency)}</strong>
    </button>
  </li>)}</ul>;
}

// Credit cards: spending by card is counted one purchase at a time (from the
// card alerts), so the statements are listed here for their total due and
// never added again.
// "Paid ₹6,200 on 27 Nov" or "Due 2 Dec": a statement's bill, from the card bills.
function billLine(bill) {
  if (!bill) return '';
  if (bill.status === 'paid') return `Paid ${formatMoney(bill.paid_minor, bill.currency)} on ${formatDay(bill.paid_on)}`;
  if (!bill.due_on) return 'No due date stated';
  return (bill.status === 'overdue' ? 'Overdue since ' : 'Due ') + formatDay(bill.due_on);
}

function Cards({ cards, currency, onCardPayments, onStatements, onPlan, onSource }) {
  const statements = cards?.statements || [];
  const bills = Object.fromEntries((cards?.bills || []).map(bill => [bill.email_id, bill]));
  const next = cards?.next_due;
  return <div className='cards-tile'>
    {next ? <button type='button' className={'next-bill ' + next.status} onClick={onPlan}>
      <span>{next.status === 'overdue' ? 'Bill overdue' : 'Next bill due'}</span>
      <strong>{formatMoney(next.total_minor, next.currency)}</strong>
      <small>{next.issuer} · {formatDay(next.due_on)} · {next.status === 'overdue' ? `${-next.days_left} day${next.days_left === -1 ? '' : 's'} late`
        : next.days_left === 0 ? 'today' : next.days_left === 1 ? 'tomorrow' : `in ${next.days_left} days`}
        {next.minimum_minor !== null ? ` · minimum ${formatMoney(next.minimum_minor, next.currency)}` : ''}</small>
    </button> : <p className='next-bill none'>{(cards?.bills || []).length ? 'No card bill is waiting to be paid.' : 'No credit-card statements found yet.'}</p>}
    <div className='cards-figure'>
      <span>Spent by card this month</span>
      <strong>{formatMoney(cards?.spent_minor || 0, currency)}</strong>
      <small>{cards?.count ? <>{cards.count} card purchase{cards.count === 1 ? '' : 's'}, each counted when it was made. <button type='button' className='link-button' onClick={onCardPayments}>Show them</button></>
        : 'No card purchases found this month. Card spending appears here from your bank’s card alerts.'}</small>
    </div>
    <h4 className='dash-subhead'>Statements this month</h4>
    {statements.length ? <ul className='statement-list'>{statements.map(item => {
      const bill = bills[item.email_id];
      return <li key={item.email_id}>
        <span><strong>{item.issuer}</strong><small>{formatDay(item.day)} · total due</small>
          {bill && <span className={'statement-bill ' + bill.status}>{bill.status === 'paid' && <Check size={12} aria-hidden='true' />}{billLine(bill)}
            {onSource && <button type='button' className='link-button' onClick={() => onSource({ email_id: bill.paid_email_id || item.email_id, evidence: '' })}
              aria-label={(bill.paid_email_id ? 'Open the payment email for ' : 'Open the statement for ') + item.issuer}>{bill.paid_email_id ? 'Open payment' : 'Open statement'}</button>}
          </span>}</span>
        <span className='not-added'>{formatMoney(item.amount_minor, item.currency)}<em>not added</em></span>
      </li>;
    })}</ul> : <p className='breakdown-empty'>No credit-card statement this month.</p>}
    <p className='dash-note'>A statement's total is the same purchases again, and paying it moves money to the card, so neither is added to Spent. {(statements.length > 0 || cards?.bill_payments > 0) && <button type='button' className='link-button' onClick={onStatements}>Show statements and bill payments</button>}</p>
  </div>;
}

const FESTIVAL_SOON_DAYS = 21;

function ComingUp({ plan, subscriptions, onPlan }) {
  if (!plan) return chartFallback;
  const items = plan.upcoming.items.slice(0, 4);
  // A festival shows here only in the last 3 weeks before its day (not months
  // ahead, not once it has begun); the full year stays in Plan ahead, and the
  // reminders keep their own timing.
  const festival = plan.festivals.find(item => !item.ongoing && item.days_away > 0 && item.days_away <= FESTIVAL_SOON_DAYS);
  const next = (subscriptions || []).filter(item => item.status === 'active' && daysUntil(item.renews_on) >= 0)
    .sort((a, b) => a.renews_on.localeCompare(b.renews_on))[0];
  return <>
    {items.length ? <ol className='coming-list'>{items.map((item, index) => <li key={item.kind + item.day + index}>
      <time dateTime={item.day}>{formatDay(item.day)}</time><span>{item.name}</span><strong>{formatMoney(item.amount_minor, 'INR')}</strong>
    </li>)}</ol> : <p className='breakdown-empty'>Nothing due in the next 30 days.</p>}
    {items.length > 0 && <p className='coming-total'>Next 30 days: <strong>{formatMoney(plan.upcoming.total_minor, 'INR')}</strong></p>}
    {!items.length && next && <p className='coming-total'>Next renewal: {next.merchant} on {formatDay(next.renews_on)}</p>}
    {festival && <button type='button' className='coming-festival' onClick={onPlan}>
      <strong>{festival.name}</strong> on {formatDay(festival.day)}, {festival.days_away === 1 ? 'tomorrow' : `in ${festival.days_away} days`}
      {festival.suggestion?.weeks > 0 ? ` · set aside ${formatMoney(festival.suggestion.weekly_minor, 'INR')} a week` : ''}
    </button>}
    <p className='plan-disclaimer'>Projections from your previous spending; actual spending may differ.</p>
  </>;
}

function SubscriptionsTile({ data, currency, onPick }) {
  const active = (data?.subscriptions || []).filter(item => item.status === 'active' && item.currency === currency)
    .sort((a, b) => b.monthly_minor - a.monthly_minor || a.key.localeCompare(b.key));
  if (!active.length) return <p className='breakdown-empty'>No active subscriptions found.</p>;
  const total = active.reduce((sum, item) => sum + item.monthly_minor, 0);
  // Every subscription its own slice (none folded into "Other").
  const parts = active.map((item, index) => ({ key: item.key, label: item.merchant, value: item.monthly_minor, color: SERIES[index] || MORE }));
  return <>
    <Suspense fallback={chartFallback}><Donut parts={parts} total={total} currency={currency} centre='a month' label={'Active subscriptions: ' + formatMoney(total, currency) + ' a month'} onPick={onPick} pickLabel='Open in Subscriptions' /></Suspense>
    <RenewalStrip subscriptions={active} />
  </>;
}

// The next twelve months as a strip, with each active subscription's next
// renewal placed on its date.
export function RenewalStrip({ subscriptions }) {
  const today = new Date(); const start = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const span = 365 * 86400000;
  const marks = subscriptions.map(item => ({ item, at: (Date.parse(item.renews_on + 'T00:00:00Z') - start) / span }))
    .filter(mark => mark.at >= 0 && mark.at <= 1);
  const months = Array.from({ length: 4 }, (_, index) => new Date(today.getFullYear(), today.getMonth() + index * 3, 1));
  return <div className='renewal-strip' aria-label='Renewals in the next 12 months'>
    <div className='strip-track'>{marks.map(mark => <span key={mark.item.key} className='strip-mark' style={{ left: mark.at * 100 + '%' }}
      title={`${mark.item.merchant}: ${formatMoney(mark.item.amount_minor, mark.item.currency)} on ${formatDay(mark.item.renews_on)}`} />)}</div>
    <div className='strip-scale' aria-hidden='true'>{months.map(month => <span key={month.toISOString()}>{month.toLocaleDateString(undefined, { month: 'short' })}</span>)}</div>
    <ul className='visually-hidden'>{marks.map(mark => <li key={mark.item.key}>{mark.item.merchant} renews on {formatDay(mark.item.renews_on)}</li>)}</ul>
  </div>;
}

export function MoneyDashboard({ summary, ledger, monthly, activeCount, reviewCount, drill, setView, setMonth, api, onSource, children }) {
  const [figure, setFigure] = useState(null);
  const currency = summary.currency;
  const totals = summary.totals[currency] || { spent_minor: 0, refunds_minor: 0, bills_minor: 0, net_minor: 0 };
  const labels = Object.fromEntries((summary.categories || []).map(item => [item.key, item.label]));
  // Every category, each in its own colour slot (the twelve months' order).
  const top = summary.top_categories || [];
  const spentByCategory = Object.fromEntries((summary.by_category || []).map(row => [row.category, row.spent_minor]));
  const donutParts = allParts(spentByCategory, top, labels);
  const months = (summary.category_trend || []).map((row, index) => ({
    month: row.month, total: summary.trend[index]?.spent_minor ?? 0, parts: { ...row.categories },
  }));
  const present = new Set(months.flatMap(row => Object.keys(row.parts).filter(key => row.parts[key])));
  const series = allParts(Object.fromEntries([...present].map(key => [key, 1])), top, labels)
    .map(part => ({ key: part.key, label: part.label, color: categoryColor(part.key, top) }));
  return <div className='money-dashboard'>
    <div className='money-metrics'>
      <Figure icon={IndianRupee} label='Spent' value={formatMoney(totals.spent_minor, currency)} note={`${summary.calculation.spent.count} counted payment${summary.calculation.spent.count === 1 ? '' : 's'}`} onClick={() => setFigure('spent')} />
      <Figure icon={Scale} label='Net' value={formatMoney(totals.net_minor, currency)} note={[totals.refunds_minor ? formatMoney(totals.refunds_minor, currency) + ' refunded' : 'No refunds',
        totals.money_in_minor ? formatMoney(totals.money_in_minor, currency) + ' received (not spending)' : ''].filter(Boolean).join(' · ')} onClick={() => setFigure('net')} />
      <Figure icon={Receipt} label='Bills' value={formatMoney(totals.bills_minor, currency)} note='Included in spent' onClick={() => setFigure('bills')} />
      <Figure icon={Repeat} label='Subscriptions' value={formatMoney(monthly, currency) + ' / month'} note={activeCount + ' active'} onClick={() => setView('subscriptions')} />
      <Figure icon={PiggyBank} label='Invested' value={formatMoney(summary.invested.amount_minor, 'INR')}
        note={summary.invested.count ? `${summary.invested.count} installment${summary.invested.count === 1 ? '' : 's'}${summary.invested.incomplete ? ' · incomplete' : ''}` : 'None this month'}
        tone={summary.invested.incomplete || summary.invested.problems ? 'attention' : ''} onClick={() => setView('investments')} />
      <Figure icon={CircleHelp} label='Needs your check' value={String(reviewCount)} tone={reviewCount ? 'attention' : ''}
        note={reviewCount ? 'Not in any total yet' : 'Nothing to check'} onClick={() => setView('review')} />
    </div>
    <div className='dash-grid'>
      <Tile title={'Where the money went in ' + monthLabel(summary.month, 'short')} label='Spending by category' link='Transactions' onLink={() => drill({ status: 'counted' })}>
        {donutParts.length ? <Suspense fallback={chartFallback}>
          <Donut parts={donutParts} total={totals.spent_minor} currency={currency} centre='spent' label={'Spending by category in ' + monthLabel(summary.month)}
            onPick={key => drill({ status: 'counted', category: key })} />
        </Suspense> : <p className='breakdown-empty'>No counted spending this month.</p>}
        <p className='dash-note'>Categories come from merchant names on this computer. Alcohol counts as Food and dining.</p>
      </Tile>
      <Tile title='What was counted' link='See the working' onLink={() => document.getElementById('money-working')?.setAttribute('open', '')}>
        <CountedBar calculation={summary.calculation} onPick={status => status === 'needs_check' ? setView('review') : drill({ status })}
          onInvested={() => setView('investments')} />
        <h4 className='dash-subhead'>Top merchants</h4>
        <MerchantBars merchants={summary.merchants} onPick={merchant => drill({ status: 'counted', search: merchant })} />
      </Tile>
      <Tile title='Coming up' label='Coming up' link='Plan ahead' onLink={() => setView('plan')} className='coming'>
        <ComingUp plan={ledger.plan} subscriptions={ledger.subscriptions?.subscriptions} onPlan={() => setView('plan')} />
      </Tile>
      <Tile title='Last 12 months' label='Spending by month' className='wide' link='All transactions' onLink={() => drill({ allMonths: true })}>
        {months.length ? <Suspense fallback={chartFallback}>
          <StackedMonths rows={months} series={series} currency={currency} label='Spending in each of the last 12 months, by category' onMonth={setMonth} />
        </Suspense> : <p className='breakdown-empty'>No months to show yet.</p>}
      </Tile>
      <Tile title='Subscriptions' label='Subscriptions overview' link='Subscriptions' onLink={() => setView('subscriptions')}>
        <SubscriptionsTile data={ledger.subscriptions} currency={currency} onPick={() => setView('subscriptions')} />
      </Tile>
      <Tile title='How you paid' label='How you paid' className='wide' link='Transactions' onLink={() => drill({ status: 'counted' })}>
        <PaidBy methods={summary.by_method || []} currency={currency} onPick={method => drill({ status: 'counted', method })} />
        <p className='dash-note'>From your bank alerts. Receipts that do not say how you paid are “Not stated”.</p>
      </Tile>
      <Tile title='Credit cards' label='Credit cards' link='Card payments' onLink={() => drill({ status: 'counted', method: 'card' })}>
        <Cards cards={summary.cards} currency={currency} onPlan={() => setView('plan')} onCardPayments={() => drill({ status: 'counted', method: 'card' })}
          onStatements={() => drill({ method: 'card_bill' })} onSource={onSource} />
      </Tile>
    </div>
    {children}
    {figure && <BreakdownDialog api={api} month={summary.month} figure={figure} currency={currency} totals={totals}
      onClose={() => setFigure(null)}
      onOpenTransactions={() => { const wanted = figure; setFigure(null); drill(wanted === 'bills' ? { kind: 'bill', status: 'counted' } : { status: 'counted' }); }} />}
  </div>;
}

