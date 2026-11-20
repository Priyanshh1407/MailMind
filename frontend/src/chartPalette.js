// Chart colours for the Money dashboard (dark theme).
// Five categorical slots, validated together on the card surface #111722 with
// the data-viz palette validator: lightness band, chroma, colour-blind
// separation (worst adjacent 8.4), normal-vision floor (19.3) and 3:1 contrast
// all pass. Green and red are left out on purpose: they mean "counted" and
// "scam" elsewhere in MailMind, so a category never borrows a status colour.
export const SERIES = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181'];
export const OTHER = '#6b7280';
export const SURFACE = '#111722';
export const GRID = '#354156';
export const INK_MUTED = '#919bad';

// A category keeps one colour in every chart: its place among the five
// largest categories of the last twelve months (from the API), never its
// rank in one chart. Anything else is "Other".
export function categoryColor(key, topCategories) {
  const index = (topCategories || []).indexOf(key);
  return index >= 0 && index < SERIES.length ? SERIES[index] : OTHER;
}

// Fold a {key: amount} map into the top entries plus "Other", in the fixed
// order of `order` (so colours follow the entity, not the sort).
export function foldTop(amounts, order, labels = {}) {
  const shown = [];
  let other = 0;
  for (const [key, value] of Object.entries(amounts || {})) {
    if (!value) continue;
    if (order.includes(key) && order.indexOf(key) < SERIES.length) shown.push({ key, label: labels[key] || key, value, color: SERIES[order.indexOf(key)] });
    else other += value;
  }
  shown.sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key));
  if (other) shown.push({ key: 'other', label: 'Other', value: other, color: OTHER });
  return shown;
}
