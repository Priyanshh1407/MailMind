"""The Money book: one written decision for every ledger row.

Every total in the Money tab is the sum of the rows the book marks as
counted, and nothing else. Each row gets exactly one status:

- counted: spent money (purchase, subscription charge, debit) or a refund;
- not_counted: with a reason (excluded by you, a duplicate copy, a card
  check that was refunded, a price notice rather than a charge, a bill that
  is due but not yet paid, an investment, a transfer between your accounts);
- needs_check: something is uncertain (an email you sent yourself, a quote
  that does not show the amount, a possible second copy). It stays out of
  every total until you decide.

The rules are deterministic and run over the stored rows on every read, so
your decisions and corrections take effect immediately, and the stored
extraction is never rewritten to make a total come out differently.

Subscriptions are derived from the counted charges (plus price notices for
renewal dates), each with a status (active, cancelled, probably ended,
removed by you) and the proof behind it. Only active ones are in the
monthly total.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from email.utils import parseaddr
from fractions import Fraction
import re

from .email_signals import domain_of
from .email_text import normalize_text
from .risk_analysis import registrable

SPEND_KINDS = ('purchase', 'subscription', 'debit')
DUPLICATE_DAYS = 2           # a second copy of the same payment arrives within this window
CARD_CHECK_MAX_MINOR = 200   # a card check charges at most ₹2 (or 2 units) ...
CARD_CHECK_REFUND_DAYS = 10  # ... and is refunded within this many days
GRACE_DAYS = {'weekly': 3, 'monthly': 7, 'quarterly': 10, 'yearly': 14}

ENTRY_DECISIONS = ('count', 'exclude')
SUBSCRIPTION_DECISIONS = ('active', 'cancelled', 'not_subscription')

# reason code -> (short label, what it means). Shown in the UI as written.
REASONS = {
    'spent': ('Counted as spent', 'Money that left your account: a purchase, a subscription charge or a debit.'),
    'refund': ('Counted as a refund', 'Money returned to you; it is subtracted to give the net amount.'),
    'excluded_by_you': ('Excluded by you', 'You chose not to count this payment.'),
    'duplicate': ('Duplicate copy', 'Another email for the same payment is already counted: same merchant and '
                  f'amount within {DUPLICATE_DAYS} days, and the same order or transaction number, or the same email '
                  'word for word.'),
    'card_check': ('Card check, refunded', 'A small charge to check your card, refunded by the same merchant.'),
    'price_notice': ('Price notice, not a charge', 'The email states a price or a future renewal; it does not say '
                     'money was taken.'),
    'failed': ('Failed or declined payment', 'The email says the payment was declined or failed, so no money moved.'),
    'bill_due': ('Bill due, not paid yet', 'A bill or payment request. It counts once a payment is recorded.'),
    'card_statement': ('Credit-card statement', 'A card statement lists purchases that are counted one by one, so its '
                       'total is not counted again; paying it is a transfer.'),
    'pays_bill': ('Payment of a counted bill', 'This payment settles a bill that is already counted (same amount, same '
                  'payee, within 45 days of the bill), so it is its proof, not a second payment.'),
    'investment': ('Investment', 'Money moved into an investment (for example a mutual fund). It is still yours, '
                   'so it is not spending; the Invested section counts it once, from the fund confirmations.'),
    'transfer': ('Transfer between your accounts', 'Money moved between your own accounts, or a credit-card bill '
                 'payment (the card spending is counted, not the payment of the bill).'),
    'money_in': ('Money received', 'Money paid to you (a transfer from someone, salary, interest). It is listed under '
                 'Money in and never changes your spending.'),
    'also_in_receipt': ('Same payment as a receipt', 'A bank alert for a payment whose receipt is already counted: '
                        'same amount within 2 days, same payee. The receipt is counted; this alert is its proof.'),
    'unverified_sender': ('Sender not verified', 'This email claims to be from a bank but failed the sender checks '
                          '(SPF or DMARC), so it may be fake. It is never counted unless you count it.'),
    'from_you': ('Needs your check: sent by you', 'This email came from your own address (a forward or a note), '
                 'so it may repeat a payment that is already counted.'),
    'unquoted': ('Needs your check: amount not in the quote', 'The quoted text does not show this amount, so it '
                 'cannot be cited.'),
    'possible_duplicate': ('Needs your check: possible duplicate', 'Same merchant and amount as a counted payment '
                           f'within {DUPLICATE_DAYS} days, with nothing that proves it is a copy or a second payment.'),
}
NEEDS_CHECK = ('from_you', 'unquoted', 'possible_duplicate')
# Reasons a "count it" decision may overrule (the kind-based ones are fixed by
# correcting the kind instead).
OVERRULABLE = ('duplicate', 'card_check', 'price_notice', 'also_in_receipt', 'unverified_sender', 'pays_bill',
               'card_statement', *NEEDS_CHECK)
BILL_PAYMENT_DAYS = 45  # a bill is usually paid within this many days of arriving
# A credit-card statement: its purchases are counted one by one.
# A bill that has been paid: the email confirms the payment ("We have
# received your payment of Rs 1,840 towards your bill"). Read from the subject
# and the quoted sentence only, since a new bill often mentions the last
# payment further down.
_BILL_PAID = re.compile(
    r'(?i)\b(?:payment (?:of\b[^\n]{0,40}?)?(?:has been |was |is )?(?:received|successful|successfully (?:made|done|received)|completed|confirmed)|'
    r'(?:received|receipt of) (?:your|the) payment|thank(?:s| you) for (?:your |the )?payment|'
    r'(?:bill|amount|dues?) (?:has been |was |is )?(?:successfully )?paid|paid successfully|successfully paid|you(?: have)? paid)\b')
# "We have received your payment of Rs 6,200 towards your ICICI credit card":
# the card's bill was paid. "towards" is the bill-payment word; a purchase
# reads "spent on your card" or "payment on your card ... at <shop>".
CARD_BILL_PAID = re.compile(r'(?i)\bpayment\b(?:[^.]|\.(?=\d)){0,80}?\btowards\s+your\b(?:[^.]|\.(?=\d)){0,40}?\bcredit\s+card\b')

_CARD_STATEMENT = re.compile(
    r'(?i)\b(?:credit card statement|card statement|statement (?:for|of) your (?:\w+ ){0,3}credit card|'
    r'credit card\b[^\n]{0,160}?\b(?:total|minimum) amount due|(?:total|minimum) amount due\b[^\n]{0,160}?\bcredit card|'
    # A reminder to pay the card's bill is the same bill again, never spending.
    r'(?:pay|clear|settle)\s+your\s+(?:\w+\s+){0,3}credit\s+card\s+(?:bill|dues|outstanding)|'
    r'credit\s+card\s+(?:bill|dues|outstanding)\b[^.\n]{0,60}?\b(?:is\s+)?due\b)')

# A subscription email that states a price or a future charge, without saying
# money was taken: "will automatically renew at ₹1,999/month".
_PRICE_NOTICE = re.compile(
    r'(?i)\b(?:will (?:automatically )?(?:renew|be (?:charged|billed|debited))|standard rate|renews? at|'
    r'after (?:the|your) (?:free )?trial|starting (?:from|on)|from your next (?:billing|renewal))\b')
_FAILED = re.compile(
    r'(?i)\b(?:payment|transaction|charge|debit|autopay|mandate)\b[^.\n]{0,40}?\b(?:was |has been |is |got )?'
    r'(?:declined|failed|unsuccessful|not successful|could not be (?:processed|completed))\b'
    r'|\b(?:declined|failed) (?:payment|transaction)\b')
_INVESTMENT = re.compile(
    r'(?i)\b(?:mutual fund|units? (?:have been |has been |were |are )?allott?ed|systematic investment plan|'
    r'sip (?:instal+ment|purchase|registration)|folio (?:no|number)|nav (?:of|as on)|demat|fixed deposit|'
    r'recurring deposit|shares? (?:bought|purchased|allotted))\b')
_CHARGED = re.compile(r'(?i)\b(?:charged|paid|debited|received|successful|receipt|invoice|amount paid|total paid)\b')
# Legal suffixes only, at the end: words like "India" or "Services" are part of
# real names ("Bank of India", "Amazon Web Services").
_LEGAL = re.compile(
    r'(?i)[,.]?\s+(?:pvt|private|ltd|limited|llc|inc|incorporated|pbc|corp|corporation|gmbh|plc|pty)\.?$')
# "Order ID: 405-1234", "UPI Ref No. 512345678901", "Txn #A1B2C3": the number
# that tells one payment from another.
_REFERENCE = re.compile(
    r'(?i)\b(?:order|txn|transaction|ref(?:erence)?|invoice|receipt|booking|utr|rrn)\s*'
    r'(?:no\.?|number|id|code|#)?\s*[:#.-]?\s*([A-Z0-9][A-Z0-9/-]{3,40})')
# A year or date is not a reference: two different orders both say "2026".
_NOT_REFERENCE = re.compile(r'(?:19|20)\d{2}(?:[-/]\d{1,2}){0,2}')
# Card statement prefixes: "EB *CANVA", "PAYPAL *NETFLIX", "RAZ*SWIGGY".
_DESCRIPTOR = re.compile(r'(?i)^(?:eb|paypal|pp|raz|rzp|razorpay|payu|cashfree|sq|stripe|google|apple\.com/bill)\s*\*\s*')
_SHORT_PREFIX = re.compile(r'(?i)^(?:eb)\s+(?=\S{3,})')


def same_payee(left_key, right_key):
    """A receipt's merchant and an alert's payee name the same business: a
    whole word of at least 4 letters in common, or one key inside the other
    ("youtube" / "youtube premium", "google india digital services" / "google")."""
    if not left_key or not right_key:
        return False
    if left_key in right_key or right_key in left_key:
        return True
    common = set(left_key.split()) & set(right_key.split())
    return any(len(word) >= 4 and word not in _GENERIC_WORDS for word in common)


_GENERIC_WORDS = {'india', 'private', 'limited', 'services', 'payments', 'payment', 'online', 'digital', 'store',
                  'stores', 'technologies', 'retail', 'bank', 'card', 'unknown', 'payee', 'merchant'}


def canonical_merchant(name):
    """'Canva Pty Ltd', 'EB Canva' and 'EB *CANVA' are all 'Canva';
    'Anthropic, PBC' is 'Anthropic'. Display form, first letters kept."""
    text = ' '.join((name or '').split())
    text = _DESCRIPTOR.sub('', text)
    text = _SHORT_PREFIX.sub('', text)
    previous = None
    while previous != text:
        previous = text
        text = _LEGAL.sub('', text).strip(' ,.-')
    if not text:
        text = ' '.join((name or '').split()) or 'Unknown merchant'
    if text.isupper() and len(text) > 3:
        text = text.title()
    return text


def merchant_key(name):
    return re.sub(r'[^a-z0-9]+', ' ', canonical_merchant(name).casefold()).strip()


def add_period(day, period, count=1):
    """The renewal after `day`: calendar months for monthly/quarterly/yearly
    (31 Jan + 1 month = 28 or 29 Feb), 7 days for weekly."""
    if period == 'weekly':
        return day + timedelta(days=7 * count)
    months = {'monthly': 1, 'quarterly': 3, 'yearly': 12}[period] * count
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    last = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)).day
    return date(year, month, min(day.day, last))


def monthly_share(amount_minor, period):
    """The per-month cost in whole paise, rounded half up, with the exact
    arithmetic shown to the user."""
    factor = {'weekly': Fraction(52, 12), 'monthly': Fraction(1), 'quarterly': Fraction(1, 3),
              'yearly': Fraction(1, 12)}[period]
    exact = amount_minor * factor
    return int(exact + Fraction(1, 2)) if exact.denominator != 1 else int(exact)


def _day(timestamp):
    return date.fromisoformat(timestamp[:10])


def _address(sender):
    return (parseaddr(sender or '')[1] or '').casefold()


def amount_in_quote(amount_minor, evidence):
    from .ledger import find_amounts, parse_minor
    if any(amount.minor == amount_minor for amount in find_amounts(evidence or '')):
        return True
    # A labelled amount whose label names the currency ("Amount (INR): 1,842.00",
    # a bank's table): the number follows the label without a symbol.
    for match in re.finditer(r'(?i)\b(?:inr|rs)\b\)?\s*[:=-]?\s*(\d[\d,]*(?:\.\d{1,2})?)\b', evidence or ''):
        if parse_minor(match.group(1)) == amount_minor:
            return True
    return False


def payment_references(text):
    found = {match.group(1).casefold().strip('-/') for match in _REFERENCE.finditer(text or '')}
    return {item for item in found if len(item) >= 4 and any(char.isdigit() for char in item)
            and not _NOT_REFERENCE.fullmatch(item)}


def _same_email(a, b):
    def clean(entry):
        return re.sub(r'\s+', ' ', normalize_text(f"{entry.get('subject') or ''} {entry.get('body') or ''}",
                                                  limit=20000).casefold()).strip()
    return bool(clean(a)) and clean(a) == clean(b)


def copy_of(entry, earlier):
    """True: the same payment (a shared order/transaction number, or the same
    email word for word). False: provably another payment (different
    numbers). None: cannot tell."""
    mine, theirs = payment_references(entry.get('body')), payment_references(earlier.get('body'))
    if mine and theirs:
        return bool(mine & theirs)
    if _same_email(entry, earlier):
        return True
    return None


@dataclass
class Book:
    entries: list = field(default_factory=list)
    subscriptions: list = field(default_factory=list)

    def counted(self, start=None, end=None):
        return [entry for entry in self.entries if entry['status'] == 'counted'
                and (start is None or start <= entry['occurred_at'] < end)]


def _text(entry, body_chars=3000):
    return (f"{entry.get('merchant') or ''}\n{entry.get('subject') or ''}\n{entry.get('evidence') or ''}\n"
            f"{(entry.get('body') or '')[:body_chars]}")


# Words that mean an amount is still to be paid.
_STILL_DUE = re.compile(r'(?i)\b(?:bill amount|amount (?:due|payable)|total due|due (?:date|on|by)|pay (?:by|before|now)|'
                        r'please pay|payable by|minimum due|outstanding)\b')


# "Last payment received: Rs 1,840" on a new bill is history, not this email's news.
_PAST_PAYMENT = re.compile(r'(?i)\b(?:last|previous|earlier|prior) payment\b[^.\n]{0,60}')


def is_card_statement(subject, body):
    """A credit-card statement (its total is never spending)."""
    return bool(_CARD_STATEMENT.search(f"{subject or ''}\n{(body or '')[:3000]}"))


def confirms_payment(entry):
    """True when a "bill" is really the confirmation that a bill was paid:
    the quoted sentence says a payment was received or made (not "last
    payment received", which a new bill mentions), or only the subject says
    so and the quote names no amount still due ("Thanks for your payment,
    here is your new bill" is a new bill). A card statement is never a
    payment."""
    evidence, subject = entry.get('evidence') or '', entry.get('subject') or ''
    if _CARD_STATEMENT.search(_text(entry)):
        return False
    if _BILL_PAID.search(_PAST_PAYMENT.sub(' ', evidence)):
        return True
    return bool(_BILL_PAID.search(_PAST_PAYMENT.sub(' ', subject))) and not _STILL_DUE.search(evidence)


def _decide(entry, decision, account_address):
    """Rules that need only the row itself. Returns (status, reason)."""
    if decision == 'exclude':
        return 'not_counted', 'excluded_by_you'
    if entry.get('sender_verified') == 0 and decision != 'count':
        return 'not_counted', 'unverified_sender'
    kind = entry['kind']
    if not entry.get('user_corrected'):
        # Rows stored before these kinds existed (or misread by a model): the
        # email's own words decide. A kind you corrected is never second-guessed.
        if _FAILED.search(f"{entry.get('subject') or ''}\n{(entry.get('body') or '')[:800]}"):
            return 'not_counted', 'failed'
        if _INVESTMENT.search(_text(entry)):
            return 'not_counted', 'investment'
        from .investment_privacy import sender_kind
        if kind != 'refund' and sender_kind(entry.get('sender')):
            return 'not_counted', 'investment'  # an investing app, fund house or registrar is never spending
    if kind == 'bill' and _CARD_STATEMENT.search(_text(entry)):
        return 'not_counted', 'card_statement'
    # Any other bill with an amount counts as spent when it arrives (the
    # owner's choice, 23 Nov 2026); "Don't count" removes one you will not pay.
    if kind in ('investment', 'transfer'):
        return 'not_counted', kind
    if kind == 'credit':
        return 'not_counted', 'money_in'
    direction = 'refund' if kind == 'refund' else 'spent'
    if decision == 'count' or entry.get('user_corrected'):
        # You checked this row (counted it, or corrected it): no doubt remains.
        return 'counted', direction
    if account_address and _address(entry.get('sender')) == account_address:
        return 'needs_check', 'from_you'
    if not amount_in_quote(entry['amount_minor'], entry.get('evidence')):
        return 'needs_check', 'unquoted'
    if kind == 'subscription' and _PRICE_NOTICE.search(entry.get('evidence') or '') and not _CHARGED.search(
            entry.get('evidence') or ''):
        return 'not_counted', 'price_notice'
    return 'counted', direction


def build_book(rows, *, decisions=None, events=(), account_address=None, today=None, merchant_categories=None,
               payee_rules=()):
    """rows: ledger entries joined with their email's sender, subject and body.
    decisions: {('entry', email_id) | ('subscription', key): decision}.
    events: cancellation notices {email_id, merchant, sender_domain, occurred_at, evidence}."""
    decisions = decisions or {}
    account_address = (account_address or '').casefold() or None
    today = today or date.today()
    entries = []
    for row in sorted(rows, key=lambda item: (item['occurred_at'], item['entry_id'])):
        entry = dict(row)
        if entry['kind'] == 'bill' and not entry.get('user_corrected') and confirms_payment(entry):
            # A confirmation that a bill was paid is the payment, not a second
            # bill, whatever the reader called it: it then pairs with its bill
            # (Payment of a counted bill) instead of looking like a duplicate.
            entry['kind'] = 'purchase'
        if (entry['kind'] in ('purchase', 'bill') and not entry.get('user_corrected')
                and not _CARD_STATEMENT.search(_text(entry))
                and CARD_BILL_PAID.search(re.sub(r'\s+', ' ', _text(entry, 1500)))):
            # Paying a card bill is money moved to the card, never spending
            # (the card's purchases are counted one by one).
            entry['kind'] = 'transfer'
        if (not entry.get('method') and entry['kind'] in ('purchase', 'bill', 'subscription', 'refund')
                and not _CARD_STATEMENT.search(_text(entry))):
            # How it was paid, from the email's own words when no bank alert
            # said ("spent on your credit card", "paid via UPI"): the quote and
            # subject first, then the start of the body (not a footer listing
            # every way a shop accepts payment).
            from .bank_alerts import _method
            entry['method'] = (_method(entry.get('evidence'), entry.get('subject'))
                               or _method(re.sub(r'\s+', ' ', (entry.get('body') or '')[:600])))
        entry['merchant_display'] = canonical_merchant(entry['merchant'])
        if account_address and _address(entry.get('sender')) == account_address:
            from .ledger import merchant_from_sender
            if merchant_key(entry['merchant']) == merchant_key(merchant_from_sender(entry.get('sender'))):
                entry['merchant_display'] = 'Unknown merchant'
        entry['merchant_key'] = merchant_key(entry['merchant_display'])
        if payee_rules:
            # Your rule for this payee: its company name and what kind of
            # money it is, for every past and future payment from it.
            from .payee_rules import apply_rule, rule_for
            rule = rule_for(payee_rules, entry['merchant_key'], entry.get('payee_address'))
            if rule:
                kind = entry['kind']
                apply_rule(entry, rule)
                if kind == 'bill' and _CARD_STATEMENT.search(_text(entry)):
                    # A card statement stays a statement: its own words decide,
                    # whatever the sender's name was taught as (its bill must
                    # still be paid on time).
                    entry['kind'] = 'bill'
                    entry['merchant_display'] = canonical_merchant(entry['merchant'])
                entry['merchant_key'] = merchant_key(entry['merchant_display'])
        entry['decision'] = decisions.get(('entry', entry['email_id']))
        entry['status'], entry['reason'] = _decide(entry, entry['decision'], account_address)
        entry['related_to'] = None
        entries.append(entry)

    # Duplicates, among counted rows and among bills: compare with earlier
    # rows of the same reason, merchant, currency and amount. A shared
    # order/transaction number, or the same email word for word, is a copy;
    # different numbers are two real payments; anything else might be
    # either, so you decide.
    def comparable(entry):
        return entry['status'] == 'counted' or entry['reason'] == 'bill_due'
    for index, entry in enumerate(entries):
        if not comparable(entry) or entry['decision'] == 'count':
            continue
        for earlier in entries[:index]:
            # A bank alert and a receipt are compared by the rule below (one
            # payment seen twice), not as two copies of one email.
            if (comparable(earlier) and earlier['reason'] == entry['reason']
                    and bool(earlier.get('bank')) == bool(entry.get('bank'))
                    and (earlier['kind'] == 'bill') == (entry['kind'] == 'bill')  # a bill and its payment: rule below
                    and earlier['merchant_key'] == entry['merchant_key'] and earlier['currency'] == entry['currency']
                    and earlier['amount_minor'] == entry['amount_minor']
                    and 0 <= (_day(entry['occurred_at']) - _day(earlier['occurred_at'])).days <= DUPLICATE_DAYS):
                same = copy_of(entry, earlier)
                if same is False:
                    continue
                entry['status'], entry['reason'] = ('not_counted', 'duplicate') if same else ('needs_check', 'possible_duplicate')
                entry['related_to'] = earlier['entry_id']
                break

    # A bank alert and a receipt for the same payment: same amount and
    # currency within the duplicate window, and the same payee by name. With
    # exactly one such receipt, the receipt is counted and the alert becomes
    # its proof; with more than one, you decide. Without a name match nothing
    # is merged: a real payment merged away would be worse than one shown twice.
    receipts = [entry for entry in entries if not entry.get('bank') and entry['status'] == 'counted']
    paired = set()
    for alert in entries:
        if not (alert.get('bank') and alert['status'] == 'counted' and alert['decision'] != 'count'
                and not alert['merchant_key'].startswith('unknown')):
            continue
        matches = [receipt for receipt in receipts if receipt['entry_id'] not in paired
                   and receipt['reason'] == alert['reason'] and receipt['currency'] == alert['currency']
                   and receipt['amount_minor'] == alert['amount_minor']
                   and abs((_day(receipt['occurred_at']) - _day(alert['occurred_at'])).days) <= DUPLICATE_DAYS
                   and same_payee(receipt['merchant_key'], alert['merchant_key'])]
        if len(matches) == 1:
            paired.add(matches[0]['entry_id'])
            alert['status'], alert['reason'], alert['related_to'] = 'not_counted', 'also_in_receipt', matches[0]['entry_id']
        elif len(matches) > 1:
            alert['status'], alert['reason'], alert['related_to'] = 'needs_check', 'possible_duplicate', matches[0]['entry_id']

    # A counted bill and the later payment that settles it (a receipt or a
    # bank alert): same currency and amount, the same payee, paid on the
    # bill's day or within 45 days after. The bill stays counted; the payment
    # becomes its proof. Each bill pairs with its nearest payment, once.
    settled = set()
    for bill in sorted((entry for entry in entries if entry['kind'] == 'bill' and entry['status'] == 'counted'),
                       key=lambda entry: entry['occurred_at']):
        payments = [entry for entry in entries if entry['kind'] != 'bill' and entry['status'] == 'counted'
                    and entry['reason'] == 'spent' and entry['entry_id'] not in settled and entry['decision'] != 'count'
                    and entry['currency'] == bill['currency'] and entry['amount_minor'] == bill['amount_minor']
                    and 0 <= (_day(entry['occurred_at']) - _day(bill['occurred_at'])).days <= BILL_PAYMENT_DAYS
                    and same_payee(entry['merchant_key'], bill['merchant_key'])]
        if payments:
            payment = min(payments, key=lambda entry: entry['occurred_at'])
            settled.add(payment['entry_id'])
            payment['status'], payment['reason'], payment['related_to'] = 'not_counted', 'pays_bill', bill['entry_id']

    # Card checks: a tiny charge refunded by the same merchant soon after.
    # A refund carrying the charge's own order number is paired first.
    for charge in entries:
        if not (charge['status'] == 'counted' and charge['reason'] == 'spent'
                and charge['amount_minor'] <= CARD_CHECK_MAX_MINOR and charge['decision'] != 'count'):
            continue
        refunds = [refund for refund in entries
                   if refund['status'] == 'counted' and refund['reason'] == 'refund' and refund['decision'] != 'count'
                   and refund['merchant_key'] == charge['merchant_key'] and refund['currency'] == charge['currency']
                   and refund['amount_minor'] == charge['amount_minor']
                   and 0 <= (_day(refund['occurred_at']) - _day(charge['occurred_at'])).days <= CARD_CHECK_REFUND_DAYS]
        references = payment_references(charge.get('body'))
        refunds.sort(key=lambda refund: not (references & payment_references(refund.get('body'))))
        if refunds:
            refund = refunds[0]
            charge['status'], charge['reason'] = 'not_counted', 'card_check'
            refund['status'], refund['reason'] = 'not_counted', 'card_check'
            charge['related_to'], refund['related_to'] = refund['entry_id'], charge['entry_id']

    from .spending_categories import LABELS, categorise
    for entry in entries:
        entry['reason_label'], entry['reason_text'] = REASONS[entry['reason']]
        entry['category'], entry['category_reason'], entry['category_source'] = categorise(entry, merchant_categories)
        entry['category_label'] = LABELS[entry['category']]
    return Book(entries, detect(entries, decisions=decisions, events=events, today=today))


def _infer_period(charges):
    """A series without a stated period: the last two gaps a month (±5 days)
    or a year (±10 days) apart, at the same price (within 5%)."""
    if len(charges) < 2:
        return None
    days = [_day(item['occurred_at']) for item in charges]
    gaps = [(b - a).days for a, b in zip(days, days[1:])][-2:]
    amounts = [item['amount_minor'] for item in charges[-(len(gaps) + 1):]]
    if max(amounts) * 100 > min(amounts) * 105:
        return None
    if all(25 <= gap <= 35 for gap in gaps):
        return 'monthly'
    if all(355 <= gap <= 375 for gap in gaps):
        return 'yearly'
    return None


def detect(entries, *, decisions=None, events=(), today):
    """Subscriptions from the book's counted charges and price notices."""
    decisions = decisions or {}
    groups = {}
    for entry in entries:
        if entry['kind'] not in SPEND_KINDS:
            continue
        usable = (entry['status'] == 'counted' and entry['reason'] == 'spent') or entry['reason'] == 'price_notice'
        if usable:
            groups.setdefault((entry['merchant_key'], entry['currency']), []).append(entry)
    found = []
    for (key, currency), items in groups.items():
        charges = [item for item in items if item['status'] == 'counted']
        if not charges:
            continue
        stated = [item for item in items if item['kind'] == 'subscription']
        period = next((item['period'] for item in reversed(stated) if item['period']), None)
        basis = 'stated'
        if period is None:
            inferred = _infer_period(charges)
            if inferred:
                period, basis = inferred, 'repeated charges'
            elif stated:
                period = 'monthly'
                basis = 'stated (period assumed monthly)'
            else:
                continue
        latest = charges[-1]
        last_day = _day(latest['occurred_at'])
        stated_renewal = next((date.fromisoformat(item['renews_on']) for item in reversed(stated)
                               if item['renews_on'] and date.fromisoformat(item['renews_on']) > last_day), None)
        expected = stated_renewal or add_period(last_day, period)
        sub_key = f'{key}|{currency}'
        decision = decisions.get(('subscription', sub_key))
        domains = {registrable(domain_of(_address(item.get('sender')))) for item in items if item.get('sender')}
        cancel = None
        for event in events:
            if _day(event['occurred_at']) < last_day:
                continue
            if merchant_key(event['merchant']) == key or (event.get('sender_domain') and
                                                          registrable(event['sender_domain']) in domains):
                if cancel is None or event['occurred_at'] > cancel['occurred_at']:
                    cancel = event
        grace = GRACE_DAYS[period]
        renews_on = expected
        if decision == 'not_subscription':
            status, why = 'removed', 'You said this is not a subscription.'
        elif decision == 'cancelled':
            status, why = 'cancelled', 'You marked it cancelled.'
        elif decision == 'active':
            status, why = 'active', 'You marked it active.'
            while renews_on < today:
                renews_on = add_period(renews_on, period)
        elif cancel is not None:
            status, why = 'cancelled', 'A cancellation email arrived after the last charge.'
        elif expected + timedelta(days=grace) < today:
            status, why = 'ended', (f'No charge seen since {last_day.isoformat()}; the next one was expected on '
                                    f'{expected.isoformat()}.')
        else:
            status, why = 'active', ('Charged on ' + last_day.isoformat() + '; next charge expected on '
                                     + expected.isoformat() + '.')
        monthly = monthly_share(latest['amount_minor'], period)
        found.append({
            'key': sub_key, 'merchant': latest['merchant_display'], 'currency': currency, 'period': period,
            'amount_minor': latest['amount_minor'], 'monthly_minor': monthly,
            'counted_monthly_minor': monthly if status == 'active' else 0,
            'last_charged_at': latest['occurred_at'], 'renews_on': renews_on.isoformat(),
            'charges': len(charges), 'category': category_of(latest['merchant_display']),
            'spending_category': latest['category_label'],
            'email_id': latest['email_id'], 'evidence': latest.get('evidence') or '', 'basis': basis,
            'status': status, 'status_reason': why, 'decision': decision,
            'cancel_email_id': cancel['email_id'] if cancel and status == 'cancelled' and not decision else None,
            'cancel_evidence': cancel['evidence'] if cancel and status == 'cancelled' and not decision else None,
            'history': [{'entry_id': item['entry_id'], 'email_id': item['email_id'],
                         'occurred_at': item['occurred_at'], 'amount_minor': item['amount_minor']}
                        for item in charges[-12:]],
        })
    order = {'active': 0, 'ended': 1, 'cancelled': 2, 'removed': 3}
    return sorted(found, key=lambda item: (order[item['status']], item['renews_on'], item['merchant']))


CATEGORIES = {
    'streaming': ('netflix', 'prime video', 'amazon prime', 'hotstar', 'disney', 'sonyliv', 'zee5', 'jiocinema',
                  'spotify', 'youtube premium', 'apple music', 'gaana', 'jiosaavn', 'apple tv'),
    'food delivery': ('swiggy one', 'zomato gold', 'swiggy', 'zomato'),
    'cloud storage': ('google one', 'icloud', 'dropbox', 'onedrive', 'microsoft 365'),
    'shopping': ('amazon prime', 'flipkart plus', 'myntra insider'),
    'ai assistants': ('openai', 'chatgpt', 'anthropic', 'claude', 'perplexity', 'gemini advanced', 'google one ai'),
}


def category_of(merchant):
    key = merchant_key(merchant)
    for category, names in CATEGORIES.items():
        if any(name in key for name in names):
            return category
    return None


def insights(subscriptions):
    """Overlaps among active subscriptions only ("two AI assistants")."""
    by_category = {}
    for item in subscriptions:
        if item['status'] == 'active' and item['category']:
            by_category.setdefault((item['category'], item['currency']), []).append(item)
    return [{'kind': 'overlap', 'category': category, 'currency': currency,
             'merchants': [item['merchant'] for item in items],
             'monthly_minor': sum(item['monthly_minor'] for item in items)}
            for (category, currency), items in sorted(by_category.items()) if len(items) >= 2]


def month_calculation(entries, currency):
    """The working behind a month's totals, for one currency: what was added,
    what was left out and why. Every number is a sum of listed rows."""
    rows = [entry for entry in entries if entry['currency'] == currency]
    spent = [entry for entry in rows if entry['status'] == 'counted' and entry['reason'] == 'spent']
    refunds = [entry for entry in rows if entry['status'] == 'counted' and entry['reason'] == 'refund']
    left_out = {}
    for entry in rows:
        if entry['status'] != 'counted':
            bucket = left_out.setdefault(entry['reason'], {'reason': entry['reason'], 'label': entry['reason_label'],
                                                           'explanation': entry['reason_text'], 'count': 0,
                                                           'amount_minor': 0, 'needs_check': entry['status'] == 'needs_check'})
            bucket['count'] += 1
            bucket['amount_minor'] += entry['amount_minor']
    order = list(REASONS)
    return {
        'currency': currency,
        'spent': {'count': len(spent), 'amount_minor': sum(entry['amount_minor'] for entry in spent)},
        'refunds': {'count': len(refunds), 'amount_minor': sum(entry['amount_minor'] for entry in refunds)},
        'not_counted': sorted(left_out.values(), key=lambda item: order.index(item['reason'])),
    }
