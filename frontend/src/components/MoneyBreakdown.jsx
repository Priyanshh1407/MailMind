import { useEffect, useRef } from 'react';
import { ExternalLink, ListChecks, X } from 'lucide-react';
import { formatMoney, METHOD_LABELS, monthLabel } from '../money';
import { FIGURE_ROWS, sumOf, useMonthEntries } from '../moneyEntries';

const EQUATION_MAX = 12;  // longer lists show "the sum of N payments" instead of every term

// "27 Nov, 3:44 pm": the day and time the payment was made (your time zone).
const when = value => {
  const date = new Date(value);
  return date.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ', '
    + date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
};

const byDay = (a, b) => a.occurred_at.localeCompare(b.occurred_at) || a.entry_id - b.entry_id;

// The payments behind a number, one line each, then the sum written out.
export function PaymentLines({ rows, currency, total, sign = '' }) {
  const sorted = [...rows].sort(byDay);
  const sum = sumOf(sorted);
  const money = minor => formatMoney(minor, currency);
  if (!sorted.length) return <p className='breakdown-empty'>No payments.</p>;
  return <div className='payment-lines'>
    <ol>{sorted.map(entry => <li key={entry.entry_id}>
      <span className='payment-top'>
        <span className='payment-name'>{entry.merchant_display}</span>
        <strong>{sign}{money(entry.amount_minor)}</strong>
      </span>
      <span className='payment-meta'>
        <time dateTime={entry.occurred_at}>{when(entry.occurred_at)}</time>
        <small>{[entry.category_label, entry.kind === 'bill' ? 'Bill' : '', entry.method ? METHOD_LABELS[entry.method] : '',
          entry.status === 'counted' ? '' : entry.reason_label].filter(Boolean).join(' · ')}</small>
      </span>
    </li>)}</ol>
    <p className='payment-sum'>
      {sorted.length <= EQUATION_MAX ? sorted.map(entry => money(entry.amount_minor)).join(' + ') : `The sum of ${sorted.length} payments`}
      {' = '}<strong>{money(sum)}</strong>
    </p>
    {total !== undefined && sum !== total && <p className='money-warning' role='status'>
      These add up to {money(sum)}, but the card shows {money(total)}. Refresh the page; if it stays, please report it.</p>}
  </div>;
}

const TITLES = { spent: 'How Spent adds up', net: 'How Net adds up', bills: 'How Bills add up', refunds: 'How Refunds add up' };
const NOTES = {
  spent: 'Every counted payment: purchases, subscription charges, bills when they arrive, and debits. Refunds are taken off in Net.',
  bills: 'Bills counted when they arrived. They are already inside Spent, shown here on their own. A later payment of the same bill is its proof, not a second payment.',
  refunds: 'Money returned to you, taken off Spent to give Net.',
  net: 'What you spent, less what was refunded. Money received (salary, transfers in) is never spending, so it is not part of this.',
};

// A figure's working in a pop-up: the payments that make it, and the sum.
export function BreakdownDialog({ api, month, figure, currency, totals, onClose, onOpenTransactions }) {
  const dialog = useRef(null);
  const close = useRef(null);
  const state = useMonthEntries(api, month);
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal?.();
    close.current?.focus();
  }, []);
  const money = minor => formatMoney(minor, currency);
  const of = key => state.entries.filter(entry => entry.currency === currency && FIGURE_ROWS[key](entry));
  const expected = { spent: totals.spent_minor, bills: totals.bills_minor, refunds: totals.refunds_minor, net: totals.net_minor }[figure];
  return <dialog ref={dialog} className='source-dialog breakdown-dialog' aria-labelledby='breakdown-title'
    onCancel={event => { event.preventDefault(); onClose(); }}
    onClick={event => { if (event.target === dialog.current) onClose(); }}>
    <div className='source-dialog-panel'>
      <header className='source-dialog-header'>
        <div className='source-dialog-title'>
          <ListChecks size={16} aria-hidden='true' />
          <div>
            <p className='section-eyebrow'>{monthLabel(month)}</p>
            <h2 id='breakdown-title'>{TITLES[figure]}: {money(expected)}</h2>
          </div>
        </div>
        <button ref={close} type='button' className='source-dialog-close' aria-label='Close this breakdown' onClick={onClose}><X size={16} /></button>
      </header>
      <div className='breakdown-body'>
        <p className='money-rules'>{NOTES[figure]}</p>
        {state.status === 'loading' && <p className='source-dialog-status' role='status'><span className='money-spinner' aria-hidden='true' />Loading the payments…</p>}
        {state.status === 'error' && <p className='source-dialog-status card-error' role='alert'>{state.error}</p>}
        {state.status === 'ready' && (figure === 'net' ? <>
          <h3 className='breakdown-head'>Spent <strong>{money(sumOf(of('spent')))}</strong></h3>
          <PaymentLines rows={of('spent')} currency={currency} total={totals.spent_minor} />
          <h3 className='breakdown-head'>Refunds <strong>− {money(sumOf(of('refunds')))}</strong></h3>
          <PaymentLines rows={of('refunds')} currency={currency} total={totals.refunds_minor} sign='− ' />
          <p className='payment-sum net'>Net = {money(sumOf(of('spent')))} − {money(sumOf(of('refunds')))} = <strong>{money(sumOf(of('spent')) - sumOf(of('refunds')))}</strong></p>
        </> : <PaymentLines rows={of(figure)} currency={currency} total={expected} />)}
      </div>
      <footer className='source-dialog-actions'>
        <button type='button' className='button ghost compact' onClick={onOpenTransactions}><ExternalLink size={14} />Open in Transactions</button>
        <button type='button' className='button secondary compact' onClick={onClose}>Close</button>
      </footer>
    </div>
  </dialog>;
}
