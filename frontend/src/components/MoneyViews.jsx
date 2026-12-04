import { lazy, Suspense, useEffect, useState } from 'react';
import { CalendarClock, ChevronDown, CreditCard, Download, Luggage, PartyPopper, Receipt, Search, Wallet } from 'lucide-react';
import { daysUntil, formatDay, formatMoney, monthLabel, monthlyWorking, RULE_KIND_LABELS, SUBSCRIPTION_STATUS } from '../money';
import { MORE, SERIES } from '../chartPalette';

const Donut = lazy(() => import('./MoneyCharts').then(module => ({ default: module.Donut })));
const StackedMonths = lazy(() => import('./MoneyCharts').then(module => ({ default: module.StackedMonths })));

const shortDate = formatDay;

// The category of one payment as a chip that is itself the menu: one
// click to change it for every payment from this merchant, one to undo.
export function CategorySelect({ entry, categories, disabled, mutate }) {
  const choose = category => mutate('ledger-category-' + entry.merchant_key, '/ledger/categories',
    { method: 'PUT', body: { merchant_key: entry.merchant_key, category } });
  const groups = [...new Set(categories.map(item => item.group))];
  return <label className={'money-category-chip ' + entry.category_source} title={entry.category_reason}>
    <span className='chip-label'>{entry.category_label}</span><ChevronDown size={12} aria-hidden='true' />
    <select aria-label={'Category for every payment from ' + entry.merchant_display} value={entry.category_source === 'you' ? entry.category : ''} disabled={disabled}
      onChange={event => choose(event.target.value === '__auto' ? null : event.target.value)}>
      <option value='' disabled>{entry.category_label} ({entry.category_source === 'none' ? 'not categorised yet' : 'automatic'})</option>
      {entry.category_source === 'you' && <option value='__auto'>Automatic again (undo my choice)</option>}
      {groups.map(group => <optgroup key={group} label={group}>
        {categories.filter(item => item.group === group && item.key !== 'uncategorised').map(item => <option key={item.key} value={item.key}>{item.label}</option>)}
      </optgroup>)}
    </select>
  </label>;
}

// The month as a calendar, each day shaded by what was spent (one hue,
// light to dark); festival days are outlined. Clicking a day shows its payments.
export function SpendingCalendar({ summary, selected, onDay }) {
  const days = summary.daily || [];
  if (!days.length) return null;
  const largest = Math.max(1, ...days.map(row => row.spent_minor));
  const first = new Date(days[0].day + 'T12:00:00');
  const lead = (first.getDay() + 6) % 7;  // weeks start on Monday
  const festive = day => (summary.festival_days || []).find(item => item.from <= day && day <= item.to);
  const level = minor => minor ? Math.min(4, Math.ceil((minor / largest) * 4)) : 0;
  return <section className='spend-calendar' aria-label={'Spending each day in ' + monthLabel(summary.month)}>
    <div className='calendar-grid'>
      {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(name => <span key={name} className='calendar-head' aria-hidden='true'>{name}</span>)}
      {Array.from({ length: lead }, (_, index) => <span key={'blank' + index} aria-hidden='true' />)}
      {days.map(row => {
        const festival = festive(row.day);
        const today = row.day === summary.today;
        return <button key={row.day} type='button' className={'calendar-day level-' + level(row.spent_minor) + (festival ? ' festival' : '') + (today ? ' today' : '') + (summary.today && row.day > summary.today ? ' future' : '') + (selected === row.day ? ' selected' : '')}
          disabled={!row.count} aria-pressed={selected === row.day} aria-current={today ? 'date' : undefined}
          title={`${formatDay(row.day)}: ${formatMoney(row.spent_minor, summary.currency)} in ${row.count} payment${row.count === 1 ? '' : 's'}${festival ? ' · ' + festival.name : ''}`}
          aria-label={`${today ? 'Today, ' : ''}${formatDay(row.day)}: ${formatMoney(row.spent_minor, summary.currency)}${festival ? ', ' + festival.name : ''}`}
          onClick={() => onDay(row.day)}>{Number(row.day.slice(8))}</button>;
      })}
    </div>
    <p className='calendar-key'><span className='calendar-day level-1' aria-hidden='true' /> less <span className='calendar-day level-4' aria-hidden='true' /> more
      {days.some(row => row.day === summary.today) && <><span className='calendar-day today' aria-hidden='true' /> today</>}
      {(summary.festival_days || []).length > 0 && <><span className='calendar-day festival' aria-hidden='true' /> {summary.festival_days.map(item => item.name).join(', ')}</>}</p>
  </section>;
}

// Filters for the Transactions view; search waits for a pause in typing.
export function TransactionFilters({ query, setQuery, categories, kinds, methods = [], methodLabels = {}, onExport, exporting, children }) {
  const [search, setSearch] = useState(query.ledgerSearch || '');
  useEffect(() => {
    const timer = setTimeout(() => {
      if ((query.ledgerSearch || '') !== search.trim()) setQuery(previous => ({ ...previous, ledgerSearch: search.trim(), ledgerOffset: 0 }));
    }, 350);
    return () => clearTimeout(timer);
  }, [search, query.ledgerSearch, setQuery]);
  const set = (key, value) => setQuery(previous => ({ ...previous, [key]: value, ledgerOffset: 0 }));
  return <div className='money-filter-bar'>
    {children}
    <label className='money-search'><Search size={14} aria-hidden='true' /><span className='visually-hidden'>Search transactions</span>
      <input type='search' value={search} maxLength={80} placeholder='Search merchant, quote or category' onChange={event => setSearch(event.target.value)} /></label>
    <label>Category<select value={query.ledgerCategory || ''} onChange={event => set('ledgerCategory', event.target.value)}>
      <option value=''>All categories</option>
      {categories.map(item => <option key={item.key} value={item.key}>{item.label}</option>)}
    </select></label>
    <label>Kind<select value={query.ledgerKind || ''} onChange={event => set('ledgerKind', event.target.value)}>
      <option value=''>All kinds</option>
      {Object.entries(kinds).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select></label>
    <label>Paid by<select value={query.ledgerMethod || ''} onChange={event => set('ledgerMethod', event.target.value)}>
      <option value=''>Any way</option>
      {Object.entries(methodLabels).map(([value, label]) => {
        const row = methods.find(item => item.method === value);
        return <option key={value} value={value}>{label}{row ? ` · ${row.count}` : ''}</option>;
      })}
    </select></label>
    <label className='money-check'><input type='checkbox' checked={Boolean(query.ledgerAllMonths)} onChange={event => set('ledgerAllMonths', event.target.checked)} />All months</label>
    <button type='button' className='button ghost compact' onClick={onExport} disabled={exporting}><Download size={13} />{exporting ? 'Preparing...' : 'Export CSV'}</button>
  </div>;
}

// Subscriptions: what renews in the next 60 days, and each one's history.
export function RenewalCalendar({ data, currency }) {
  const upcoming = (data?.subscriptions || []).filter(item => item.status === 'active' && daysUntil(item.renews_on) >= 0 && daysUntil(item.renews_on) <= 60)
    .sort((a, b) => a.renews_on.localeCompare(b.renews_on));
  const total = upcoming.filter(item => item.currency === currency).reduce((sum, item) => sum + item.amount_minor, 0);
  return <section className='money-calendar' aria-label='Renewals in the next 60 days'>
    <h3><CalendarClock size={15} aria-hidden='true' />Renewals in the next 60 days</h3>
    {upcoming.length ? <>
      <ol>{upcoming.map(item => <li key={item.key}>
        <time dateTime={item.renews_on}>{shortDate(item.renews_on)}</time>
        <span>{item.merchant}<small>in {daysUntil(item.renews_on)} day{daysUntil(item.renews_on) === 1 ? '' : 's'}</small></span>
        <strong>{formatMoney(item.amount_minor, item.currency)}</strong>
      </li>)}</ol>
      <p className='money-rules'>{upcoming.length} renewal{upcoming.length === 1 ? '' : 's'}: <strong>{formatMoney(total, currency)}</strong> expected, at each one&apos;s last charged price.</p>
    </> : <p className='breakdown-empty'>Nothing renews in the next 60 days.</p>}
  </section>;
}

export function SubscriptionHistory({ data, onSource }) {
  const items = data?.subscriptions || [];
  if (!items.length) return null;
  return <section className='money-history' aria-label='Subscription history'>
    <h3>Every subscription and its charges</h3>
    {items.map(item => <details key={item.key}>
      <summary><strong>{item.merchant}</strong><span>{SUBSCRIPTION_STATUS[item.status]} · {monthlyWorking(item)} · {item.spending_category}</span></summary>
      <p className='money-rules'>{item.status_reason}</p>
      <div className='table-scroll'><table className='money-table'>
        <thead><tr><th scope='col'>Charged on</th><th scope='col'>Amount</th><th scope='col'>Change</th><th scope='col'><span className='visually-hidden'>Proof</span></th></tr></thead>
        <tbody>{item.history.map((charge, index) => {
          const before = item.history[index - 1];
          const change = before ? charge.amount_minor - before.amount_minor : 0;
          return <tr key={charge.entry_id}>
            <td>{shortDate(charge.occurred_at.slice(0, 10))}</td>
            <td>{formatMoney(charge.amount_minor, item.currency)}</td>
            <td>{!before ? 'First seen' : change === 0 ? 'Same price' : (change > 0 ? 'Up ' : 'Down ') + formatMoney(Math.abs(change), item.currency)}</td>
            <td><button type='button' className='link-button' onClick={() => onSource({ email_id: charge.email_id, evidence: '' })}>Open</button></td>
          </tr>;
        })}</tbody>
      </table></div>
    </details>)}
  </section>;
}

// Investments: twelve months stacked by fund, this month's split by fund,
// and the month by fund and folio.
export function InvestmentTrend({ data }) {
  if (!data) return null;
  const totals = {};
  for (const row of data.trend) for (const [fund, amount] of Object.entries(row.funds || {})) totals[fund] = (totals[fund] || 0) + amount;
  const order = Object.keys(totals).sort((a, b) => totals[b] - totals[a] || a.localeCompare(b));
  // Every fund its own series and slice (none folded into "Other").
  const color = fund => SERIES[order.indexOf(fund)] || MORE;
  const series = order.map(fund => ({ key: fund, label: fund, color: color(fund) }));
  const rows = data.trend.map(row => ({ month: row.month, total: row.invested_minor, parts: { ...(row.funds || {}) } }));
  const counts = Object.fromEntries((data.funds || []).map(item => [item.fund, item.count]));
  const named = key => key + (counts[key] ? ` · ${counts[key]} SIP${counts[key] === 1 ? '' : 's'}` : '');
  const thisMonth = Object.entries(data.trend.at(-1)?.funds || {}).filter(([, value]) => value)
    .sort(([a], [b]) => order.indexOf(a) - order.indexOf(b)).map(([key, value]) => ({ key, label: named(key), value, color: color(key) }));
  return <div className='invest-charts'>
    <section className='dash-tile' aria-label='Invested by month'>
      <header><h3>Invested by month</h3></header>
      {order.length ? <Suspense fallback={null}><StackedMonths rows={rows} series={series} label='Invested in each of the last 12 months, by fund' valueName='Invested' /></Suspense>
        : <p className='breakdown-empty'>No proved installments in the last 12 months.</p>}
    </section>
    <section className='dash-tile' aria-label='This month by fund'>
      <header><h3>{monthLabel(data.month)} by fund</h3></header>
      {thisMonth.length ? <Suspense fallback={null}><Donut parts={thisMonth} total={data.invested_minor} centre='invested' label={'Invested in ' + monthLabel(data.month) + ' by fund'} /></Suspense>
        : <p className='breakdown-empty'>Nothing invested this month.</p>}
      {data.by_folio?.length > 0 && <div className='table-scroll'><table className='money-table'>
        <thead><tr><th scope='col'>Fund</th><th scope='col'>Folio</th><th scope='col'>Installments</th><th scope='col'>Amount</th></tr></thead>
        <tbody>{data.by_folio.map(row => <tr key={row.fund + row.folio + row.scheme}>
          <td>{row.fund}<small>{row.scheme}</small></td><td>{row.folio}</td><td>{row.count}</td><td>{formatMoney(row.amount_minor, 'INR')}</td>
        </tr>)}</tbody>
      </table></div>}
      <p className='money-rules'>Only proved installments are counted. This is where this month&apos;s money went, not what your investments are worth today.</p>
    </section>
  </div>;
}

const REVIEW_KINDS = { unstated: 'Amount not stated', unverified: 'Amount not cross-checked', problem: 'Could not be used', unrecognised: 'Layout not known yet' };

// Everything waiting for you, across all months.
// Teach MailMind: one payee MailMind could not place, asked once. The
// answer is a rule for every past and future payment to it; Skip is
// remembered, so the same payee never comes back.
function TeachPayee({ item, categories, disabled, mutate }) {
  const [name, setName] = useState(item.name);
  const [kind, setKind] = useState('spending');
  const [category, setCategory] = useState('');
  const groups = [...new Set(categories.map(row => row.group))];
  const spendingCategories = categories.filter(row => row.group !== 'Not spending' && row.key !== 'uncategorised');
  const answer = event => {
    event.preventDefault();
    const body = { payee_key: item.payee_key, action: 'answer', name: name.trim() || item.name, kind };
    if (kind === 'spending' && category) body.category = category;
    mutate('ledger-teach-' + item.payee_key, '/ledger/teach', { method: 'PUT', body });
  };
  const skip = () => mutate('ledger-teach-' + item.payee_key, '/ledger/teach', { method: 'PUT', body: { payee_key: item.payee_key, action: 'skip' } });
  const totals = Object.entries(item.totals).map(([currency, minor]) => formatMoney(minor, currency)).join(' + ');
  return <li className='teach-payee'>
    <div className='teach-head'><strong>{item.name}</strong>
      <small>{item.count} payment{item.count === 1 ? '' : 's'} · {totals}{item.banks?.length ? ' · ' + item.banks.join(', ') : ''}{item.addresses?.length ? ' · ' + item.addresses[0] : ''}</small></div>
    <form className='teach-form' onSubmit={answer} aria-label={'What is ' + item.name}>
      <label>Company name<input value={name} maxLength={80} onChange={event => setName(event.target.value)} disabled={disabled} /></label>
      <label>What is it<select value={kind} onChange={event => setKind(event.target.value)} disabled={disabled}>
        {Object.entries(RULE_KIND_LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      {kind === 'spending' && <label>Category<select value={category} onChange={event => setCategory(event.target.value)} disabled={disabled}>
        <option value=''>Choose a category</option>
        {groups.filter(group => group !== 'Not spending').map(group => <optgroup key={group} label={group}>
          {spendingCategories.filter(row => row.group === group).map(row => <option key={row.key} value={row.key}>{row.label}</option>)}
        </optgroup>)}
      </select></label>}
      <div className='actions'>
        <button type='submit' className='button primary compact' disabled={disabled || (kind === 'spending' && !category)}>Save for every payment</button>
        <button type='button' className='button ghost compact' disabled={disabled} onClick={skip}>Skip, don&apos;t ask again</button>
      </div>
    </form>
  </li>;
}

// My rules: every rule you set (Teach MailMind, a category you chose), what
// it covers, and Undo.
export function MyRules({ rules, disabled, mutate }) {
  if (!rules?.rules?.length) return null;
  const undo = rule => mutate('ledger-rule-' + rule.payee_key, '/ledger/rules/' + encodeURIComponent(rule.payee_key), { method: 'DELETE' });
  return <details className='money-rules-list'>
    <summary>My rules ({rules.total}) <small>applied to every past and future payment; the AI is never asked about these payees</small></summary>
    <ul className='money-left-out'>{rules.rules.map(rule => <li key={rule.payee_key}>
      <div><strong>{rule.name}</strong><small>{[rule.kind_label, rule.category_label, rule.payments + ' payment' + (rule.payments === 1 ? '' : 's'),
        rule.aliases.length ? 'also ' + rule.aliases.join(', ') : ''].filter(Boolean).join(' · ')}</small></div>
      <button type='button' className='link-button' disabled={disabled} onClick={() => undo(rule)} aria-label={'Undo the rule for ' + rule.name}>Undo</button>
    </li>)}</ul>
  </details>;
}

export function ReviewQueue({ review, teach, categories, disabled, mutate, renderEntry, onSource }) {
  if (!review) return <p className='breakdown-empty' role='status'><span className='money-spinner' aria-hidden='true' />Loading what needs your check...</p>;
  const teachItems = teach?.items || [];
  const alerts = review.alerts || [];
  if (!review.total && !teachItems.length) return <p className='breakdown-empty'>Nothing needs your check. Every payment and investment found is either counted or left out with its reason.</p>;
  return <div className='money-review'>
    {teachItems.length > 0 && <section className='teach' aria-label='Teach MailMind'>
      <h3>Teach MailMind ({teachItems.length})</h3>
      <p className='money-rules'>Payees MailMind could not place. Answer once: your answer applies to every past and future payment to that payee, other spellings and its payment address included, and MailMind never asks about it again. Their payments are counted meanwhile, under Not categorised yet.</p>
      <ul className='teach-list'>{teachItems.map(item => <TeachPayee key={item.payee_key} item={item} categories={categories || []} disabled={disabled} mutate={mutate} />)}</ul>
    </section>}
    {review.total > 0 && <p className='money-rules'>Nothing below is in any total until you decide. Payments: <strong>Count it</strong> or <strong>Don&apos;t count</strong>. Investment confirmations and bank alerts MailMind could not read: open the email; they are never guessed.</p>}
    {alerts.length > 0 && <section aria-label='Bank alerts to check'>
      <h3>Bank alerts MailMind could not read ({alerts.length})</h3>
      <ul className='money-left-out'>{alerts.map(item => <li key={item.email_id} className='needs-check'>
        <div><strong>{item.subject || 'Bank alert'}</strong><small>{item.why}</small></div>
        <button type='button' className='link-button' onClick={() => onSource({ email_id: item.email_id, evidence: '' })}><Receipt size={13} />Open</button>
      </li>)}</ul>
    </section>}
    {review.entries.length > 0 && <section aria-label='Payments to check'>
      <h3>Payments ({review.entries.length})</h3>
      <ul className='money-review-list'>{review.entries.map(renderEntry)}</ul>
    </section>}
    {review.investments.length > 0 && <section aria-label='Investment confirmations to check'>
      <h3>Investment confirmations ({review.investments.length})</h3>
      <ul className='money-left-out'>{review.investments.map((item, index) => <li key={item.email_id + index} className='needs-check'>
        <div><strong>{REVIEW_KINDS[item.kind]}{item.fund ? ` · ${item.fund}` : ''}{item.trade_date ? ` · ${shortDate(item.trade_date)}` : ''}</strong><small>{item.why}</small></div>
        <span>{item.amount_minor === null ? '' : formatMoney(item.amount_minor, 'INR')}</span>
        <button type='button' className='link-button' onClick={() => onSource({ email_id: item.email_id, evidence: '' })}><Receipt size={13} />Open</button>
      </li>)}</ul>
    </section>}
  </div>;
}

const inr = minor => formatMoney(minor, 'INR');
const weeksText = weeks => weeks + ' week' + (weeks === 1 ? '' : 's');

// One festival: last year's window, what it cost over usual, and the weekly
// amount that covers it. Every number is shown with how it was made.
// The festival's year is always shown: on 21 Nov 2026 "Diwali" alone read as
// this year's Diwali (over on 10 Nov) when the card was for 29 Oct 2027.
function awayText(days) {
  if (days <= 1) return days === 1 ? 'tomorrow' : 'today';
  return days < 14 ? `in ${days} days` : `about ${Math.round(days / 7)} weeks away`;
}

function FestivalCard({ item, onSource }) {
  const last = item.last;
  const tip = item.suggestion;
  return <li className='plan-card'>
    <div className='plan-card-head'>
      <strong>{item.name} {item.day.slice(0, 4)}</strong>
      <span>{formatDay(item.day)} · {awayText(item.days_away)}{item.moon ? ' · the date can move by a day' : ''}</span>
    </div>
    {tip && tip.weeks > 0 && <p className='plan-tip'><Wallet size={14} aria-hidden='true' />Set aside <strong>{inr(tip.weekly_minor)} a week</strong> for {weeksText(tip.weeks)} ({inr(tip.weekly_minor)} × {tip.weeks} = {inr(tip.covers_minor)}), which covers the {inr(tip.amount_minor)} below.</p>}
    {item.why_none && <p className='money-rules'>{item.why_none}</p>}
    {last && last.total_minor !== undefined && <details>
      <summary>How this was worked out</summary>
      <ol className='money-working'>
        <li><span>Last year</span><strong>{inr(last.total_minor)}</strong><small>{last.count} counted payment{last.count === 1 ? '' : 's'} from {shortDate(last.from)} to {shortDate(last.to)} ({last.days} days around {shortDate(last.day)}).</small></li>
        {last.usual && <li><span>Your usual</span><strong>− {inr(last.usual.for_window_minor)}</strong><small>{inr(last.usual.per_day_minor)} a day on average ({inr(last.usual.total_minor)} over {last.usual.days} ordinary days, {shortDate(last.usual.from)} to {shortDate(last.usual.to)}, festival days left out) × {last.days} days.</small></li>}
        {tip && <li className='money-working-total'><span>{tip.basis === 'extra over usual' ? 'Extra' : 'Whole window'}</span><strong>{inr(tip.amount_minor)}</strong>
          <small>{tip.basis === 'extra over usual' ? 'What the festival cost over your usual spending.' : 'There were not 30 ordinary days of saved mail before it to compare with, so the whole window is used.'}</small></li>}
      </ol>
      {last.by_category?.length > 0 && <p className='money-rules'>By category: {last.by_category.map(row => `${row.category} ${inr(row.amount_minor)}`).join(' · ')}</p>}
      {last.payments?.length > 0 && <ul className='plan-payments'>{last.payments.map(row => <li key={row.entry_id}>
        <span>{shortDate(row.occurred_at.slice(0, 10))} · {row.merchant}<small>{row.category}</small></span><strong>{inr(row.amount_minor)}</strong>
        <button type='button' className='link-button' onClick={() => onSource({ email_id: row.email_id, evidence: '' })}>Open</button>
      </li>)}</ul>}
    </details>}
  </li>;
}

export function PlanAhead({ plan, onSource }) {
  if (!plan) return <p className='breakdown-empty' role='status'><span className='money-spinner' aria-hidden='true' />Working out what is coming...</p>;
  const { festivals, trips, upcoming } = plan;
  // A festival whose spending has begun is happening now: no weeks left to save.
  const onNow = festivals.filter(item => item.ongoing);
  const withTip = festivals.filter(item => !item.ongoing && item.suggestion && item.suggestion.weeks > 0);
  const quiet = festivals.filter(item => !item.ongoing && !(item.suggestion && item.suggestion.weeks > 0));
  return <div className='plan-ahead'>
    <p className='plan-disclaimer' role='note'><strong>Projections, not guarantees.</strong> {plan.disclaimer}</p>
    <PlanTimeline plan={plan} />
    <section className='plan-section' aria-label='Next 30 days'>
      <h3><CalendarClock size={15} aria-hidden='true' />The next {upcoming.days} days</h3>
      {upcoming.items.length ? <>
        <ol className='plan-list'>{upcoming.items.map((item, index) => <li key={item.kind + item.day + index}>
          <time dateTime={item.day}>{shortDate(item.day)}</time>
          <span>{item.name}<small>{item.certainty}</small></span>
          <strong>{inr(item.amount_minor)}</strong>
          {item.email_id && <button type='button' className='link-button' onClick={() => onSource({ email_id: item.email_id, evidence: '' })}>Open</button>}
        </li>)}</ol>
        <p className='money-rules'>{upcoming.items.map(item => inr(item.amount_minor)).join(' + ')} = <strong>{inr(upcoming.total_minor)}</strong> going out in the next {upcoming.days} days.</p>
      </> : <p className='breakdown-empty'>Nothing is due in the next {upcoming.days} days.</p>}
    </section>
    <CardBills bills={plan.card_bills || []} onSource={onSource} />
    <section className='plan-section' aria-label='Festivals'>
      <h3><PartyPopper size={15} aria-hidden='true' />Festivals in the next 12 months</h3>
      {withTip.length > 0 && <p className='money-rules'>Setting aside all of these together: {withTip.map(item => inr(item.suggestion.weekly_minor)).join(' + ')} = <strong>{inr(withTip.reduce((sum, item) => sum + item.suggestion.weekly_minor, 0))} a week</strong> for now (each one only until its own festival).</p>}
      {(plan.festival_dates_missing || []).length > 0 && <p className='section-error plan-dates-missing' role='status'>
        Dates for {plan.festival_dates_missing.map(item => `${item.name} after ${item.known_until}`).join(', ')} are not loaded yet, so {plan.festival_dates_missing.length === 1 ? 'it is' : 'they are'} left out of this plan and the reminders. The festival table in MailMind needs its next years added.</p>}
      {onNow.map(item => <p key={'now' + item.key} className='plan-on-now'><span className='status-pill'>On now</span><strong>{item.name}</strong> {item.days_away > 0 ? `· the festival day is ${formatDay(item.day)}, in ${item.days_away} day${item.days_away === 1 ? '' : 's'}` : '· today'}. Festival spending has already begun, so nothing is set aside for it.</p>)}
      {withTip.length > 0 && <ul className='plan-cards'>{withTip.map(item => <FestivalCard key={item.key + item.day} item={item} onSource={onSource} />)}</ul>}
      {quiet.length > 0 && <details className='plan-quiet'>
        <summary>No amount yet for {quiet.map(item => `${item.name} ${item.day.slice(0, 4)} (${formatDay(item.day)})`).join(', ')}</summary>
        <ul className='plan-cards'>{quiet.map(item => <FestivalCard key={item.key + item.day} item={item} onSource={onSource} />)}</ul>
      </details>}
      <p className='money-rules'>Each suggestion is what last year&apos;s same festival cost you over your usual spending, from your own counted payments. Festival dates were checked against published calendars on {shortDate(plan.festival_dates_checked_on)}. Your saved mail starts on {shortDate(plan.first_mail)}; festivals before that have nothing to go on, and nothing is estimated for them.</p>
    </section>
    <section className='plan-section' aria-label='Trips'>
      <h3><Luggage size={15} aria-hidden='true' />Trips and bookings</h3>
      {trips.upcoming.length ? <ul className='plan-cards'>{trips.upcoming.map(trip => <li key={trip.provider + trip.day} className='plan-card'>
        <div className='plan-card-head'><strong>{trip.subject || 'Trip'}</strong><span>{shortDate(trip.day)} · in {trip.days_away} day{trip.days_away === 1 ? '' : 's'} · {trip.provider}</span></div>
        {trip.booking_paid_minor && <p className='money-rules'>Booking already paid: {inr(trip.booking_paid_minor)} (counted when it was paid).</p>}
        {trip.suggestion ? <p className='plan-tip'><Wallet size={14} aria-hidden='true' />On your past trips you spent {inr(trip.suggestion.amount_minor)} on average in the {trips.trip_days} days from departure. {trip.suggestion.weeks > 0 ? <>Set aside <strong>{inr(trip.suggestion.weekly_minor)} a week</strong> for {weeksText(trip.suggestion.weeks)}.</> : 'It is less than a week away.'}</p>
          : <p className='money-rules'>{trip.why_none}</p>}
        <button type='button' className='link-button' onClick={() => onSource({ email_id: trip.email_id, evidence: '' })}>Open booking</button>
      </li>)}</ul> : <p className='breakdown-empty'>No upcoming trips found in flight, train, bus or hotel booking emails.</p>}
      {trips.past.length > 0 && <p className='money-rules'>Past trips used: {trips.past.map(trip => `${shortDate(trip.day)} ${inr(trip.total_minor)}`).join(' · ')}; each is the counted spending in the {trips.trip_days} days from departure, not counting the booking itself.</p>}
    </section>
  </div>;
}

const BILL_STATUS = { paid: 'Paid', due: 'Due', overdue: 'Overdue', no_date: 'No due date stated' };

function billWhen(bill) {
  if (bill.status === 'paid') return `Paid ${inr(bill.paid_minor)} on ${shortDate(bill.paid_on)}`;
  if (!bill.due_on) return 'The statement does not state a due date';
  if (bill.status === 'overdue') return `Was due ${shortDate(bill.due_on)}, ${-bill.days_left} day${bill.days_left === -1 ? '' : 's'} ago`;
  return `Due ${shortDate(bill.due_on)}, ${bill.days_left === 0 ? 'today' : bill.days_left === 1 ? 'tomorrow' : 'in ' + bill.days_left + ' days'}`;
}

// Credit-card bills: each statement's due date and amounts, and whether it is
// paid. The statement is never spending; paying the bill is a transfer.
export function CardBills({ bills, onSource, limit }) {
  const shown = limit ? bills.slice(0, limit) : bills;
  return <section className='plan-section' aria-label='Credit-card bills'>
    <h3><CreditCard size={15} aria-hidden='true' />Credit-card bills</h3>
    {shown.length ? <ul className='card-bills'>{shown.map(bill => <li key={bill.email_id} className={'card-bill ' + bill.status}>
      <div className='card-bill-head'>
        <strong>{bill.issuer}</strong>
        <span className={'bill-status ' + bill.status}>{BILL_STATUS[bill.status]}</span>
      </div>
      <p className='card-bill-when'>{billWhen(bill)}</p>
      <dl className='card-bill-amounts'>
        <div><dt>Total due</dt><dd>{inr(bill.total_minor)}</dd></div>
        <div><dt>Minimum due</dt><dd>{bill.minimum_minor === null ? 'Not stated' : inr(bill.minimum_minor)}</dd></div>
        <div><dt>Statement</dt><dd>{shortDate(bill.statement_day)}</dd></div>
      </dl>
      <button type='button' className='link-button' onClick={() => onSource({ email_id: bill.email_id, evidence: '' })}>Open statement</button>
    </li>)}</ul> : <p className='breakdown-empty'>No credit-card statements in your saved mail.</p>}
    <p className='money-rules'>Read from each statement on this computer. A bill is marked paid when a credit-card bill payment of at least the minimum is found after the statement, by the due date or within a few days of it. A reminder appears 5 days and 1 day before the due date, and on the day, until the bill is paid; the Telegram reminder names neither the card nor the amount.</p>
  </section>;
}

// The next twelve months on one line: festivals (sized by what to set aside),
// trips, and the payments due in the next 30 days.
function PlanTimeline({ plan }) {
  const start = Date.parse(plan.today + 'T00:00:00Z');
  const at = day => (Date.parse(day + 'T00:00:00Z') - start) / (365 * 86400000);
  const marks = [
    ...plan.festivals.map(item => ({ key: 'f' + item.key + item.day, kind: 'festival', at: at(item.day), label: `${item.name}, ${formatDay(item.day)}${item.suggestion?.weeks ? ': set aside ' + formatMoney(item.suggestion.weekly_minor, 'INR') + ' a week' : ''}`, big: Boolean(item.suggestion?.weeks), name: item.name })),
    ...plan.trips.upcoming.map(trip => ({ key: 't' + trip.day + trip.provider, kind: 'trip', at: at(trip.day), label: `Trip, ${formatDay(trip.day)}` })),
    ...plan.upcoming.items.map((item, index) => ({ key: 'u' + index + item.day, kind: item.kind, at: at(item.day), label: `${item.name}, ${formatDay(item.day)}: ${formatMoney(item.amount_minor, 'INR')}` })),
  ].filter(mark => mark.at >= 0 && mark.at <= 1);
  const today = new Date(plan.today + 'T12:00:00');
  const months = Array.from({ length: 4 }, (_, index) => new Date(today.getFullYear(), today.getMonth() + index * 3, 1));
  return <section className='plan-timeline' aria-label='The next 12 months'>
    <div className='strip-track'>{marks.map(mark => <span key={mark.key} className={'strip-mark ' + mark.kind + (mark.big ? ' big' : '')} style={{ left: mark.at * 100 + '%' }} title={mark.label}>
      {mark.kind === 'festival' && <em>{mark.name}</em>}</span>)}</div>
    <div className='strip-scale' aria-hidden='true'>{months.map(month => <span key={month.toISOString()}>{month.toLocaleDateString(undefined, { month: 'short', year: '2-digit' })}</span>)}</div>
    <p className='calendar-key'><span className='strip-mark festival' aria-hidden='true' /> festival <span className='strip-mark trip' aria-hidden='true' /> trip <span className='strip-mark renewal' aria-hidden='true' /> renewal, SIP or card bill</p>
    <ul className='visually-hidden'>{marks.map(mark => <li key={mark.key}>{mark.label}</li>)}</ul>
  </section>;
}
