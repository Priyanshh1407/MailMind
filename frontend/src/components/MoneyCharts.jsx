import { useState } from 'react';
import { ArrowRight, RotateCcw } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { GRID, INK_MUTED, SURFACE } from '../chartPalette';
import { formatMoney, monthLabel } from '../money';

const tooltipStyle = { background: SURFACE, border: '1px solid ' + GRID, borderRadius: 10, color: '#f4f6fb' };
const DIM = 0.18;

// One whole split into every one of its parts (nothing folded into "Other"),
// with the total in the middle. Slices are separated by a 2px surface gap;
// every slice's name, amount and share is listed beside it (identity never by
// colour alone). Clicking a slice or its legend row highlights it and dims
// the rest, so even a small part can be seen; clicking it again clears that.
// With onPick, the highlighted part offers its payments.
export function Donut({ parts, total, currency = 'INR', centre, label, onPick, pickLabel = 'Show these payments' }) {
  const [active, setActive] = useState(null);
  const shown = parts.find(part => part.key === active) || null;
  const toggle = key => setActive(previous => (previous === key ? null : key));
  const data = parts.map(part => ({ ...part, amount: part.value / 100 }));
  return <div className={'donut' + (shown ? ' has-active' : '')}>
    <div className='donut-chart' role='img' aria-label={label}>
      <ResponsiveContainer width='100%' height={180}>
        <PieChart>
          <Pie data={data} dataKey='amount' nameKey='label' innerRadius='62%' outerRadius='96%' paddingAngle={data.length > 1 ? 1.5 : 0}
            stroke={SURFACE} strokeWidth={2} isAnimationActive={false} onClick={entry => toggle(entry.payload.key)}>
            {data.map(part => <Cell key={part.key} fill={part.color} cursor='pointer'
              fillOpacity={shown && shown.key !== part.key ? DIM : 1} />)}
          </Pie>
          <Tooltip contentStyle={tooltipStyle} itemStyle={{ color: '#f4f6fb' }} formatter={(value, name) => [formatMoney(Math.round(value * 100), currency), name]} />
        </PieChart>
      </ResponsiveContainer>
      {shown && <button type='button' className='donut-centre-reset' aria-label='Show all categories' onClick={() => setActive(null)} />}
      <div className='donut-centre' aria-hidden='true'>
        <strong>{formatMoney(shown ? shown.value : total, currency)}</strong>
        <small>{shown ? shown.label : centre}</small>
      </div>
    </div>
    <div className='donut-side'>
      <ul className='chart-legend'>{parts.map(part => <li key={part.key} className={shown && shown.key !== part.key ? 'dim' : ''}>
        <button type='button' aria-pressed={shown?.key === part.key} onClick={() => toggle(part.key)}>
          <span className='swatch' style={{ background: part.color }} aria-hidden='true' />
          <span className='legend-name'>{part.label}</span>
          <strong>{formatMoney(part.value, currency)}</strong>
          <small>{total ? Math.round((part.value / total) * 100) : 0}%</small>
        </button>
      </li>)}</ul>
      {shown && <div className='chart-pick-row'>
        {onPick && shown.key !== 'other' && <button type='button' className='link-button chart-pick' onClick={() => onPick(shown.key)}>
          {pickLabel}: {shown.label}<ArrowRight size={13} aria-hidden='true' /></button>}
        <button type='button' className='button ghost compact chart-reset' onClick={() => setActive(null)}><RotateCcw size={13} aria-hidden='true' />Show all</button>
      </div>}
    </div>
  </div>;
}

// Twelve months, each bar stacked by every series (categories or funds),
// nothing folded into "Other". The stacks of a month add up exactly to its
// total; a month can be clicked. Clicking a legend entry highlights that
// series in every month and dims the rest.
export function StackedMonths({ rows, series, currency = 'INR', label, onMonth, valueName = 'Spent' }) {
  const [active, setActive] = useState(null);
  const data = rows.map(row => {
    const item = { month: row.month, label: monthLabel(row.month, 'short') };
    for (const part of series) item[part.key] = (row.parts[part.key] || 0) / 100;
    return item;
  });
  const toggle = key => setActive(previous => (previous === key ? null : key));
  return <div className='stacked-months'>
    <div role='img' aria-label={label}>
      <ResponsiveContainer width='100%' height={200}>
        <BarChart data={data} margin={{ top: 8, right: 4, left: 0, bottom: 0 }}
          onClick={onMonth ? state => state?.activePayload?.[0] && onMonth(state.activePayload[0].payload.month) : undefined}>
          <CartesianGrid strokeDasharray='3 3' stroke={GRID} vertical={false} />
          <XAxis dataKey='label' stroke={INK_MUTED} tickLine={false} axisLine={false} fontSize={11} interval='preserveStartEnd' />
          <YAxis stroke={INK_MUTED} tickLine={false} axisLine={false} width={64} fontSize={11} tickFormatter={value => formatMoney(Math.round(value * 100), currency)} />
          <Tooltip cursor={{ fill: 'rgba(145, 155, 173, 0.08)' }} contentStyle={tooltipStyle} itemStyle={{ color: '#f4f6fb' }}
            formatter={(value, name) => [formatMoney(Math.round(value * 100), currency), name]} />
          {series.map((part, index) => <Bar key={part.key} dataKey={part.key} name={part.label} stackId='total' fill={part.color}
            fillOpacity={active && active !== part.key ? DIM : 1}
            stroke={SURFACE} strokeWidth={1} maxBarSize={34} isAnimationActive={false} cursor={onMonth ? 'pointer' : 'default'}
            radius={index === series.length - 1 ? [4, 4, 0, 0] : 0} />)}
        </BarChart>
      </ResponsiveContainer>
    </div>
    <ul className='chart-legend inline'>{series.map(part => <li key={part.key} className={active && active !== part.key ? 'dim' : ''}>
      <button type='button' aria-pressed={active === part.key} onClick={() => toggle(part.key)}>
        <span className='swatch' style={{ background: part.color }} aria-hidden='true' />{part.label}</button>
    </li>)}
    {active && <li><button type='button' className='button ghost compact chart-reset' onClick={() => setActive(null)}><RotateCcw size={13} aria-hidden='true' />Show all</button></li>}</ul>
    <details className='chart-table'>
      <summary>View values</summary>
      <div className='table-scroll'>
        <table>
          <thead><tr><th>Month</th>{series.map(part => <th key={part.key}>{part.label}</th>)}<th>{valueName}</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.month}>
            <th scope='row'>{monthLabel(row.month)}</th>
            {series.map(part => <td key={part.key}>{formatMoney(row.parts[part.key] || 0, currency)}</td>)}
            <td>{formatMoney(row.total, currency)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>
  </div>;
}
