import { useEffect, useState } from 'react';

const PAGE = 100;

// Every payment of one month (all statuses), fetched page by page, so a
// figure can be shown as the exact payments that add up to it.
export function useMonthEntries(api, month, enabled = true) {
  const [state, setState] = useState({ status: 'idle', entries: [], error: '' });
  useEffect(() => {
    if (!enabled || !month || !api) return undefined;
    const controller = new AbortController();
    setState({ status: 'loading', entries: [], error: '' });
    (async () => {
      const entries = [];
      for (let offset = 0; ; offset += PAGE) {
        const page = await api.request(`/ledger/entries?month=${month}&status=all&limit=${PAGE}&offset=${offset}`, { signal: controller.signal });
        entries.push(...page.entries);
        if (entries.length >= page.total || !page.entries.length) break;
      }
      setState({ status: 'ready', entries, error: '' });
    })().catch(error => {
      if (error.name !== 'AbortError') setState({ status: 'error', entries: [], error: error.message });
    });
    return () => controller.abort();
  }, [api, month, enabled]);
  return state;
}

// The same rules as the server's totals (src/ledger_store.py _totals).
export const FIGURE_ROWS = {
  spent: entry => entry.status === 'counted' && entry.reason === 'spent',
  refunds: entry => entry.status === 'counted' && entry.reason === 'refund',
  bills: entry => entry.status === 'counted' && entry.kind === 'bill',
};

export const sumOf = rows => rows.reduce((sum, entry) => sum + entry.amount_minor, 0);
