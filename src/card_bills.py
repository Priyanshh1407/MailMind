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
from .plan_ahead import _DATE, _MONTH, _parse_date

GRACE_DAYS = 5  # a payment a few days after the due date still settles that bill

# "Payment Due Date: 2 December 2026", "due on ...", "pay by ...", and a
# reminder's "Pay your credit card bill of Rs 6,000 by 2 December".
_DUE_CUE = (r'(?i)\b(?:payment\s+due\s+date|due\s+date|pay(?:ment)?\s+by|due\s+on|payable\s+by|'
            r'(?:pay|bill)\b[^.\n]{0,60}?\bby)\s*[:\-]?\s*(?:on\s*)?')
_DUE = re.compile(_DUE_CUE + '(' + _DATE + ')')
# The same cue with a day and month but no year ("by 2 December").
_DUE_NO_YEAR = re.compile(_DUE_CUE + r'(\d{1,2})(?:st|nd|rd|th)?\s+(' + _MONTH + r')\b(?![\s\-/.,]*\d)')
# A card's bank, named in the statement or payment email (the sender's display
# name is free text, and a forwarded or test email has someone else's). The
# longer names first, so "Bank of India" is not read inside "Union Bank of India".
_ISSUERS = (
    ('SBI Card', r'sbi\s*card|state bank of india'), ('HDFC Bank', r'hdfc'), ('ICICI Bank', r'icici'),
    ('Axis Bank', r'axis(?:\s+bank)?'), ('Kotak Mahindra Bank', r'kotak'), ('IndusInd Bank', r'indusind'),
    ('IDFC FIRST Bank', r'idfc'), ('YES BANK', r'yes\s+bank'), ('RBL Bank', r'rbl'), ('IDBI Bank', r'idbi'),
    ('Federal Bank', r'federal\s+bank'), ('AU Small Finance Bank', r'au\s+(?:small\s+finance\s+)?bank'),
    ('Standard Chartered', r'standard\s+chartered'), ('HSBC', r'hsbc'), ('American Express', r'american\s+express|amex'),
    ('Union Bank of India', r'union\s+bank'), ('Central Bank of India', r'central\s+bank\s+of\s+india'),
    ('Punjab National Bank', r'punjab\s+national|pnb'), ('Bank of Baroda', r'bank\s+of\s+baroda|bob\s+card'),
    ('Canara Bank', r'canara'), ('Indian Bank', r'indian\s+bank'), ('Bank of India', r'bank\s+of\s+india'),
    ('OneCard', r'onecard'),
)
_ISSUER_PATTERNS = [(name, re.compile(rf'(?i)(?<![\w-])(?:{words})(?![\w-])')) for name, words in _ISSUERS]


def issuer(entry):
    """The card's bank: from the sender's address when it is a bank, else the
    first bank the subject (then the email's start) names, else the merchant."""
    from .bank_alerts import bank_of
    named = bank_of(entry.get('sender'))
    if named:
        return named
    for text in (entry.get('subject') or '', re.sub(r'\s+', ' ', (entry.get('body') or '')[:1500])):
        found = [(match.start(), -len(match.group(0)), name) for name, pattern in _ISSUER_PATTERNS
                 for match in [pattern.search(text)] if match]
        if found:
            return min(found)[2]
    # The sender's name only when it is a bank's or a card's (a person's name,
    # or a test sender's, is not the card).
    named = entry.get('merchant_display') or entry.get('merchant') or ''
    return named if re.search(r'(?i)\b(?:bank|card)\b', named) else 'Credit card'


_MINIMUM = re.compile(r'(?i)\bmin(?:imum)?\.?\s+(?:amount\s+)?(?:due|payable)\b')


def _text(entry):
    return re.sub(r'\s+', ' ', f"{entry.get('subject') or ''}\n{(entry.get('body') or '')[:6000]}")


def _nearest_year(day, month, received):
    """A yearless "2 December" is the one nearest the day the email arrived:
    a reminder sent on 4 Dec about "2 December" means this year's, not next
    year's. Without the email's day, no date is given."""
    if received is None:
        return None
    found = [_parse_date(f'{day} {month} {year}') for year in (received.year - 1, received.year, received.year + 1)]
    found = [value for value in found if value]
    return min(found, key=lambda value: abs((value - received).days)) if found else None


def due_date(entry, received=None):
    """The statement's payment due date, or None when it states none."""
    text = _text(entry)
    match = _DUE.search(text)
    if not match:
        yearless = _DUE_NO_YEAR.search(text)
        return _nearest_year(yearless.group(1), yearless.group(2), received) if yearless else None
    return _parse_date(match.group(1)) if match else None


def minimum_due(entry):
    """The minimum amount due, in paise, or None when the statement states none."""
    text = _text(entry)
    for amount in find_amounts(text):
        if _MINIMUM.search(text[max(0, amount.start - 30):amount.start]):
            return amount.minor
    return None


def _sender_address(entry):
    from email.utils import parseaddr
    return parseaddr(entry.get('sender') or '')[1].strip().casefold()


def can_settle(payment, statement):
    """May this payment email mark the statement's bill paid? Marking a bill
    paid stops its reminders, so a forged "payment received" must never do it.
    The sender must not have failed the bank's checks, and must be a bank's own
    address, or the statement's own organisation (its registrable domain). On a
    public mail service (Gmail, Outlook...) anyone can have an address, so there
    only the very address that sent the statement counts."""
    from .bank_alerts import bank_of
    from .email_signals import domain_of
    from .risk_analysis import FREEMAIL, registrable
    if payment.get('sender_verified') == 0 or payment.get('reason') == 'unverified_sender':
        return False
    if bank_of(payment.get('sender')):
        return True
    paid_from, billed_from = _sender_address(payment), _sender_address(statement)
    domain, statement_domain = domain_of(paid_from), domain_of(billed_from)
    if not domain or not statement_domain:
        return False
    if domain in FREEMAIL or statement_domain in FREEMAIL:
        return paid_from == billed_from
    return registrable(domain) == registrable(statement_domain)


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
        due = due_date(statement, day)
        minimum = minimum_due(statement)
        card = issuer(statement)
        last = (due or day).toordinal() + GRACE_DAYS
        candidates = [payment for payment in payments if payment['entry_id'] not in used
                      and can_settle(payment, statement)
                      and day <= local_day(payment['occurred_at'])
                      and local_day(payment['occurred_at']).toordinal() <= last
                      and payment['currency'] == statement['currency']
                      and payment['amount_minor'] >= (minimum or 1)]
        # The same card's payment first; otherwise the one payment in the window, if it is the only one.
        same = [payment for payment in candidates
                if same_payee(merchant_key(issuer(payment)), merchant_key(card))]
        paid = same[0] if same else (candidates[0] if len(candidates) == 1 and len(statements) == 1 else None)
        if paid:
            used.add(paid['entry_id'])
        status = ('paid' if paid else 'no_date' if due is None else 'overdue' if due < today else 'due')
        bills.append({
            'email_id': statement['email_id'], 'issuer': card, 'currency': statement['currency'],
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
