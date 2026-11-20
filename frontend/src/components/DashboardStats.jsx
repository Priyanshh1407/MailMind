import { useState } from 'react';
import { Activity, CheckCircle2, CircleDot, ClockAlert, Coins, Database, IndianRupee, ShieldAlert, Tag, TriangleAlert } from 'lucide-react';
import { Surface } from './ui/Surface';
import { formatCount, formatTenthsAsSeconds, millisecondsToTenthsUp } from '../dashboard';
import { formatMoney } from '../money';
import { AnimatedCount } from './ui/AnimatedCount';

function Stat({ label, value, detail, icon: Icon }) {
  return <Surface className="stat">
    <h2>{label}</h2><Icon className="stat-icon" size={15} aria-hidden="true" />
    <strong>{value}</strong>
    <p>{detail}</p>
  </Surface>;
}

// One overview for the whole dashboard: inbox health on the first row, your
// follow-through (actions) and usage on the second, all in the same card design.
export function DashboardStats({ snapshot, compact = false }) {
  const [expanded, setExpanded] = useState(false);
  const totals = snapshot?.telemetry?.totals;
  const timing = snapshot?.telemetry?.classification_timing;
  const actions = snapshot?.actions;
  const summary = actions?.summary;
  const actionsReady = actions?.summaryState === 'ready';
  const usage = snapshot?.tokenUsage;
  const risk = snapshot?.status?.risk;
  const ledger = snapshot?.ledger;
  const spent = ledger?.state === 'ready' ? ledger.summary.totals[ledger.summary.currency]?.spent_minor ?? 0 : null;
  const tenths = millisecondsToTenthsUp(timing?.mean_ms);
  const completionPct = totals?.saved ? ((totals.completed / totals.saved) * 100).toFixed(1) + '% workflow completion' : 'Messages that completed the workflow';
  const actionValue = value => actionsReady ? <AnimatedCount value={value} /> : '-';
  // Eight cards fit two rows of four; with the two optional ones, two rows of five.
  const wide = Boolean(risk?.enabled || snapshot?.status?.ledger?.enabled);
  if (compact && !expanded) {
    const show = value => value == null ? '-' : value;
    const items = [
      ['Saved emails', show(totals?.saved)],
      ['Open actions', actionsReady ? summary?.status_counts.open : '-'],
      ['Due soon', actionsReady ? summary?.due_soon : '-'],
      ['Overdue', actionsReady ? summary?.overdue : '-'],
      ...(risk?.enabled ? [['Risky emails', risk.high_unreviewed]] : []),
      ...(snapshot?.status?.ledger?.enabled ? [['Spent this month', spent == null ? '-' : formatMoney(spent, ledger.summary.currency)]] : []),
    ];
    return <section className='stats-strip' aria-label='Overview'>
      <ul>{items.map(([label, value]) => <li key={label}><span>{label}</span><strong>{value}</strong></li>)}</ul>
      <button type='button' className='link-button' aria-expanded='false' onClick={() => setExpanded(true)}>Show all</button>
    </section>;
  }
  return <section className={'stats-grid overview-grid' + (wide ? ' five' : '')} aria-label="Overview">
    <Stat icon={Database} label="Saved emails" value={<AnimatedCount value={totals?.saved} />} detail="Securely stored for this account" />
    <Stat icon={CheckCircle2} label="Processed" value={<AnimatedCount value={totals?.completed} />} detail={totals ? completionPct : 'Messages that completed the workflow'} />
    <Stat icon={Tag} label="Feedback" value={<AnimatedCount value={totals?.labelled} />} detail={totals ? totals.corrected + ' corrected · ' + totals.confirmed + ' confirmed' : 'Corrections improve future decisions'} />
    <Stat icon={Activity} label="Avg. classification" value={tenths == null ? '-' : <><AnimatedCount value={tenths} format={formatTenthsAsSeconds} /> s</>} detail={timing ? 'Across ' + formatCount(timing.sample_count) + ' measured samples' : 'Waiting for measured results'} />
    <Stat icon={CircleDot} label="Open actions" value={actionValue(summary?.status_counts.open)} detail="Tasks found in your mail" />
    <Stat icon={ClockAlert} label="Due soon" value={actionValue(summary?.due_soon)} detail="Due in the next 7 days" />
    <Stat icon={TriangleAlert} label="Overdue" value={actionValue(summary?.overdue)} detail="Past their deadline" />
    <Stat icon={Coins} label="Tokens today" value={usage?.todayState === 'ready' ? <AnimatedCount value={usage.today.totals.total_tokens} /> : '-'} detail="Gemini and Groq, since midnight" />
    {risk?.enabled && <Stat icon={ShieldAlert} label="Risky emails" value={<AnimatedCount value={risk.high_unreviewed} />} detail={risk.medium + ' to check carefully' + (risk.unscored ? ' · ' + risk.unscored + ' not yet checked' : '')} />}
    {snapshot?.status?.ledger?.enabled && <Stat icon={IndianRupee} label="Spent this month" value={spent == null ? '-' : formatMoney(spent, ledger.summary.currency)} detail="Counted payments only; the Money tab shows the working" />}
  </section>;
}
