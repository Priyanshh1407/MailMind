// Money tab helpers: amounts arrive in minor units (paise, cents) and are
// formatted here, in the browser; providers never see them.
const formatters = new Map();

export function formatMoney(minor, currency = 'INR') {
  if (!Number.isInteger(minor)) return '-';
  const key = currency;
  if (!formatters.has(key)) {
    formatters.set(key, new Intl.NumberFormat(currency === 'INR' ? 'en-IN' : 'en-US', {
      style: 'currency', currency, maximumFractionDigits: 2, minimumFractionDigits: 0,
    }));
  }
  return formatters.get(key).format(minor / 100);
}

// "1,299.50" -> 129950; anything else -> null.
export function parseMoney(text) {
  const value = String(text ?? '').replace(/[,\s₹$€£]/g, '');
  if (!/^\d{1,9}(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ''] = value.split('.');
  const minor = Number(whole) * 100 + Number((fraction + '00').slice(0, 2));
  return minor > 0 ? minor : null;
}

export function shiftMonth(month, delta) {
  const [year, number] = month.split('-').map(Number);
  const index = year * 12 + number - 1 + delta;
  return `${String(Math.floor(index / 12)).padStart(4, '0')}-${String(index % 12 + 1).padStart(2, '0')}`;
}

export function monthLabel(month, style = 'long') {
  const [year, number] = month.split('-').map(Number);
  return new Date(Date.UTC(year, number - 1, 15)).toLocaleDateString(undefined, { month: style, year: 'numeric', timeZone: 'UTC' });
}

export const KIND_LABELS = { purchase: 'Purchase', subscription: 'Subscription', refund: 'Refund', bill: 'Bill due', debit: 'Debit', investment: 'Investment', transfer: 'Transfer (own accounts)', credit: 'Money received' };
export const METHOD_LABELS = { atm: 'ATM', upi: 'UPI', card: 'Card', card_bill: 'Card bills and payments', nach: 'Auto-debit', neft: 'NEFT', imps: 'IMPS', rtgs: 'RTGS', cheque: 'Cheque', netbanking: 'Net banking', none: 'Not stated (receipt)' };
// What a payee rule says the money is (Teach MailMind, My rules).
export const RULE_KIND_LABELS = { spending: 'Spending', investment: 'Investment (not spending)', transfer: 'Transfer between my accounts (not spending)', money_in: 'Money I received' };
// "Bank alert · HDFC Bank · account ••4821 · UPI": where a payment came from.
export function bankLine(entry) {
  if (!entry.bank) return '';
  return ['Bank alert', entry.bank, entry.account_hint ? '••' + entry.account_hint : '', METHOD_LABELS[entry.method] || '', entry.sender_verified === 0 ? 'sender not verified' : '']
    .filter(Boolean).join(' · ');
}
export const STATUS_LABELS = { counted: 'Counted', not_counted: 'Not counted', needs_check: 'Needs your check' };
export const SUBSCRIPTION_STATUS = { active: 'Active', ended: 'Probably ended', cancelled: 'Cancelled', removed: 'Not a subscription' };
// Reasons a "Count it" decision may overrule (the others follow the kind:
// correct the kind instead). Mirrors OVERRULABLE in src/money_book.py.
export const OVERRULABLE = ['duplicate', 'card_check', 'price_notice', 'also_in_receipt', 'unverified_sender', 'from_you', 'unquoted', 'possible_duplicate'];

// "₹1,499 a year ÷ 12 = ₹124.92 a month": the exact working behind a
// subscription's monthly share (rounded to the paisa by the backend).
export function monthlyWorking(item) {
  const price = formatMoney(item.amount_minor, item.currency);
  const monthly = formatMoney(item.monthly_minor, item.currency);
  if (item.period === 'monthly') return price + ' a month';
  if (item.period === 'yearly') return price + ' a year ÷ 12 = ' + monthly + ' a month';
  if (item.period === 'quarterly') return price + ' a quarter ÷ 3 = ' + monthly + ' a month';
  return price + ' a week × 52 ÷ 12 = ' + monthly + ' a month';
}
export const PERIOD_LABELS = { weekly: 'week', monthly: 'month', quarterly: 'quarter', yearly: 'year' };
export const SOURCE_LABELS = { local: 'Local rules', gemini: 'Gemini (amount filled in locally)', groq: 'Groq (amount filled in locally)' };

// One date format across Money: "12 Oct 2026" (a day, "YYYY-MM-DD", or a timestamp).
export function formatDay(value) {
  if (!value) return '';
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(value + 'T12:00:00') : new Date(value);
  return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function daysUntil(day, today = new Date()) {
  const target = Date.UTC(...day.split('-').map((part, index) => Number(part) - (index === 1 ? 1 : 0)));
  const base = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((target - base) / 86400000);
}
