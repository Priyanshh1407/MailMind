"""Credit-card bills: when each is due, how much, and whether it is paid.

A credit-card statement is never spending (its purchases are counted one by
one), but its bill still has to be paid on time. This reads each statement,
on this computer and never through an AI, for its total due, its minimum due
and its payment due date, and looks for the payment that settles it: a
credit-card bill payment (from a bank alert or the card's own "payment
received" email) made on or after the statement's day and before the due date
plus a few days' grace, of at least the minimum due.

Each bill is one of:
- "paid": a payment that settles it was found (its amount and day are shown);
- "due": not paid yet, due on a known day (days_left from today);
- "overdue": not paid, and its due date has passed;
- "no_date": not paid, and the statement states no due date MailMind can read.

Dates are read, never guessed: a statement with no readable due date is
listed without one rather than given an estimated day.
"""
import re

from .ledger import find_amounts
from .money_book import merchant_key, same_payee
from .plan_ahead import _DATE, _parse_date

GRACE_DAYS = 5  # a payment a few days after the due date still settles that bill

_DUE = re.compile(r'(?i)\b(?:payment\s+due\s+date|due\s+date|pay(?:ment)?\s+by|due\s+on|payable\s+by)\s*[:\-]?\s*(?:on\s*)?(' + _DATE + ')')
_MINIMUM = re.compile(r'(?i)\bmin(?:imum)?\.?\s+(?:amount\s+)?(?:due|payable)\b')


def _text(entry):
    return re.sub(r'\s+', ' ', f"{entry.get('subject') or ''}\n{(entry.get('body') or '')[:6000]}")


def due_date(entry):
    """The statement's payment due date, or None when it states none."""
    match = _DUE.search(_text(entry))
    return _parse_date(match.group(1)) if match else None


def minimum_due(entry):
    """The minimum amount due, in paise, or None when the statement states none."""
    text = _text(entry)
    for amount in find_amounts(text):
        if _MINIMUM.search(text[max(0, amount.start - 30):amount.start]):
            return amount.minor
    return None


def card_bills(entries, today, local_day):
    """Every credit-card statement in the book, newest first, with its due
    date, amounts and whether it is paid. `entries` are book entries (each
    with its reason and category); `local_day` turns a timestamp into the
    user's calendar day."""
    statements = sorted((entry for entry in entries if entry['reason'] == 'card_statement'),
                        key=lambda entry: entry['occurred_at'])
    # A payment of a card bill; never a statement itself (a statement can share
    # the category, and must not settle its own bill).
    payments = sorted((entry for entry in entries if entry['category'] == 'card_payment' and entry['status'] != 'needs_check'
                       and entry['reason'] != 'card_statement'),
                      key=lambda entry: entry['occurred_at'])
    used = set()
    bills = []
    for statement in statements:
        day = local_day(statement['occurred_at'])
        due = due_date(statement)
        minimum = minimum_due(statement)
        issuer = statement['merchant_display']
        last = (due or day).toordinal() + GRACE_DAYS
        candidates = [payment for payment in payments if payment['entry_id'] not in used
                      and day <= local_day(payment['occurred_at'])
                      and local_day(payment['occurred_at']).toordinal() <= last
                      and payment['currency'] == statement['currency']
                      and payment['amount_minor'] >= (minimum or 1)]
        # The same card's payment first; otherwise the one payment in the window, if it is the only one.
        same = [payment for payment in candidates
                if same_payee(merchant_key(payment['merchant_display']), merchant_key(issuer))]
        paid = same[0] if same else (candidates[0] if len(candidates) == 1 and len(statements) == 1 else None)
        if paid:
            used.add(paid['entry_id'])
        status = ('paid' if paid else 'no_date' if due is None else 'overdue' if due < today else 'due')
        bills.append({
            'email_id': statement['email_id'], 'issuer': issuer, 'currency': statement['currency'],
            'statement_day': day.isoformat(), 'due_on': due.isoformat() if due else None,
            'total_minor': statement['amount_minor'], 'minimum_minor': minimum,
            'status': status, 'days_left': (due - today).days if due else None,
            'paid_minor': paid['amount_minor'] if paid else None,
            'paid_on': local_day(paid['occurred_at']).isoformat() if paid else None,
            'paid_email_id': paid['email_id'] if paid else None,
        })
    return list(reversed(bills))


def next_due(bills):
    """The unpaid bill due soonest (an overdue one first), or None."""
    open_bills = [bill for bill in bills if bill['status'] in ('due', 'overdue') and bill['due_on']]
    return min(open_bills, key=lambda bill: bill['due_on']) if open_bills else None
