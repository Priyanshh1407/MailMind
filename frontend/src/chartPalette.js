// Chart colours for the Money dashboard (dark theme).
// Eight categorical slots, validated together on the card surface #111722 with
// the data-viz palette validator: lightness band, chroma, colour-blind
// separation (worst adjacent 8.4), normal-vision floor (19.3) and 3:1 contrast
// all pass. Green and red are left out on purpose: they mean "counted" and
// "scam" elsewhere in MailMind, so a category never borrows a status colour.
export const SERIES = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#2fa6c4', '#8f9426', '#9887ef'];
export const OTHER = '#6b7280';
// Categories past the eighth are still drawn on their own (never folded into
// "Other"), in a neutral grey: no ninth hue is invented. Their name, amount,
// tooltip and click-to-highlight identify them, as for every category.
export const MORE = '#7b8494';
export const SURFACE = '#111722';
export const GRID = '#354156';
export const INK_MUTED = '#919bad';

// A category keeps one colour in every chart: its place in the twelve months'
// order from the API (largest first), never its rank in one chart.
export function categoryColor(key, order) {
  const index = (order || []).indexOf(key);
  return index >= 0 && index < SERIES.length ? SERIES[index] : MORE;
}

// Every category with an amount, each its own part, in the fixed order of
// `order` (a category missing from it goes last, largest first).
export function allParts(amounts, order = [], labels = {}) {
  const rank = key => (order.includes(key) ? order.indexOf(key) : order.length);
  return Object.entries(amounts || {}).filter(([, value]) => value)
    .sort(([a, x], [b, y]) => rank(a) - rank(b) || y - x || a.localeCompare(b))
    .map(([key, value]) => ({ key, label: labels[key] || key, value, color: categoryColor(key, order) }));
}
