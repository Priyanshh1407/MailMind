import { useState } from 'react';
import { BellRing, X } from 'lucide-react';

const WHEN = day => new Date(day + 'T12:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });

// Plan-ahead reminders, above every tab, in one line: what is coming and
// where to look. They carry no amounts; the projection is in Money > Plan ahead.
export function PlanReminders({ data, disabled, mutate, onOpen }) {
  const [more, setMore] = useState(false);
  const reminders = data?.reminders || [];
  if (!reminders.length) return null;
  const shown = more ? reminders : reminders.slice(0, 1);
  return <section className='plan-reminders' aria-label='Plan-ahead reminders'>
    <BellRing size={16} aria-hidden='true' className='plan-reminders-icon' />
    <ul>{shown.map(item => <li key={item.reminder_key}>
      <span title={item.body + ' ' + data.disclaimer}><strong>{item.title}</strong><small>{item.body} ({WHEN(item.event_day)})</small></span>
      <button type='button' className='icon-dismiss' disabled={disabled} aria-label={'Dismiss: ' + item.title}
        onClick={() => mutate('reminder-' + item.reminder_key, '/ledger/reminders/' + encodeURIComponent(item.reminder_key) + '/dismiss', { method: 'POST' })}><X size={14} /></button>
    </li>)}</ul>
    <div className='plan-reminders-actions'>
      {reminders.length > 1 && <button type='button' className='link-button' aria-expanded={more} onClick={() => setMore(value => !value)}>{more ? 'Show fewer' : '+' + (reminders.length - 1) + ' more'}</button>}
      <button type='button' className='button primary compact' onClick={onOpen}>Open Plan ahead</button>
    </div>
    <p className='plan-disclaimer'>{data.disclaimer}</p>
  </section>;
}
