import { useEffect, useState } from 'react';
import { CalendarClock, Download, Receipt, Search, Tags } from 'lucide-react';
import { daysUntil, formatMoney, monthLabel, monthlyWorking, SUBSCRIPTION_STATUS } from '../money';

const shortDate = day => new Date(day + 'T12:00:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

// What the month's counted money was spent on. Every bar is a sum of listed
// payments, and the bars add up exactly to Spent.
export function CategoryBreakdown({ summary, onCategory }) {
  const currency = summary.currency;
  const rows = summary.by_category || [];
  const spending = rows.filter(row => row.spent_minor > 0);
  const largest = Math.max(1, ...spending.map(row => row.spent_minor));
  const spent = summary.totals[currency]?.spent_minor ?? 0;
  const uncategorised = rows.find(row => row.category === 'uncategorised');
  return <section className='money-categories' aria-label='Spending by category'>
    <h3><Tags size={15} aria-hidden='true' />Where the money went in {monthLabel(summary.month)}</h3>
    {spending.length ? <>
      <ul>{spending.map(row => <li key={row.category}>
        <button type='button' className='money-category-row' onClick={() => onCategory(row.category)} aria-label={`${row.label}: ${formatMoney(row.spent_minor, currency)}, show these payments`}>
          <span className='money-category-name'>{row.label}<small>{row.count} payment{row.count === 1 ? '' : 's'}{row.refunds_minor ? ` · ${formatMoney(row.refunds_minor, currency)} refunded` : ''}</small></span>
          <span className='money-category-bar' aria-hidden='true'><span style={{ width: `${Math.max(2, (row.spent_minor / largest) * 100)}%` }} /></span>
          <strong>{formatMoney(row.spent_minor, currency)}</strong>
        </button>
      </li>)}</ul>
      <p className='money-rules'>{spending.map(row => formatMoney(row.spent_minor, currency)).join(' + ')} = <strong>{formatMoney(spent, currency)}</strong> spent.
        {' '}Categories come from the merchant name and the payment&apos;s kind, on this computer. Alcohol is counted under Food and dining.
        {uncategorised ? ` ${uncategorised.count} payment${uncategorised.count === 1 ? ' is' : 's are'} not categorised yet: choose a category once and every payment from that merchant follows.` : ''}</p>
    </> : <p className='breakdown-empty'>No counted spending this month.</p>}
  </section>;
}

// The category of one payment, why it has it, and a merchant-wide change.
export function CategoryControl({ entry, categories, disabled, mutate }) {
  const [open, setOpen] = useState(false);
  const choose = async category => {
    if (await mutate('ledger-category-' + entry.merchant_key, '/ledger/categories', { method: 'PUT', body: { merchant_key: entry.merchant_key, category } })) setOpen(false);
  };
  return <div className='money-category-control'>
    <span className={'money-category-chip ' + entry.category} title={entry.category_reason}>{entry.category_label}</span>
    <small>{entry.category_reason}</small>
    {entry.category_source === 'you'
      ? <button type='button' className='link-button' disabled={disabled} onClick={() => choose(null)}>Undo category</button>
      : <button type='button' className='link-button' disabled={disabled} aria-expanded={open} onClick={() => setOpen(value => !value)}>{open ? 'Cancel' : 'Change category'}</button>}
    {open && <label className='money-category-select'>Every payment from {entry.merchant_display}
      <select defaultValue='' onChange={event => event.target.value && choose(event.target.value)} disabled={disabled}>
        <option value='' disabled>Choose a category</option>
        {categories.filter(item => item.key !== 'uncategorised').map(item => <option key={item.key} value={item.key}>{item.group}: {item.label}</option>)}
      </select></label>}
  </div>;
}

// Filters for the Transactions view; search waits for a pause in typing.
export function TransactionFilters({ query, setQuery, categories, kinds, onExport, exporting }) {
  const [search, setSearch] = useState(query.ledgerSearch || '');
  useEffect(() => {
    const timer = setTimeout(() => {
      if ((query.ledgerSearch || '') !== search.trim()) setQuery(previous => ({ ...previous, ledgerSearch: search.trim(), ledgerOffset: 0 }));
    }, 350);
    return () => clearTimeout(timer);
  }, [search, query.ledgerSearch, setQuery]);
  const set = (key, value) => setQuery(previous => ({ ...previous, [key]: value, ledgerOffset: 0 }));
  return <div className='money-filter-bar'>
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
      <table className='money-table'>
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
      </table>
    </details>)}
  </section>;
}

// Investments: twelve months of invested totals, and this month by fund and folio.
export function InvestmentTrend({ data }) {
  if (!data) return null;
  const largest = Math.max(1, ...data.trend.map(row => row.invested_minor));
  return <section className='money-invest-trend' aria-label='Invested by month'>
    <h3>Invested by month</h3>
    <ol>{data.trend.map(row => <li key={row.month}>
      <span>{monthLabel(row.month, 'short')}</span>
      <span className='money-category-bar' aria-hidden='true'><span style={{ width: `${row.invested_minor ? Math.max(2, (row.invested_minor / largest) * 100) : 0}%` }} /></span>
      <strong>{formatMoney(row.invested_minor, 'INR')}</strong>
    </li>)}</ol>
    {data.by_folio?.length > 0 && <>
      <h3>{monthLabel(data.month)} by fund and folio</h3>
      <table className='money-table'>
        <thead><tr><th scope='col'>Fund</th><th scope='col'>Folio</th><th scope='col'>Installments</th><th scope='col'>Amount</th></tr></thead>
        <tbody>{data.by_folio.map(row => <tr key={row.fund + row.folio + row.scheme}>
          <td>{row.fund}<small>{row.scheme}</small></td><td>{row.folio}</td><td>{row.count}</td><td>{formatMoney(row.amount_minor, 'INR')}</td>
        </tr>)}</tbody>
      </table>
    </>}
    <p className='money-rules'>Only proved installments are counted; the months add up from the same confirmations listed under Invested.</p>
  </section>;
}

const REVIEW_KINDS = { unstated: 'Amount not stated', unverified: 'Amount not cross-checked', problem: 'Could not be used', unrecognised: 'Layout not known yet' };

// Everything waiting for you, across all months.
export function ReviewQueue({ review, renderEntry, onSource }) {
  if (!review) return <p className='breakdown-empty' role='status'><span className='money-spinner' aria-hidden='true' />Loading what needs your check...</p>;
  if (!review.total) return <p className='breakdown-empty'>Nothing needs your check. Every payment and investment found is either counted or left out with its reason.</p>;
  return <div className='money-review'>
    <p className='money-rules'>Nothing here is in any total until you decide. Payments: <strong>Count it</strong> or <strong>Don&apos;t count</strong>. Investment confirmations: open the email; they are never guessed.</p>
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
