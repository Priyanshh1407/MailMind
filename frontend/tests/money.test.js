import test from 'node:test';
import assert from 'node:assert/strict';
import { validateResponse } from '../src/api.js';
import { daysUntil, formatMoney, monthlyWorking, parseMoney, shiftMonth } from '../src/money.js';

const identity = { account_id: 'synthetic@example.test', generation: 1 };
const entry = {
  entry_id: 3, email_id: 'synthetic-1', kind: 'purchase', amount_minor: 34000, currency: 'INR', merchant: 'Swiggy',
  occurred_at: '2026-09-02T08:00:00.000000Z', renews_on: null, period: null, evidence: 'Order total: Rs 340',
  source: 'gemini', revision: 0, user_corrected: false,
  merchant_display: 'Swiggy', status: 'counted', reason: 'spent', reason_label: 'Counted as spent',
  reason_text: 'Money that left your account.', related_to: null, decision: null,
  merchant_key: 'swiggy', category: 'food_delivery', category_label: 'Food delivery', category_reason: 'The merchant name contains "swiggy".', category_source: 'directory',
};
const categories = [{ key: 'food_delivery', label: 'Food delivery', group: 'Everyday' }, { key: 'uncategorised', label: 'Not categorised yet', group: 'Other' }];
const byCategory = [{ category: 'food_delivery', label: 'Food delivery', spent_minor: 34000, refunds_minor: 0, net_minor: 34000, count: 1 }];
const calculation = { currency: 'INR', spent: { count: 1, amount_minor: 34000 }, refunds: { count: 0, amount_minor: 0 },
  not_counted: [{ reason: 'duplicate', label: 'Duplicate copy', explanation: 'Already counted.', count: 1, amount_minor: 34000, needs_check: false }] };

test('amounts are formatted from minor units in the browser', () => {
  assert.equal(formatMoney(34000, 'INR'), '₹340');
  assert.equal(formatMoney(12345678, 'INR'), '₹1,23,456.78');
  assert.equal(formatMoney(1234, 'USD'), '$12.34');
  assert.equal(formatMoney(null, 'INR'), '-');
});

test('typed corrections parse to minor units and reject nonsense', () => {
  assert.equal(parseMoney('1,299.50'), 129950);
  assert.equal(parseMoney('₹ 340'), 34000);
  assert.equal(parseMoney('0'), null);
  assert.equal(parseMoney('12.345'), null);
  assert.equal(parseMoney('-5'), null);
  assert.equal(parseMoney('abc'), null);
});

test('months shift across year boundaries and renewal countdowns use calendar days', () => {
  assert.equal(shiftMonth('2026-01', -1), '2025-12');
  assert.equal(shiftMonth('2026-12', 1), '2027-01');
  assert.equal(daysUntil('2026-10-05', new Date(2026, 9, 1, 23, 30)), 4);
});

test('ledger responses are validated before the Money tab renders them', () => {
  const summary = {
    ...identity, month: '2026-09', currency: 'INR',
    totals: { INR: { spent_minor: 34000, refunds_minor: 0, bills_minor: 0, count: 1, net_minor: 34000 } },
    trend: [{ month: '2026-09', spent_minor: 34000, refunds_minor: 0 }],
    merchants: [{ merchant: 'Swiggy', currency: 'INR', count: 1, spent_minor: 34000 }],
    scan: { done: 1, not_transaction: 4, retry: 0, waiting: 0 }, calculation, needs_check: 0, needs_check_payments: 0, categories, by_category: byCategory,
    invested: { amount_minor: 450000, count: 3, unstated: 0, incomplete: false, problems: 0, needs_check: 0 },
  };
  assert.doesNotThrow(() => validateResponse('/ledger/summary?month=2026-09', 'GET', summary));
  assert.throws(() => validateResponse('/ledger/summary', 'GET', { ...summary, currency: 'BTC' }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/summary', 'GET', { ...summary, totals: { INR: { spent_minor: 1.5 } } }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/summary', 'GET', { ...summary, calculation: { ...calculation, spent: { count: 1, amount_minor: 1.5 } } }), /Unexpected/);
  const page = { ...identity, entries: [entry], total: 1, limit: 50, offset: 0, status: 'all' };
  assert.doesNotThrow(() => validateResponse('/ledger/entries', 'GET', page));
  assert.doesNotThrow(() => validateResponse('/ledger/entries', 'GET', { ...page, entries: [{ ...entry, kind: 'investment', status: 'not_counted', reason: 'investment' }] }));
  assert.throws(() => validateResponse('/ledger/entries', 'GET', { ...page, entries: [{ ...entry, kind: 'gift' }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/entries', 'GET', { ...page, entries: [{ ...entry, status: 'maybe' }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/entries', 'GET', { ...page, entries: [{ ...entry, decision: 'delete' }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/entries', 'GET', { ...page, entries: [{ ...entry, category_source: 'ai' }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/summary', 'GET', { ...summary, by_category: [{ ...byCategory[0], spent_minor: 1.5 }] }), /Unexpected/);
  assert.doesNotThrow(() => validateResponse('/ledger/categories', 'PUT', { ...identity, merchant_key: 'swiggy', category: 'groceries', message: 'Saved.' }));
  assert.doesNotThrow(() => validateResponse('/ledger/review', 'GET', { ...identity, entries: [{ ...entry, status: 'needs_check', reason: 'from_you' }], total: 2,
    investments: [{ kind: 'unverified', fund: 'Alpha', trade_date: '2026-03-05', amount_minor: 250000, email_id: 'x', why: 'Not cross-checked.' }] }));
  assert.throws(() => validateResponse('/ledger/review', 'GET', { ...identity, entries: [], total: 1, investments: [{ kind: 'guessed', email_id: 'x', why: '', amount_minor: null }] }), /Unexpected/);
  assert.doesNotThrow(() => validateResponse('/ledger/decisions', 'PUT', { ...identity, target: 'entry', key: 'synthetic-1', decision: 'exclude', message: 'Saved.' }));
  assert.doesNotThrow(() => validateResponse('/ledger/entries/3', 'PATCH', { ...identity, entry: { ...entry, user_corrected: true }, message: 'Saved.' }));
  const subscription = { merchant: 'Netflix', currency: 'INR', period: 'monthly', amount_minor: 64900, monthly_minor: 64900,
    last_charged_at: '2026-09-05T08:00:00.000000Z', renews_on: '2026-10-05', charges: 3, category: 'streaming',
    email_id: 'synthetic-2', basis: 'stated', key: 'netflix|INR', counted_monthly_minor: 64900, evidence: 'Rs 649 charged',
    status: 'active', status_reason: 'Charged on 2026-09-05.', spending_category: 'Entertainment and subscriptions', decision: null, cancel_email_id: null, cancel_evidence: null,
    history: [{ entry_id: 4, email_id: 'synthetic-2', occurred_at: '2026-09-05T08:00:00.000000Z', amount_minor: 64900 }] };
  const list = { ...identity, subscriptions: [subscription], totals: [{ currency: 'INR', monthly_minor: 64900, count: 1 }],
    insights: [{ kind: 'overlap', category: 'streaming', currency: 'INR', merchants: ['Netflix', 'Spotify'], monthly_minor: 76800 }] };
  assert.doesNotThrow(() => validateResponse('/ledger/subscriptions', 'GET', list));
  assert.throws(() => validateResponse('/ledger/subscriptions', 'GET', { ...list, subscriptions: [{ ...subscription, period: 'daily' }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/subscriptions', 'GET', { ...list, subscriptions: [{ ...subscription, status: 'paused' }] }), /Unexpected/);
});

test('investment responses are validated: whole paise, a proof for every installment', () => {
  const installment = { fund: 'Alpha', scheme: 'Alpha Bluechip Fund - Gr', folio: '70000000001', trade_date: '2026-03-05', amount_minor: 250000,
    source: 'distributor', reference: '5100000001', counted: true, check: 'printed total', units: null, nav: null, proofs: [{ email_id: 'nj-1', source: 'distributor', evidence: '2500(A) 2500' }] };
  const data = { ...identity, month: '2026-03', invested_minor: 250000, count: 1, unstated: 0, unstated_emails: 0, unverified: 0, orders: 0, unrecognised: [], in_spam: [], by_folio: [{ fund: 'Alpha', folio: '70000000001', scheme: 'Alpha Bluechip Fund', count: 1, amount_minor: 250000 }], net_of_stamp_duty: false,
    funds: [{ fund: 'Alpha', count: 1, amount_minor: 250000 }], installments: [installment], schedule: null, incomplete: null, problems: [], plan: null,
    trend: [{ month: '2026-03', invested_minor: 250000 }] };
  assert.doesNotThrow(() => validateResponse('/ledger/investments?month=2026-11', 'GET', data));
  assert.doesNotThrow(() => validateResponse('/ledger/investments', 'GET', { ...data, installments: [{ ...installment, amount_minor: null }] }));
  assert.throws(() => validateResponse('/ledger/investments', 'GET', { ...data, invested_minor: 2500.5 }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/investments', 'GET', { ...data, installments: [{ ...installment, proofs: [] }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/investments', 'GET', { ...data, installments: [{ ...installment, source: 'guess' }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/investments', 'GET', { ...data, installments: [{ ...installment, check: 'trust me' }] }), /Unexpected/);
  const inbox = { ...identity, emails: [{ id: 'e1', subject: 'Investment record', sender: 'x', created_at: '2026-03-05T00:00:00Z', effective_category: 'SPAM', review_reason: null,
    investment: { description: 'an investment transaction confirmation from a mutual fund registrar', known_sender: true, auth_failed: false } }],
    total: 1, limit: 20, offset: 0, has_more: false, search_mode: 'text', semantic_available: true, semantic_index: { pending: 0, indexed: 1, failed: 0 } };
  assert.doesNotThrow(() => validateResponse('/emails', 'GET', inbox));
  assert.throws(() => validateResponse('/emails', 'GET', { ...inbox, emails: [{ ...inbox.emails[0], investment: { description: 'x' } }] }), /Unexpected/);
});

test('a plan is validated: whole paise, weeks that cover the amount, a total that is its items', () => {
  const tip = { amount_minor: 900000, weeks: 4, weekly_minor: 225000, covers_minor: 900000, basis: 'extra over usual' };
  const plan = { ...identity, today: '2026-11-20', first_mail: '2026-07-28', festival_dates_checked_on: '2026-11-20', disclaimer: 'Calculated from your previous spending habits.',
    festivals: [{ key: 'diwali', name: 'Diwali', day: '2027-10-29', days_away: 343, moon: false, suggestion: tip, why_none: null,
      window: { from: '2027-10-10', to: '2027-10-31' }, last: { day: '2026-11-08', from: '2026-10-22', to: '2026-11-10', days: 20 } }],
    trips: { upcoming: [], past: [], average_minor: null, trip_days: 7 },
    upcoming: { days: 30, total_minor: 64900, items: [{ kind: 'renewal', name: 'Netflix', day: '2026-12-05', amount_minor: 64900, certainty: 'at its last charged price', email_id: 'n' }] } };
  assert.doesNotThrow(() => validateResponse('/ledger/plan', 'GET', plan));
  assert.throws(() => validateResponse('/ledger/plan', 'GET', { ...plan, festivals: [{ ...plan.festivals[0], suggestion: { ...tip, covers_minor: 899999 } }] }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/plan', 'GET', { ...plan, upcoming: { ...plan.upcoming, total_minor: 1 } }), /Unexpected/);
  assert.throws(() => validateResponse('/ledger/plan', 'GET', { ...plan, upcoming: { ...plan.upcoming, items: [{ ...plan.upcoming.items[0], kind: 'guess' }] } }), /Unexpected/);
  const reminders = { ...identity, disclaimer: 'Calculated from your previous spending habits.', reminders: [{ reminder_key: 'festival:diwali:2027-10-29:8w', kind: 'festival', title: 'Diwali is about 8 weeks away', body: 'Open Money.', event_day: '2027-10-29', created_at: 'x' }] };
  assert.doesNotThrow(() => validateResponse('/ledger/reminders', 'GET', reminders));
  assert.throws(() => validateResponse('/ledger/reminders', 'GET', { ...reminders, reminders: [{ ...reminders.reminders[0], kind: 'lottery' }] }), /Unexpected/);
});

test('a subscription shows the exact arithmetic behind its monthly share', () => {
  assert.equal(monthlyWorking({ amount_minor: 64900, monthly_minor: 64900, currency: 'INR', period: 'monthly' }), '₹649 a month');
  assert.equal(monthlyWorking({ amount_minor: 149900, monthly_minor: 12492, currency: 'INR', period: 'yearly' }), '₹1,499 a year ÷ 12 = ₹124.92 a month');
  assert.equal(monthlyWorking({ amount_minor: 30000, monthly_minor: 10000, currency: 'INR', period: 'quarterly' }), '₹300 a quarter ÷ 3 = ₹100 a month');
});
