import { BellRing, X } from 'lucide-react';

const WHEN = day => new Date(day + 'T12:00:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short' });

// Plan-ahead reminders, above every tab: what is coming and where to look.
// They carry no amounts; the projection itself is in Money > Plan ahead.
export function PlanReminders({ data, disabled, mutate, onOpen }) {
  const reminders = data?.reminders || [];
  if (!reminders.length) return null;
  return <section className='plan-reminders' aria-label='Plan-ahead reminders'>
    <div className='plan-reminders-head'><BellRing size={16} aria-hidden='true' /><strong>Coming up</strong>
      <button type='button' className='button primary compact' onClick={onOpen}>Open Plan ahead</button></div>
    <ul>{reminders.map(item => <li key={item.reminder_key}>
      <span><strong>{item.title}</strong><small>{item.body} ({WHEN(item.event_day)})</small></span>
      <button type='button' className='button ghost compact' disabled={disabled} aria-label={'Dismiss: ' + item.title}
        onClick={() => mutate('reminder-' + item.reminder_key, '/ledger/reminders/' + encodeURIComponent(item.reminder_key) + '/dismiss', { method: 'POST' })}><X size={13} />Dismiss</button>
    </li>)}</ul>
    <p className='plan-disclaimer'>{data.disclaimer}</p>
  </section>;
}
