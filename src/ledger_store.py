"""Ledger rows: scan saved mail in bounded steps, and answer the Money tab.

The worker scans newest-first. The local detector skips mail that is not a
transaction without any provider call. For the rest, at most one cloud
extraction runs per cycle (and at most one every LEDGER_CLOUD_INTERVAL
seconds) through the assistant call slots; a temporary failure retries with
backoff, and after the attempt limit, or on a permanent failure, the local
rules decide. Rows you corrected are never overwritten.
"""
from datetime import date, datetime, timedelta, timezone
import time
from zoneinfo import ZoneInfo

from .database import utc_timestamp
from .intelligence_contract import DEFAULT_TIMEZONE, TokenOperation
from .email_signals import domain_of
from .ledger import (EXTRACTION_VERSION, OUTPUT_SCHEMA, SYSTEM_INSTRUCTION, cancellation_notice, extract_by_rules,
                     is_transaction, merchant_from_sender, provider_contents, resolve_cloud_answer)
from .money_book import (ENTRY_DECISIONS, NEEDS_CHECK, OVERRULABLE, REASONS, SUBSCRIPTION_DECISIONS, build_book,
                         insights, month_calculation)
from .spending_categories import CATEGORIES, CHOOSABLE, LABELS, by_category
from .provider_policy import retry_delay

SCAN_LIMIT = 20
LEDGER_CLOUD_INTERVAL = 10
_LAST_CLOUD_CALL = {}
SPEND_KINDS = ('purchase', 'subscription', 'debit')


def _received(created_at):
    moment = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
    return moment.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).date()


def save_entry(conn, account_id, email_id, entry, occurred_at):
    """Insert or refresh the row for this email; a corrected row is kept."""
    stamp = utc_timestamp()
    conn.execute(
        """INSERT INTO ledger_entries(account_id,email_id,kind,amount_minor,currency,merchant,occurred_at,
               renews_on,period,evidence,source,extraction_version,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(account_id,email_id) DO UPDATE SET
               kind=excluded.kind,amount_minor=excluded.amount_minor,currency=excluded.currency,
               merchant=excluded.merchant,renews_on=excluded.renews_on,period=excluded.period,
               evidence=excluded.evidence,source=excluded.source,
               extraction_version=excluded.extraction_version,updated_at=excluded.updated_at,
               revision=ledger_entries.revision+1
           WHERE ledger_entries.user_corrected=0""",
        (account_id, email_id, entry['kind'], entry['amount_minor'], entry['currency'], entry['merchant'],
         occurred_at, entry['renews_on'], entry['period'], entry['evidence'], entry['source'],
         EXTRACTION_VERSION, stamp, stamp))


def _forget_entry(conn, account_id, email_id):
    """A rescan found no transaction here: drop the old row, unless you
    corrected it (your correction is kept)."""
    conn.execute('DELETE FROM ledger_entries WHERE account_id=? AND email_id=? AND user_corrected=0',
                 (account_id, email_id))


def _note_cancellation(conn, account_id, row):
    """Record (or clear) a "your subscription has been cancelled" notice."""
    evidence = cancellation_notice(row['subject'], row['body'])
    if evidence is None:
        conn.execute('DELETE FROM ledger_events WHERE account_id=? AND email_id=?', (account_id, row['email_id']))
        return False
    from email.utils import parseaddr
    address = parseaddr(row['sender'] or '')[1]
    conn.execute(
        """INSERT INTO ledger_events(account_id,email_id,event,merchant,sender_domain,occurred_at,evidence)
           VALUES (?,?,'cancelled',?,?,?,?)
           ON CONFLICT(account_id,email_id) DO UPDATE SET merchant=excluded.merchant,
               sender_domain=excluded.sender_domain,occurred_at=excluded.occurred_at,evidence=excluded.evidence""",
        (account_id, row['email_id'], merchant_from_sender(row['sender'], account_id)[:80],
         (domain_of(address) or None), row['created_at'], evidence[:200]))
    return True


def _mark(conn, account_id, email_id, status, *, attempts=0, retry_at=0.0, code=None):
    conn.execute(
        """INSERT INTO ledger_scans(account_id,email_id,status,extraction_version,attempt_count,next_retry_at,
               error_code,updated_at) VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(account_id,email_id) DO UPDATE SET status=excluded.status,
               extraction_version=excluded.extraction_version,attempt_count=excluded.attempt_count,
               next_retry_at=excluded.next_retry_at,error_code=excluded.error_code,updated_at=excluded.updated_at""",
        (account_id, email_id, status, EXTRACTION_VERSION, attempts, retry_at, code, utc_timestamp()))


def due_scans(conn, account_id, limit, now):
    return conn.execute(
        """SELECT e.email_id,e.sender,e.subject,e.body,e.created_at,s.attempt_count FROM email_logs e
           LEFT JOIN ledger_scans s ON s.account_id=e.account_id AND s.email_id=e.email_id
           WHERE e.account_id=? AND COALESCE(e.human_label,e.prediction) IN ('IMPORTANT','UPDATES')
             AND (s.email_id IS NULL OR s.extraction_version!=? OR (s.status='retry' AND s.next_retry_at<=?))
           ORDER BY e.created_at DESC,e.email_id LIMIT ?""",
        (account_id, EXTRACTION_VERSION, now, limit)).fetchall()


def scan_ledger(manager, context, token, *, fence, guard, extract, recorder_factory=None, limit=SCAN_LIMIT,
                now=None, monotonic=time.monotonic):
    """One bounded step. `extract(contents, recorder, guard)` is the cloud
    call (None in local-only mode); returns counts."""
    settings = manager.settings
    now = time.time() if now is None else now
    with manager.guard(context) as conn:
        fence(manager, context, token, conn)
        rows = due_scans(conn, context.account_id, limit, now)
    counts = {'scanned': 0, 'entries': 0, 'not_transaction': 0, 'retry': 0, 'cancellations': 0}
    cloud_used = False
    for row in rows:
        counts['scanned'] += 1
        received = _received(row['created_at'])
        if not is_transaction(row['subject'], row['body']):
            with manager.guard(context) as conn:
                fence(manager, context, token, conn)
                counts['cancellations'] += _note_cancellation(conn, context.account_id, row)
                _forget_entry(conn, context.account_id, row['email_id'])
                _mark(conn, context.account_id, row['email_id'], 'not_transaction')
            counts['not_transaction'] += 1
            continue
        entry, failure = None, None
        last = _LAST_CLOUD_CALL.get(context.account_id, float('-inf'))
        from .investment_privacy import investment_record
        private = investment_record(row['sender'], row['subject'], row['body']) is not None
        if extract is not None and not settings.local_only and not private:
            if cloud_used or monotonic() - last < LEDGER_CLOUD_INTERVAL:
                counts['scanned'] -= 1
                continue  # this receipt waits for a later cycle's cloud slot
            cloud_used = True
            _LAST_CLOUD_CALL[context.account_id] = monotonic()
            contents, masked, amounts = provider_contents(row['sender'], row['subject'], row['body'], received)
            recorder = recorder_factory(row['email_id'], row['attempt_count'] or 0) if recorder_factory else None
            try:
                answer, source = extract(contents, recorder, guard)
                entry = resolve_cloud_answer(answer, sender=row['sender'], masked=masked, amounts=amounts,
                                             received=received, source=source, subject=row['subject'],
                                             body=row['body'], account_address=context.account_id)
            except Exception as error:
                from .account_state import WorkCancelled
                if isinstance(error, WorkCancelled):
                    raise
                failure = error
        attempts = (row['attempt_count'] or 0) + 1
        with manager.guard(context) as conn:
            fence(manager, context, token, conn)
            counts['cancellations'] += _note_cancellation(conn, context.account_id, row)
            temporary = failure is not None and getattr(failure, 'retryable', False)
            if temporary and attempts < settings.max_processing_attempts:
                _mark(conn, context.account_id, row['email_id'], 'retry', attempts=attempts,
                      retry_at=now + retry_delay(attempts), code=getattr(failure, 'code', 'ledger_extraction_failed'))
                counts['retry'] += 1
                continue
            if entry is None:
                # Local-only, no provider, a permanent failure, or out of retries.
                entry = extract_by_rules(row['sender'], row['subject'], row['body'], received, context.account_id)
            if entry is None or entry.get('kind') == 'none':
                _forget_entry(conn, context.account_id, row['email_id'])
                _mark(conn, context.account_id, row['email_id'], 'not_transaction')
                counts['not_transaction'] += 1
                continue
            save_entry(conn, context.account_id, row['email_id'], entry, row['created_at'])
            _mark(conn, context.account_id, row['email_id'], 'done', attempts=attempts,
                  code=getattr(failure, 'code', None) if failure else None)
            counts['entries'] += 1
    return counts


def cloud_extractor(settings):
    """The provider call used by the worker: assistant slots, own schema."""
    from .llm_api import call_structured
    def extract(contents, recorder, guard):
        value, source, _model = call_structured(
            contents, system=SYSTEM_INSTRUCTION, schema=OUTPUT_SCHEMA, schema_name='mailmind_ledger',
            settings=settings, operation=TokenOperation.LEDGER_EXTRACTION.value, validate=lambda value: value,
            usage_recorder=recorder, before_request=guard, budget_seconds=settings.classification_budget_seconds,
            max_output_tokens=512, record_key='ledger', max_chars=4000)
        return value, source
    return extract


# --- reads for the Money tab ----------------------------------------------------

def month_bounds(month, timezone_name=DEFAULT_TIMEZONE):
    """UTC start/end of a local calendar month 'YYYY-MM'."""
    zone = ZoneInfo(timezone_name)
    year, number = (int(part) for part in month.split('-'))
    start = datetime(year, number, 1, tzinfo=zone)
    end = datetime(year + (number == 12), number % 12 + 1, 1, tzinfo=zone)
    return utc_timestamp(start), utc_timestamp(end)


def local_month(moment=None, timezone_name=DEFAULT_TIMEZONE):
    moment = moment or datetime.now(timezone.utc)
    return moment.astimezone(ZoneInfo(timezone_name)).strftime('%Y-%m')


def _shift_month(month, delta):
    year, number = (int(part) for part in month.split('-'))
    index = year * 12 + number - 1 + delta
    return f'{index // 12:04d}-{index % 12 + 1:02d}'


ENTRY_FIELDS = ('entry_id', 'email_id', 'kind', 'amount_minor', 'currency', 'merchant', 'occurred_at', 'renews_on',
                'period', 'evidence', 'source', 'revision')


def public_entry(row):
    """A stored row as the API shows it (the book adds its decision)."""
    entry = {key: row[key] for key in ENTRY_FIELDS} | {'user_corrected': bool(row['user_corrected'])}
    for key in ('merchant_display', 'merchant_key', 'status', 'reason', 'reason_label', 'reason_text', 'related_to',
                'decision', 'category', 'category_label', 'category_reason', 'category_source'):
        if key in row.keys() if hasattr(row, 'keys') else key in row:
            entry[key] = row[key]
    return entry


def load_book(conn, account_id, today=None):
    """Every stored row with its email's sender, subject and body, your
    decisions and the cancellation notices, decided by the Money book."""
    today = today or datetime.now(ZoneInfo(DEFAULT_TIMEZONE)).date()
    rows = [dict(row) for row in conn.execute(
        """SELECT l.*, e.sender, e.subject, substr(e.body,1,20000) AS body FROM ledger_entries l
           JOIN email_logs e ON e.account_id=l.account_id AND e.email_id=l.email_id
           WHERE l.account_id=?""", (account_id,))]
    decisions = {(row['target'], row['target_key']): row['decision'] for row in conn.execute(
        'SELECT target,target_key,decision FROM ledger_decisions WHERE account_id=?', (account_id,))}
    events = [dict(row) for row in conn.execute(
        'SELECT email_id,merchant,sender_domain,occurred_at,evidence FROM ledger_events WHERE account_id=?',
        (account_id,))]
    choices = {row['merchant_key']: row['category'] for row in conn.execute(
        'SELECT merchant_key,category FROM ledger_merchant_categories WHERE account_id=?', (account_id,))}
    return build_book(rows, decisions=decisions, events=events, account_address=account_id, today=today,
                      merchant_categories=choices)


def _in(entry, start, end):
    return start <= entry['occurred_at'] < end


def _totals(entries):
    """Per currency: the sums of the book's counted rows, and the bills due
    (unique, not excluded by you), which are shown but never added to spent."""
    totals = {}
    for entry in entries:
        bucket = totals.setdefault(entry['currency'], {'spent_minor': 0, 'refunds_minor': 0, 'bills_minor': 0,
                                                       'count': 0})
        if entry['status'] == 'counted':
            bucket['count'] += 1
            key = 'spent_minor' if entry['reason'] == 'spent' else 'refunds_minor'
            bucket[key] += entry['amount_minor']
        elif entry['reason'] == 'bill_due':
            bucket['bills_minor'] += entry['amount_minor']
    for bucket in totals.values():
        bucket['net_minor'] = bucket['spent_minor'] - bucket['refunds_minor']
    return totals


def ledger_summary(conn, account_id, month, today=None):
    book = load_book(conn, account_id, today)
    start, end = month_bounds(month)
    rows = [entry for entry in book.entries if _in(entry, start, end)]
    totals = _totals(rows)
    counts = {}
    for entry in book.entries:
        counts[entry['currency']] = counts.get(entry['currency'], 0) + 1
    currency = max(sorted(counts), key=counts.get) if counts else 'INR'
    trend, category_trend, twelve = [], [], {}
    for offset in range(-11, 1):
        label = _shift_month(month, offset)
        in_month = [entry for entry in book.entries if _in(entry, *month_bounds(label))]
        bucket = _totals(in_month).get(currency, {})
        trend.append({'month': label, 'spent_minor': bucket.get('spent_minor', 0),
                      'refunds_minor': bucket.get('refunds_minor', 0)})
        # Charts: each month's counted spending by category. The categories of
        # a month add up exactly to that month's spent.
        spent = {}
        for entry in in_month:
            if entry['status'] == 'counted' and entry['reason'] == 'spent' and entry['currency'] == currency:
                spent[entry['category']] = spent.get(entry['category'], 0) + entry['amount_minor']
                twelve[entry['category']] = twelve.get(entry['category'], 0) + entry['amount_minor']
        category_trend.append({'month': label, 'categories': spent})
    # The five largest categories over the twelve months keep one colour in
    # every chart; everything else is drawn as "Other".
    top_categories = [key for key, _amount in sorted(twelve.items(), key=lambda pair: (-pair[1], pair[0]))][:5]
    month_start, month_end = month_bounds(month)
    first_day = date.fromisoformat(month + '-01')
    last_day = (date(first_day.year + (first_day.month == 12), first_day.month % 12 + 1, 1) - timedelta(days=1))
    daily = {}
    for entry in book.entries:
        if (entry['status'] == 'counted' and entry['reason'] == 'spent' and entry['currency'] == currency
                and _in(entry, month_start, month_end)):
            day = _received(entry['occurred_at']).isoformat()
            count, amount = daily.get(day, (0, 0))
            daily[day] = (count + 1, amount + entry['amount_minor'])
    from .festivals import occurrences
    festival_days = [{'name': item['name'], 'from': item['start'].isoformat(), 'to': item['end'].isoformat()}
                     for item in occurrences(first_day - timedelta(days=40), last_day + timedelta(days=40))
                     if item['start'] <= last_day and item['end'] >= first_day]
    merchants = {}
    for entry in rows:
        if entry['status'] == 'counted' and entry['reason'] == 'spent':
            item = merchants.setdefault((entry['merchant_display'], entry['currency']), {
                'merchant': entry['merchant_display'], 'currency': entry['currency'], 'count': 0, 'spent_minor': 0})
            item['count'] += 1
            item['spent_minor'] += entry['amount_minor']
    scans = {row['status']: row['count'] for row in conn.execute(
        'SELECT status,COUNT(*) AS count FROM ledger_scans WHERE account_id=? GROUP BY status', (account_id,))}
    waiting = conn.execute(
        """SELECT COUNT(*) FROM email_logs e LEFT JOIN ledger_scans s
               ON s.account_id=e.account_id AND s.email_id=e.email_id
           WHERE e.account_id=? AND COALESCE(e.human_label,e.prediction) IN ('IMPORTANT','UPDATES')
             AND (s.email_id IS NULL OR s.extraction_version!=?)""",
        (account_id, EXTRACTION_VERSION)).fetchone()[0]
    invested = investments(conn, account_id, month, today)
    # "Today" comes from this computer's clock, in India time, every time it
    # is asked; the browser shows this day, never its own guess.
    clock_today = today or datetime.now(ZoneInfo(DEFAULT_TIMEZONE)).date()
    return {'month': month, 'today': clock_today.isoformat(), 'currency': currency, 'totals': totals, 'trend': trend,
            'invested': {'amount_minor': invested['invested_minor'], 'count': invested['count'],
                         'unstated': invested['unstated'], 'incomplete': invested['incomplete'] is not None,
                         'problems': len(invested['problems']),
                         'needs_check': invested['unverified'] + len(invested['unrecognised']) + len(invested['problems'])},
            'merchants': sorted(merchants.values(), key=lambda item: (-item['spent_minor'], item['merchant']))[:10],
            'calculation': month_calculation(rows, currency),
            'by_category': by_category(rows, currency),
            'category_trend': category_trend,
            'top_categories': top_categories,
            'daily': [{'day': (first_day + timedelta(days=offset)).isoformat(),
                       'count': daily.get((first_day + timedelta(days=offset)).isoformat(), (0, 0))[0],
                       'spent_minor': daily.get((first_day + timedelta(days=offset)).isoformat(), (0, 0))[1]}
                      for offset in range((last_day - first_day).days + 1)],
            'festival_days': festival_days,
            'categories': [{'key': key, 'label': label, 'group': group} for key, label, group in CATEGORIES],
            # One count everywhere: payments waiting for you (all months) plus
            # investment confirmations that could not be counted, exactly the
            # length of the review queue.
            'needs_check': review_queue(conn, account_id, today)['total'],
            'needs_check_payments': sum(1 for entry in book.entries if entry['status'] == 'needs_check'),
            'scan': {'done': scans.get('done', 0), 'not_transaction': scans.get('not_transaction', 0),
                     'retry': scans.get('retry', 0), 'waiting': waiting}}


def investments(conn, account_id, month, today=None):
    """The month's SIP and fund purchases, reconciled from the distributor's
    and the registrars' confirmations (src/investments.py), plus the last
    twelve months' invested totals."""
    from .investments import load_investments, month_view
    today = today or datetime.now(ZoneInfo(DEFAULT_TIMEZONE)).date()
    installments, schedules, problems, unrecognised, orders = load_investments(conn, account_id)
    view = month_view(installments, schedules, problems, month, today, unrecognised, orders)
    from .investment_privacy import records_in_spam
    view['in_spam'] = records_in_spam(conn, account_id)
    def by_fund(label):
        funds = {}
        for item in installments:
            if item.trade_date.strftime('%Y-%m') == label and item.amount_minor is not None and (
                    item.check is not None or any(proof['source'] == 'distributor' for proof in item.proofs)):
                funds[item.fund] = funds.get(item.fund, 0) + item.amount_minor
        return funds
    view['trend'] = []
    for label in (_shift_month(month, offset) for offset in range(-11, 1)):
        funds = by_fund(label)
        # A month's funds add up exactly to its invested total (proved installments only).
        view['trend'].append({'month': label, 'invested_minor': sum(funds.values()), 'funds': funds})
    return view


def plan_ahead(conn, account_id, today=None):
    """Festivals, trips and the next 30 days, from this account's own
    history (src/plan_ahead.py). Read on every request; nothing is stored."""
    from .investments import load_investments
    from .plan_ahead import Context, find_trips, plan
    today = today or datetime.now(ZoneInfo(DEFAULT_TIMEZONE)).date()
    book = load_book(conn, account_id, today)
    first = conn.execute('SELECT MIN(created_at) FROM email_logs WHERE account_id=?', (account_id,)).fetchone()[0]
    context = Context(entries=book.entries, local_day=_received, first_mail=_received(first) if first else today,
                      today=today)
    from .plan_ahead import TRAVEL_DOMAINS
    clauses = ' OR '.join(['sender LIKE ?'] * len(TRAVEL_DOMAINS))
    rows = [dict(row) for row in conn.execute(
        f'SELECT email_id,sender,subject,substr(body,1,20000) AS body,created_at FROM email_logs WHERE account_id=? AND ({clauses})',
        (account_id, *[f'%{domain}%' for domain in TRAVEL_DOMAINS]))]
    installments, schedules, _problems, _unrecognised, _orders = load_investments(conn, account_id)
    return plan(context, book.subscriptions, installments, schedules, find_trips(rows, _received))


ENTRY_FILTERS = ('all', 'counted', 'not_counted', 'needs_check')


def filter_entries(entries, *, month=None, merchant=None, status='all', category=None, kind=None, search=None):
    """The Transactions filters; every one narrows the same book."""
    if month:
        start, end = month_bounds(month)
        entries = [entry for entry in entries if _in(entry, start, end)]
    if merchant:
        entries = [entry for entry in entries if merchant in (entry['merchant'], entry['merchant_display'])]
    if status != 'all':
        entries = [entry for entry in entries if entry['status'] == status]
    if category:
        entries = [entry for entry in entries if entry['category'] == category]
    if kind:
        entries = [entry for entry in entries if entry['kind'] == kind]
    if search:
        needle = ' '.join(search.casefold().split())
        entries = [entry for entry in entries if needle in ' '.join(
            f"{entry['merchant_display']} {entry['merchant']} {entry.get('evidence') or ''} {entry.get('subject') or ''} "
            f"{entry['category_label']}".casefold().split())]
    return sorted(entries, key=lambda entry: (entry['occurred_at'], entry['entry_id']), reverse=True)


def list_entries(conn, account_id, *, month=None, merchant=None, status='all', category=None, kind=None, search=None,
                 limit=50, offset=0, today=None):
    entries = filter_entries(load_book(conn, account_id, today).entries, month=month, merchant=merchant, status=status,
                             category=category, kind=kind, search=search)
    return [public_entry(entry) for entry in entries[offset:offset + limit]], len(entries)


EXPORT_COLUMNS = ('Date', 'Merchant', 'Category', 'Type', 'Status', 'Why', 'Money', 'Amount', 'Currency',
                  'Quote from the email', 'Read by', 'Email ID')
KIND_WORDS = {'purchase': 'Purchase', 'subscription': 'Subscription', 'refund': 'Refund', 'bill': 'Bill due',
              'debit': 'Debit', 'investment': 'Investment', 'transfer': 'Transfer (own accounts)'}
STATUS_WORDS = {'counted': 'Counted', 'not_counted': 'Not counted', 'needs_check': 'Needs your check'}
SOURCE_WORDS = {'local': 'Rules on this computer', 'gemini': 'Gemini (amount filled in locally)',
                'groq': 'Groq (amount filled in locally)'}


def _cell(value):
    """A spreadsheet never runs a cell as a formula (=, +, -, @ at the start)."""
    text = '' if value is None else str(value)
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


def _plain(amount_minor):
    """1234.50: a plain number a spreadsheet adds up (no symbol, no commas)."""
    return f"{amount_minor // 100}.{amount_minor % 100:02d}"


def export_csv(conn, account_id, **filters):
    """The filtered transactions as CSV, built on this computer: one row per
    payment in words a person reads (not internal keys), its amount as a
    plain number, the quote on one line, then the totals that the Money tab
    shows, so the file explains and checks itself."""
    import csv
    import io
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator='\r\n')
    writer.writerow(EXPORT_COLUMNS)
    rows = filter_entries(load_book(conn, account_id).entries, **filters)
    totals = {}
    for entry in rows:
        money_in = entry['kind'] == 'refund'
        quote = ' '.join((entry.get('evidence') or '').split())
        # An investment amount never leaves the app, not even in a file you
        # might share: the row stays (fund, date), the amount does not.
        investment = entry['kind'] == 'investment'
        if investment:
            from .investment_privacy import guard_text
            quote = guard_text('investment ' + quote)[len('investment '):]
        writer.writerow([_cell(item) for item in (
            _received(entry['occurred_at']).isoformat(), entry['merchant_display'], entry['category_label'],
            KIND_WORDS.get(entry['kind'], entry['kind']), STATUS_WORDS.get(entry['status'], entry['status']),
            entry['reason_label'], 'In' if money_in else 'Out',
            'Hidden (investment)' if investment else _plain(entry['amount_minor']), entry['currency'],
            quote, 'Corrected by you' if entry.get('user_corrected') else SOURCE_WORDS.get(entry['source'], entry['source']),
            entry['email_id'])])
        if entry['status'] == 'counted':
            bucket = totals.setdefault(entry['currency'], [0, 0])
            bucket[1 if money_in else 0] += entry['amount_minor']
    if rows:
        writer.writerow([])
        for currency, (spent, refunds) in sorted(totals.items()):
            writer.writerow(['', 'Total counted as spent', '', '', '', '', 'Out', _plain(spent), currency])
            if refunds:
                writer.writerow(['', 'Total refunds', '', '', '', '', 'In', _plain(refunds), currency])
        writer.writerow(['', f'{len(rows)} payments listed; only rows with status Counted are in the totals.'])
    return stream.getvalue()


def set_category(conn, account_id, merchant_key, category):
    """Put every payment from this merchant in `category` (None undoes it)."""
    if category is not None and category not in CHOOSABLE:
        raise DecisionRejected('Choose one of the listed categories.')
    if not any(entry['merchant_key'] == merchant_key for entry in load_book(conn, account_id).entries):
        return False
    if category is None:
        conn.execute('DELETE FROM ledger_merchant_categories WHERE account_id=? AND merchant_key=?',
                     (account_id, merchant_key))
    else:
        stamp = utc_timestamp()
        conn.execute(
            """INSERT INTO ledger_merchant_categories(account_id,merchant_key,category,created_at,updated_at)
               VALUES (?,?,?,?,?) ON CONFLICT(account_id,merchant_key)
               DO UPDATE SET category=excluded.category,updated_at=excluded.updated_at""",
            (account_id, merchant_key, category, stamp, stamp))
    return True


def review_queue(conn, account_id, today=None):
    """Everything waiting for you, in one list: payments that need your
    check (all months) and investment confirmations that could not be
    counted. Nothing here is in any total until you decide."""
    from .investments import load_investments, reconcile  # noqa: F401
    entries = [public_entry(entry) for entry in sorted(
        (entry for entry in load_book(conn, account_id, today).entries if entry['status'] == 'needs_check'),
        key=lambda entry: (entry['occurred_at'], entry['entry_id']), reverse=True)][:100]
    installments, _schedules, problems, unrecognised, _orders = load_investments(conn, account_id)
    investments = []
    for item in installments:
        proved = item.check is not None or any(proof['source'] == 'distributor' for proof in item.proofs)
        if item.amount_minor is None or not proved:
            investments.append({'kind': 'unstated' if item.amount_minor is None else 'unverified', 'fund': item.fund,
                                'trade_date': item.trade_date.isoformat(), 'amount_minor': item.amount_minor,
                                'email_id': item.proofs[0]['email_id'],
                                'why': ('The confirmation does not state the amount.' if item.amount_minor is None else
                                        'The amount could not be cross-checked (no units and NAV, no distributor table).')})
    investments += [{'kind': 'problem', 'fund': None, 'trade_date': None, 'amount_minor': None, 'email_id': email_id,
                     'why': why} for email_id, _subject, why in problems]
    investments += [{'kind': 'unrecognised', 'fund': None, 'trade_date': None, 'amount_minor': None, 'email_id': email_id,
                     'why': f'{description[0].upper()}{description[1:]} in a layout MailMind cannot read yet.'}
                    for email_id, _subject, description in unrecognised]
    return {'entries': entries, 'investments': investments[:100], 'total': len(entries) + len(investments)}


def get_entry(conn, account_id, entry_id, today=None):
    for entry in load_book(conn, account_id, today).entries:
        if entry['entry_id'] == entry_id:
            return public_entry(entry)
    return None


class EntryConflict(Exception):
    pass


def correct_entry(conn, account_id, entry_id, expected_revision, changes):
    row = conn.execute('SELECT * FROM ledger_entries WHERE account_id=? AND entry_id=?',
                       (account_id, entry_id)).fetchone()
    if row is None:
        return None
    if row['revision'] != expected_revision:
        raise EntryConflict()
    allowed = {key: value for key, value in changes.items() if key in ('amount_minor', 'merchant', 'kind')}
    if allowed:
        assignments = ', '.join(f'{key}=?' for key in allowed)
        conn.execute(f'UPDATE ledger_entries SET {assignments},user_corrected=1,revision=revision+1,updated_at=? '
                     'WHERE account_id=? AND entry_id=?', (*allowed.values(), utc_timestamp(), account_id, entry_id))
    return get_entry(conn, account_id, entry_id)


class DecisionRejected(Exception):
    pass


def set_decision(conn, account_id, target, key, decision):
    """Record your decision (None removes it: undo). An entry is named by its
    email ID, a subscription by its key from the subscriptions list."""
    if target == 'entry':
        if conn.execute('SELECT 1 FROM ledger_entries WHERE account_id=? AND email_id=?',
                        (account_id, key)).fetchone() is None:
            return False
        if decision not in (None, *ENTRY_DECISIONS):
            raise DecisionRejected('An entry can be counted or not counted.')
        if decision == 'count':
            entry = next((item for item in load_book(conn, account_id).entries if item['email_id'] == key), None)
            reason = entry['reason'] if entry else None
            if entry and entry['decision'] != 'count' and entry['status'] != 'counted' and reason not in OVERRULABLE:
                raise DecisionRejected(f'"{REASONS[reason][0]}" is decided by the kind: correct the kind instead.')
    else:
        if not any(item['key'] == key for item in load_book(conn, account_id).subscriptions):
            return False
        if decision not in (None, *SUBSCRIPTION_DECISIONS):
            raise DecisionRejected('A subscription can be active, cancelled or not a subscription.')
    if decision is None:
        conn.execute('DELETE FROM ledger_decisions WHERE account_id=? AND target=? AND target_key=?',
                     (account_id, target, key))
    else:
        stamp = utc_timestamp()
        conn.execute(
            """INSERT INTO ledger_decisions(account_id,target,target_key,decision,created_at,updated_at)
               VALUES (?,?,?,?,?,?) ON CONFLICT(account_id,target,target_key)
               DO UPDATE SET decision=excluded.decision,updated_at=excluded.updated_at""",
            (account_id, target, key, decision, stamp, stamp))
    return True


def subscriptions(conn, account_id, today=None):
    """Every subscription the book found, with its status and proof. Only
    active ones are in the monthly total; the calculation lists them."""
    found = load_book(conn, account_id, today).subscriptions
    totals = {}
    for item in found:
        if item['status'] == 'active':
            bucket = totals.setdefault(item['currency'], {'currency': item['currency'], 'monthly_minor': 0, 'count': 0})
            bucket['monthly_minor'] += item['monthly_minor']
            bucket['count'] += 1
    return {'subscriptions': found, 'insights': insights(found), 'totals': sorted(totals.values(),
                                                                                  key=lambda item: item['currency'])}
