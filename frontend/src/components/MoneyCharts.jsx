import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { GRID, INK_MUTED, SURFACE } from '../chartPalette';
import { formatMoney, monthLabel } from '../money';

const tooltipStyle = { background: SURFACE, border: '1px solid ' + GRID, borderRadius: 10, color: '#f4f6fb' };

// A donut of one whole split into at most six parts (top five and Other),
// with the total in the middle. Slices are separated by a 2px surface gap;
// every slice's name and amount is also listed beside it (identity never by
// colour alone) and clicking a slice or its legend row calls onPick.
export function Donut({ parts, total, currency = 'INR', centre, label, onPick }) {
  const data = parts.map(part => ({ ...part, amount: part.value / 100 }));
  return <div className='donut'>
    <div className='donut-chart' role='img' aria-label={label}>
      <ResponsiveContainer width='100%' height={180}>
        <PieChart>
          <Pie data={data} dataKey='amount' nameKey='label' innerRadius='62%' outerRadius='96%' paddingAngle={data.length > 1 ? 1.5 : 0}
            stroke={SURFACE} strokeWidth={2} isAnimationActive={false} onClick={onPick ? entry => onPick(entry.payload.key) : undefined}>
            {data.map(part => <Cell key={part.key} fill={part.color} cursor={onPick && part.key !== 'other' ? 'pointer' : 'default'} />)}
          </Pie>
          <Tooltip contentStyle={tooltipStyle} itemStyle={{ color: '#f4f6fb' }} formatter={(value, name) => [formatMoney(Math.round(value * 100), currency), name]} />
        </PieChart>
      </ResponsiveContainer>
      <div className='donut-centre' aria-hidden='true'><strong>{formatMoney(total, currency)}</strong><small>{centre}</small></div>
    </div>
    <ul className='chart-legend'>{parts.map(part => <li key={part.key}>
      <button type='button' disabled={!onPick || part.key === 'other'} onClick={() => onPick?.(part.key)}>
        <span className='swatch' style={{ background: part.color }} aria-hidden='true' />
        <span className='legend-name'>{part.label}</span>
        <strong>{formatMoney(part.value, currency)}</strong>
        <small>{total ? Math.round((part.value / total) * 100) : 0}%</small>
      </button>
    </li>)}</ul>
  </div>;
}

// Twelve months, each bar stacked by series (categories or funds). The
// stacks of a month add up exactly to its total; a month can be clicked.
export function StackedMonths({ rows, series, currency = 'INR', label, onMonth, valueName = 'Spent' }) {
  const data = rows.map(row => {
    const item = { month: row.month, label: monthLabel(row.month, 'short') };
    for (const part of series) item[part.key] = (row.parts[part.key] || 0) / 100;
    return item;
  });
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
            stroke={SURFACE} strokeWidth={1} maxBarSize={34} isAnimationActive={false} cursor={onMonth ? 'pointer' : 'default'}
            radius={index === series.length - 1 ? [4, 4, 0, 0] : 0} />)}
        </BarChart>
      </ResponsiveContainer>
    </div>
    <ul className='chart-legend inline'>{series.map(part => <li key={part.key}><span className='swatch' style={{ background: part.color }} aria-hidden='true' />{part.label}</li>)}</ul>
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
