"""Values learned from your mail that must never reach an AI provider.

The fixed patterns in `redact()` cover the shapes of account numbers,
payment addresses and references. This adds the values themselves, as the
bank-alert reader and your rules find them:

- reference: a transaction reference or UTR ("SBIN426311234567"), so the same
  value is masked even in an email laid out differently;
- person: the name of a person you paid or who paid you;
- address: a payment address with its handle ("rentpay@ybl");
- investment_payee: a payee you or MailMind marked as an investment ("Jio
  Platforms"); numbers near it are masked like numbers near "SIP" or "fund".

They are kept on this computer (`ledger_learned_masks`, deleted with the
account) and applied at the last step before any request leaves, by the
investment guard (`guard_text` / `guard_payload`), so every route is covered.
Each process keeps them in memory and reads the table again at most every
30 seconds; a value learned in this process applies at once.
"""
import re
import sqlite3
import threading
import time

from .database import utc_timestamp

KINDS = ('reference', 'person', 'investment_payee', 'address')
REFRESH_SECONDS = 30
_LOCK = threading.Lock()
# values: what is masked now; learned: what this process stored itself, kept
# across every reload so a value learned here applies at once and stays.
_STATE = {'values': {kind: set() for kind in KINDS}, 'learned': {kind: set() for kind in KINDS},
          'loaded_at': float('-inf')}
REPLACEMENT = {'reference': '[REFERENCE]', 'person': '[PERSON]', 'address': '[UPI_ID]'}


def _clean(value):
    return ' '.join(str(value or '').split())


def remember(conn, account_id, items):
    """Store (value, kind) pairs; shorter than 3 characters is never stored
    (it would mask ordinary words)."""
    stamp = utc_timestamp()
    rows = [(account_id, _clean(value)[:120], kind, stamp) for value, kind in items
            if kind in KINDS and len(_clean(value)) >= 3]
    if rows:
        conn.executemany('INSERT OR IGNORE INTO ledger_learned_masks(account_id,value,kind,created_at) VALUES (?,?,?,?)',
                         rows)
        with _LOCK:
            for _, value, kind, _ in rows:
                _STATE['values'][kind].add(value)
                _STATE['learned'][kind].add(value)


def load(conn):
    """Read every stored value (all accounts on this computer: the stricter
    choice when two accounts share one machine)."""
    values = {kind: set() for kind in KINDS}
    try:
        for row in conn.execute('SELECT value,kind FROM ledger_learned_masks'):
            values[row[1]].add(row[0])
    except sqlite3.Error:
        return
    with _LOCK:
        _STATE['values'] = {kind: values[kind] | _STATE['learned'][kind] for kind in KINDS}
        _STATE['loaded_at'] = time.monotonic()


def current():
    """The values to mask now, refreshed from the database at most every 30 s."""
    with _LOCK:
        stale = time.monotonic() - _STATE['loaded_at'] > REFRESH_SECONDS
    if stale:
        _refresh_from_disk()
    with _LOCK:
        return {kind: frozenset(values) for kind, values in _STATE['values'].items()}


def _refresh_from_disk():
    try:
        from .config import Settings
        path = Settings.from_environment().db_path
        conn = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=1)
    except Exception:
        with _LOCK:
            _STATE['loaded_at'] = time.monotonic()  # no database (tests, first start): try again later
        return
    try:
        load(conn)
    finally:
        conn.close()
    with _LOCK:
        _STATE['loaded_at'] = time.monotonic()


def reset():
    """Forget everything in memory (tests; account deletion reloads)."""
    with _LOCK:
        _STATE['values'] = {kind: set() for kind in KINDS}
        _STATE['learned'] = {kind: set() for kind in KINDS}
        _STATE['loaded_at'] = float('-inf')


def _pattern(value):
    words = [re.escape(word) for word in value.split()]
    return re.compile(r'(?i)(?<![\w@.-])' + r'\s+'.join(words) + r'(?![\w@-])')


def mask(text):
    """References, people and payment addresses learned from your mail,
    replaced wherever they appear."""
    if not text:
        return text
    values = current()
    for kind in ('address', 'reference', 'person'):
        for value in sorted(values[kind], key=len, reverse=True):
            text = _pattern(value).sub(REPLACEMENT[kind], text)
    return text


def investment_payees():
    """Payee names that count as investment words for the investment guard."""
    return current()['investment_payee']
