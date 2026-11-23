"""Bank transaction alerts from any Indian bank, read on this computer.

One reader for every bank instead of one parser per layout. A bank alert,
whatever its wording, states the same few facts: an amount, which way the
money moved, the account or card, who was paid (or who paid), the method,
the date and a reference. Each fact is found by words banks share ("debited",
"credited", "account ending", "Info:", "UPI reference no.", a "Merchant
Name" label ...), and every one of them must be quoted from the email.
Anything that cannot be proved is reported missing, never guessed.

Three gates come first (`alert_gate`):
1. the sender is a bank: a domain on the list below, or any `.bank.in`
   domain (only banks regulated by the RBI can register one);
2. the email did not fail sender authentication (SPF or DMARC). A failed one
   is still read, so it can be shown, but it is never counted;
3. it states a money movement (an amount next to "debited", "spent",
   "credited", "declined" ...), not an offer, a statement or a newsletter.

Layouts handled: sentences ("Rs.1630.00 is debited from your account ending
1234 towards VPA x@y (NAME) on 19-10-26."), inline labels ("From Merchant:
X Date Time: Y"), label/value lines ("Amount: Rs. 1,200.00") and label and
value on separate lines (an HTML card turned into text).
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from email.utils import parseaddr
import re

from .email_signals import domain_of
from .email_text import normalize_text

# --- 1. Is the sender a bank? ---------------------------------------------------------

BANKS = (
    ('HDFC Bank', ('hdfcbank.net', 'hdfcbank.com', 'hdfcbank.bank.in')),
    ('ICICI Bank', ('icicibank.com', 'icici.bank.in', 'icicibank.bank.in')),
    ('Axis Bank', ('axisbank.com', 'axisbank.co.in', 'axis.bank.in')),
    ('State Bank of India', ('sbi.co.in', 'onlinesbi.com', 'sbi.bank.in')),
    ('SBI Card', ('sbicard.com',)),
    ('Kotak Mahindra Bank', ('kotak.com', 'kotak.bank.in', 'kotakbank.com')),
    ('YES BANK', ('yesbank.in', 'yes.bank.in')),
    ('IndusInd Bank', ('indusind.com', 'indusind.bank.in')),
    ('IDFC FIRST Bank', ('idfcfirstbank.com', 'idfcfirst.bank.in')),
    ('Punjab National Bank', ('pnb.co.in', 'pnbindia.in', 'pnb.bank.in')),
    ('Bank of Baroda', ('bankofbaroda.com', 'bankofbaroda.co.in', 'bankofbaroda.in', 'bankofbaroda.bank.in')),
    ('Canara Bank', ('canarabank.com', 'canarabank.in', 'canarabank.bank.in')),
    ('Union Bank of India', ('unionbankofindia.co.in', 'unionbankofindia.bank.in')),
    ('Bank of India', ('bankofindia.co.in', 'boi.bank.in')),
    ('Indian Bank', ('indianbank.in', 'indianbank.bank.in')),
    ('Central Bank of India', ('centralbankofindia.co.in', 'centralbank.bank.in')),
    ('Federal Bank', ('federalbank.co.in', 'federal.bank.in')),
    ('AU Small Finance Bank', ('aubank.in', 'au.bank.in')),
    ('RBL Bank', ('rblbank.com', 'rbl.bank.in')),
    ('IDBI Bank', ('idbibank.in', 'idbibank.com', 'idbi.bank.in')),
    ('Bandhan Bank', ('bandhanbank.com', 'bandhan.bank.in')),
    ('Standard Chartered', ('sc.com',)),
    ('HSBC', ('hsbc.co.in',)),
)


def bank_of(sender):
    """The bank that sent this email, or None. Matched on the address's
    domain only (the display name is free text anyone can write)."""
    domain = domain_of(parseaddr(sender or '')[1]) or ''
    for name, domains in BANKS:
        if any(domain == item or domain.endswith('.' + item) for item in domains):
            return name
    if domain.endswith('.bank.in'):
        label = domain[:-len('.bank.in')].rsplit('.', 1)[-1]
        return f'{label.upper() if len(label) <= 4 else label.capitalize()} Bank'
    return None


def auth_failed(auth):
    """True when the saved SPF or DMARC verdict is a failure. A missing
    verdict (mail saved before signals existed) is not a failure."""
    auth = auth or {}
    return 'fail' in (auth.get('spf'), auth.get('dmarc'))


# --- 2. Text ----------------------------------------------------------------------------

_FOOTER = re.compile(r'(?i)^(?:if you did not authori[sz]e|if not done by you|in case you have not done|'
                     r'if you have not done|warm regards|regards,?$|always open to help|this is a system[- ]generated|'
                     r'please do not reply|for any (?:queries|assistance)|to report (?:an )?unauthori[sz]ed)')
_ABBREVIATION = {'no', 'rs', 'mr', 'ms', 'mrs', 'dr', 'ref', 'txn', 'a/c', 'ac', 'inr', 'id', 'st', 'vs', 'approx'}


def clean_text(subject, body):
    """The email's text up to its footer ("If you did not authorize ...",
    "Warm regards"), so helpline numbers and links are never read."""
    lines = normalize_text(body or '', limit=20000).split('\n')
    kept = []
    for line in lines:
        if _FOOTER.match(line.strip()):
            break
        kept.append(line)
    return '\n'.join(kept).strip()


def sentences(text):
    """Lines, each cut into sentences at '. ' before a capital letter, except
    after abbreviations ("A/c no. XX12", "Rs. 500")."""
    found = []
    for line in text.split('\n'):
        start = 0
        for match in re.finditer(r'[.!?]\s+(?=[A-Z(])', line):
            word = re.findall(r'[\w/]+$', line[start:match.start()])
            if word and word[0].casefold() in _ABBREVIATION:
                continue
            found.append(line[start:match.start() + 1].strip())
            start = match.end()
        if line[start:].strip():
            found.append(line[start:].strip())
    return found


# --- 3. Labels ----------------------------------------------------------------------------

# Label text (lower case, punctuation folded) -> the fact it names.
LABELS = {
    'transaction amount': 'amount', 'amount': 'amount', 'amount inr': 'amount', 'amount rs': 'amount',
    'amount debited': 'amount_out', 'debited amount': 'amount_out', 'amount credited': 'amount_in',
    'credited amount': 'amount_in', 'amount received': 'amount_in', 'txn amount': 'amount',
    'merchant name': 'payee', 'merchant': 'payee', 'from merchant': 'payee', 'terminal owner name': 'payee',
    'beneficiary': 'payee', 'beneficiary name': 'payee', 'payee': 'payee', 'payee name': 'payee', 'paid to': 'payee',
    'sender': 'payee', 'sent by': 'payee', 'sender name': 'payee', 'remitter': 'payee', 'remitter name': 'payee',
    'transaction info': 'info', 'info': 'info', 'narration': 'info', 'remarks': 'info', 'description': 'info',
    'account number': 'account', 'account no': 'account', 'a c no': 'account', 'account': 'account',
    'credited to your a c': 'account', 'debited from your a c': 'account', 'your a c': 'account',
    'card no': 'account', 'card number': 'account', 'last 4 digit of card': 'account', 'last 4 digits of card': 'account',
    'axis bank credit card no': 'account', 'axis bank debit card no': 'account', 'credit card no': 'account',
    'debit card no': 'account',
    'date time': 'date', 'date and time': 'date', 'date': 'date', 'transaction date': 'date', 'txn date': 'date',
    'value date': 'date', 'paid on': 'date',
    'upi reference number': 'reference', 'upi reference number rrn': 'reference', 'upi reference no': 'reference',
    'upi ref no': 'reference', 'transaction number': 'reference', 'transaction id': 'reference', 'utr no': 'reference',
    'utr number': 'reference', 'utr': 'reference', 'rrn': 'reference', 'reference number': 'reference',
    'reference no': 'reference', 'imps reference no': 'reference', 'authorization code': 'reference',
    'approval code': 'reference',
    'transaction status': 'status', 'status': 'status', 'transaction type': 'type', 'channel': 'channel',
    'upi id': 'vpa', 'vpa': 'vpa',
}
_LABEL_KEYS = sorted(LABELS, key=len, reverse=True)
_INLINE_LABEL = re.compile(r'(?i)(?<![\w/])(' + '|'.join(
    re.escape(key).replace(r'\ ', r'[\s/&().-]*') for key in _LABEL_KEYS) + r')[\s).]*[:\-]\s+')


def _label_key(text):
    return re.sub(r'[^a-z0-9]+', ' ', text.casefold()).strip()


def read_labels(text):
    """{fact: (value, label line)} from "Label: value" (several on one line
    allowed) and from a label alone on its line with its value on the next."""
    found = {}
    lines = [line.strip() for line in text.split('\n')]

    def keep(fact, value, source):
        if fact in ('info', 'payee'):
            value = re.split(r'\.\s+(?=[A-Z])', value, maxsplit=1)[0]  # a narration ends with its sentence
        value = value.strip(' .:-')
        if value and fact not in found:
            found[fact] = (value, source)

    for index, line in enumerate(lines):
        if not line:
            continue
        key = _label_key(line)
        if key in LABELS and index + 1 < len(lines) and lines[index + 1] and _label_key(lines[index + 1]) not in LABELS:
            keep(LABELS[key], lines[index + 1], f'{line} {lines[index + 1]}')
            continue
        matches = list(_INLINE_LABEL.finditer(line))
        for position, match in enumerate(matches):
            fact = LABELS.get(_label_key(match.group(1)))
            if fact is None:
                continue
            end = matches[position + 1].start() if position + 1 < len(matches) else len(line)
            keep(fact, line[match.end():end], line)
    return found


# --- 4. Facts -------------------------------------------------------------------------------

_OUT = (r'debited|deducted|spent|withdrawn|has been used for a transaction|used for a transaction|'
        r'you made a transaction|made (?:a|an) (?:\w+ ){0,2}payment|have made (?:a|an) (?:\w+ ){0,2}payment|'
        r'amount debited|paid to|purchase')
_IN = (r'credited|received a upi credit|received money|have received payment|received payment|refund(?:ed)?|'
       r'reversal|reversed|amount received')
_DECLINED = r'declined|failed|unsuccessful|could not be processed|was not successful|not been processed'
_VERB = re.compile(rf'(?i)\b(?:(?P<declined>{_DECLINED})|(?P<inward>{_IN})|(?P<outward>{_OUT}))\b')
_REVERSAL = re.compile(r'(?i)\b(?:refund(?:ed)?|reversal|reversed|credit refund)\b|'
                       r'against your (?:recent )?(?:debit|credit) card transaction')
_NOT_THE_AMOUNT = re.compile(r'(?i)\b(?:available|avl\.?|balance|bal|limit|outstanding|minimum|min\.?|due|'
                             r'up to|upto|worth|above|reward|cashback|offer)\b')
_OFFER = re.compile(r'(?i)\b(?:pre-?approved|apply now|eligible|offer|upgrade|earn|reward points?|loan of up to|'
                    r'limit enhancement|get up to|instant disbursal)\b')
_METHODS = (
    ('atm', re.compile(r'(?i)\batm\b|\bcash (?:wdl|withdrawal)\b')),
    ('upi', re.compile(r'(?i)\bupi\b|\bvpa\b')),
    ('card', re.compile(r'(?i)\b(?:credit|debit|rupay|prepaid|forex) card\b|\bcard (?:ending|no|number|xx)|\bpos\b')),
    ('nach', re.compile(r'(?i)\bnach\b|\becs\b|\be-?mandate\b|\bstanding instruction\b|\bauto-?debit\b')),
    ('neft', re.compile(r'(?i)\bneft\b')),
    ('imps', re.compile(r'(?i)\bimps\b')),
    ('rtgs', re.compile(r'(?i)\brtgs\b')),
    ('cheque', re.compile(r'(?i)\bcheque\b|\bchq\b')),
    ('netbanking', re.compile(r'(?i)\bnet ?banking\b|\bonline banking\b|\bfund transfer\b|\binternet banking\b')),
)
METHOD_WORDS = {'atm': 'ATM', 'upi': 'UPI', 'card': 'Card', 'nach': 'Auto-debit', 'neft': 'NEFT', 'imps': 'IMPS',
                'rtgs': 'RTGS', 'cheque': 'Cheque', 'netbanking': 'Net banking'}
_MASKED = r'[xX*•]{1,16}\d{2,6}'
# "ending 1234" first; then a masked token near "account"/"card" ("Account XX214"),
# never one inside a payment address ("********01-1@nyes").
_ENDING = re.compile(r'(?i)\bending(?:\s+(?:in|with))?\s*[:\-]?\s*(?:[xX*•]*)(\d{3,6})\b(?![\w@-])')
_ACCOUNT = re.compile(rf'(?i)\b(?:a/c|acct|account|card)\b(?:[^.\n]|\.(?=\s*[xX*•])){{0,40}}?(?<![\w*•])({_MASKED})\b(?![\w@-]|\.\w)')
_VPA = re.compile(r'(?<![\w.*-])([\w.*\-]{1,64}@[a-zA-Z][\w.\-]{1,40})')
_REFERENCE = re.compile(
    r'(?i)\b(?:upi\s+(?:transaction\s+)?ref(?:erence)?\.?\s*(?:no\.?|number)?(?:\s*\(rrn\))?|utr\s*(?:no\.?|number)?|'
    r'\brrn|transaction\s+(?:id|number)|(?:imps\s+)?reference\s+(?:no\.?|number)|authori[sz]ation\s+code|'
    r'approval\s+code|sihub\s+id|mandate\s+(?:id|ref(?:erence)?))\s*(?:is)?\s*[:\-]?\s*([A-Z0-9]{5,24})\b')
_MONTHS = 'jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec'
_DATE = re.compile(
    rf'(?i)\b(\d{{1,2}})[-/](\d{{1,2}})[-/](\d{{2}}|\d{{4}})\b'
    rf'|\b(\d{{1,2}})[-\s]({_MONTHS})[a-z]*[-,\s]+(\d{{2}}|\d{{4}})\b'
    rf'|\b({_MONTHS})[a-z]*\s+(\d{{1,2}}),?\s+(\d{{4}})\b')
_PAYEE_STOP = r'(?=\s+(?:on|through|via|using|from your|has been|have been|is|was|against|dated|at \d|with)\b|[.,;]\s|[.;]?$|\s*\()'
_PAYEE_CUES = (
    re.compile(rf'(?i)\bto payee\s+(.+?){_PAYEE_STOP}'),
    re.compile(rf'(?i)\btowards\s+(?!vpa\b|your\b|nach\b)(.+?){_PAYEE_STOP}'),
    re.compile(rf'(?i)\b(?:spent|used|transaction|payment|purchase)\b[^.\n]{{0,60}}?\bat\s+(?!\d)(.+?){_PAYEE_STOP}'),
    re.compile(rf'(?i)\bat\s+(?![\d]|your\b)([A-Z][\w.&\'-]*(?:\s+[\w.&\'-]+){{0,5}}?){_PAYEE_STOP}'),
    re.compile(rf'(?i)\b(?:refund|reversal|credit)\b[^\n]{{0,100}}?\bfrom\s+(?!your\b|vpa\b)(.+?){_PAYEE_STOP}'),
    re.compile(rf'(?i)\b(?:upi (?:txn|payment|transfer)|payment|transfer)\s+to\s+(?!your\b|vpa\b|the\b)(.+?){_PAYEE_STOP}'),
)
_HONORIFIC = re.compile(r'(?i)^(?:mr|mrs|ms|miss|dr|shri|smt)\.?\s+')


@dataclass
class AlertReading:
    bank: str
    sender_verified: bool
    direction: str | None = None          # out | in | declined
    amount_minor: int | None = None
    currency: str | None = None
    amount_text: str | None = None        # the amount as written in the email
    method: str | None = None
    payee: str | None = None
    payee_address: str | None = None      # the payment address as the bank wrote it (often masked)
    account: str | None = None            # last digits only
    reference: str | None = None
    day: date | None = None
    day_from_email: bool = False
    quote: str = ''                       # the sentence or label lines the amount came from
    refund: bool = False
    card_bill_payment: bool = False
    missing: list = field(default_factory=list)

    @property
    def complete(self):
        return not self.missing


def _amount_in(fragment, currency_hint=None):
    """(minor, currency, text) when exactly one amount is in the fragment.
    A bare number is read only when a label names the currency."""
    from .ledger import find_amounts, parse_minor
    found = find_amounts(fragment)
    values = {(item.minor, item.currency) for item in found}
    if len(values) == 1:
        item = found[0]
        return item.minor, item.currency, item.text
    if not found and currency_hint:
        match = re.fullmatch(r'\s*([\d,]+(?:\.\d{1,2})?)\s*', fragment)
        minor = parse_minor(match.group(1)) if match else None
        if minor:
            return minor, currency_hint, match.group(1)
    return None


def _eligible_amounts(sentence):
    """Amounts in a sentence that are not a balance, limit, minimum due or
    offer ("Available Credit Limit ... INR 47,651.00" is never the payment)."""
    from .ledger import find_amounts
    kept = []
    for item in find_amounts(sentence):
        before = sentence[max(0, item.start - 45):item.start]
        if _NOT_THE_AMOUNT.search(before):
            continue
        kept.append(item)
    return kept


def _direction(text):
    """The first money word decides (out, in or declined); a decline or a
    reversal anywhere overrides it."""
    first = None
    declined = reversal = False
    for match in _VERB.finditer(text):
        kind = 'declined' if match.group('declined') else 'in' if match.group('inward') else 'out'
        if kind == 'declined':
            declined = True
        first = first or kind
    if declined:
        return 'declined'
    if _REVERSAL.search(text):
        reversal = True
    return 'in' if reversal else first


def _method(*texts):
    joined = ' '.join(text for text in texts if text)
    for name, pattern in _METHODS:
        if pattern.search(joined):
            return name
    return None


def _account(*texts):
    for text in texts:
        if not text:
            continue
        match = _ENDING.search(text) or _ACCOUNT.search(text)
        if match:
            return re.sub(r'\D', '', match.group(1)) or None
    return None


def _reference(*texts):
    for text in texts:
        if not text:
            continue
        match = _REFERENCE.search(text)
        if match and re.search(r'\d', match.group(1)):
            return match.group(1)
    return None


def _day(text, received):
    """The first date in the text that lies within 60 days before arrival
    (or a day after it, for time zones). Day first, as Indian banks write."""
    if not text:
        return None
    for match in _DATE.finditer(text):
        groups = match.groups()
        try:
            if groups[0]:
                day, month, year = int(groups[0]), int(groups[1]), int(groups[2])
            elif groups[3]:
                day, month, year = int(groups[3]), _month(groups[4]), int(groups[5])
            else:
                day, month, year = int(groups[7]), _month(groups[6]), int(groups[8])
            year += 2000 if year < 100 else 0
            value = date(year, month, day)
        except ValueError:
            continue
        if received - timedelta(days=60) <= value <= received + timedelta(days=1):
            return value
    return None


def _month(name):
    return ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec').index(name[:3].casefold()) + 1


def _clean_payee(value):
    value = re.sub(r'\s*\([^()]*@[^()]*\)\s*$', '', value or '').strip(' .,:;-')
    value = _HONORIFIC.sub('', value)
    # "towards UPI payment to X": the words before the name are not the name.
    value = re.sub(r'(?i)^(?:(?:upi|neft|imps|rtgs)\s+)?(?:payment|transfer|txn)\s+to\s+', '', value)
    value = re.sub(r'\s+', ' ', value)
    return value[:80] or None


def _info_parts(value):
    """An 'Info:' narration such as UPI/630791234567/rent@ybl/NAME,
    NEFT-REF-NAME or a plain merchant name: (method, reference, vpa, payee)."""
    value = value.strip()
    parts = [part.strip() for part in re.split(r'/', value) if part.strip()]
    if len(parts) == 1 and re.match(r'(?i)^(?:neft|imps|rtgs|upi)-', value):
        parts = [part.strip() for part in value.split('-') if part.strip()]
    if len(parts) == 1:
        return None, None, None, _clean_payee(value)
    method = parts[0].casefold() if parts[0].casefold() in ('upi', 'neft', 'imps', 'rtgs', 'atm', 'pos') else None
    rest = parts[1:] if method else parts
    reference = vpa = None
    names = []
    for part in rest:
        if '@' in part:
            vpa = part
        elif reference is None and re.fullmatch(r'[A-Z0-9]{8,24}', part) and re.search(r'\d{4}', part):
            reference = part
        elif re.fullmatch(r'(?i)p2[mpa]|dr|cr|\d{1,6}', part):
            continue
        else:
            names.append(part)
    return method, reference, vpa, _clean_payee(names[-1]) if names else None


def _payee(sentence, labels):
    """Who was paid (or who paid): the name a bank puts after a payment
    address, a label, an 'Info:' narration, or a phrase such as 'towards X',
    'at X', 'to payee X', 'from X' (refunds)."""
    vpa_named = re.search(r'([\w.*\-]{1,64}@[a-zA-Z][\w.\-]{1,40})\s*\(([^()@]{2,80})\)', sentence)
    if vpa_named:
        return _clean_payee(vpa_named.group(2)), vpa_named.group(1)
    named_vpa = re.search(r'(?i)\bto\s+([A-Z][^()@]{1,60}?)\s*\(\s*([\w.*\-]{1,64}@[a-zA-Z][\w.\-]{1,40})\s*\)', sentence)
    if named_vpa:
        return _clean_payee(named_vpa.group(1)), named_vpa.group(2)
    vpa = labels.get('vpa', (None,))[0]
    if 'payee' in labels:
        value = labels['payee'][0]
        inside = _VPA.search(value)
        return _clean_payee(value), vpa or (inside.group(1) if inside else None)
    info = re.search(r'(?i)\binfo\s*:\s*(.+?)(?:\.\s+(?=[A-Z])|\.?$)', sentence)
    info_value = info.group(1) if info else labels.get('info', (None,))[0]
    if info_value:
        _, _, info_vpa, name = _info_parts(info_value)
        if name:
            return name, vpa or info_vpa
    for cue in _PAYEE_CUES:
        match = cue.search(sentence)
        if match:
            name = _clean_payee(match.group(1))
            if name and not re.match(r'(?i)^(?:vpa|your|the|a|an)\b', name):
                return name, vpa
    return None, vpa


def alert_gate(sender, subject, body, auth=None):
    """(bank, reason): reason is None for a bank alert, else why it is not one
    ('not_a_bank', 'no_money_movement', 'offer')."""
    bank = bank_of(sender)
    if bank is None:
        return None, 'not_a_bank'
    text = clean_text(subject, body)
    for sentence in sentences(text):
        if _VERB.search(sentence) and _eligible_amounts(sentence):
            if _OFFER.search(sentence):
                continue
            return bank, None
    labels = read_labels(text)
    if any(fact in labels for fact in ('amount', 'amount_out', 'amount_in')) and (
            _VERB.search(text) or 'payee' in labels or 'status' in labels or 'type' in labels):
        return bank, None
    return bank, 'offer' if _OFFER.search(text) else 'no_money_movement'


def read_alert(sender, subject, body, received, auth=None):
    """Every fact the alert proves, or None when it is not a bank alert.
    `received` is the arrival date; a missing date in the email falls back
    to it and the reading says so."""
    bank, reason = alert_gate(sender, subject, body, auth)
    if reason is not None:
        return None
    reading = AlertReading(bank=bank, sender_verified=not auth_failed(auth))
    text = clean_text(subject, body)
    labels = read_labels(text)
    found = None
    for sentence in sentences(text):
        if not _VERB.search(sentence) or _OFFER.search(sentence):
            continue
        amounts = _eligible_amounts(sentence)
        if amounts:
            found = (sentence, amounts)
            break
    if found:
        sentence, amounts = found
        if len({(item.minor, item.currency) for item in amounts}) > 1:
            reading.missing.append('amount')  # two different payments in one sentence: never pick one
        else:
            reading.amount_minor, reading.currency, reading.amount_text = amounts[0].minor, amounts[0].currency, amounts[0].text
        reading.direction = _direction(sentence) or _direction(subject or '')
        reading.quote = sentence
    else:
        for fact in ('amount_out', 'amount_in', 'amount'):
            if fact in labels:
                value, source = labels[fact]
                hint = 'INR' if re.search(r'(?i)\b(?:inr|rs)\b', source.split(value)[0]) else None
                parsed = _amount_in(value, hint)
                if parsed:
                    reading.amount_minor, reading.currency, reading.amount_text = parsed
                    reading.quote = source
                    reading.direction = {'amount_out': 'out', 'amount_in': 'in'}.get(fact)
                break
        status = labels.get('status', ('',))[0].casefold()
        kind = labels.get('type', ('',))[0].casefold()
        if status:
            if re.search(r'revers|refund', status):
                reading.direction = 'in'
            elif re.search(r'declin|fail', status):
                reading.direction = 'declined'
            elif not re.search(r'success|approved|completed|processed', status):
                reading.missing.append('direction')  # a status this reader does not know: never assume a spend
        if reading.direction is None:
            reading.direction = _direction(text) or _direction(subject or '')
        if reading.direction is None and (re.search(r'purchase|pos|ecom|withdraw', kind) or (
                'payee' in labels and _method(text) == 'card')):
            reading.direction = 'out'  # a card alert card with a merchant and no other word is a purchase
        sentence = text
    if reading.amount_minor is None and 'amount' not in reading.missing:
        reading.missing.append('amount')
    if reading.direction is None:
        reading.missing.append('direction')
    context = found[0] if found else text
    label_text = ' '.join(f'{fact} {value}' for fact, (value, _) in labels.items() if fact in ('channel', 'type', 'info'))
    reading.method = _method(context, label_text) or _method(text, subject)
    labelled = re.sub(r'\D', '', labels.get('account', ('',))[0])
    reading.account = (labelled[-6:] if 2 <= len(labelled) else None) or _account(context, text)
    reading.reference = (_reference(context) or _reference(labels.get('reference', ('', ''))[1])
                         or _reference(text))
    if reading.reference is None:
        info = re.search(r'(?i)\binfo\s*:\s*(.+?)(?:\.\s+(?=[A-Z])|\.?$)', context, re.M) or (
            re.search(r'(.+)', labels['info'][0]) if 'info' in labels else None)
        if info:
            if reading.method != 'atm':  # an ATM's terminal code is not a transaction reference
                reading.reference = _info_parts(info.group(1))[1]
    if reading.method == 'atm':
        reading.payee, reading.payee_address = None, None
    else:
        reading.payee, reading.payee_address = _payee(context, labels)
        if reading.payee is None and context is not text:
            reading.payee, reading.payee_address = _payee(text, labels)
    received_day = received.date() if isinstance(received, datetime) else received
    reading.day = _day(context, received_day) or _day(labels.get('date', ('',))[0], received_day)
    if reading.day is None and context is not text:
        reading.day = _day(text, received_day)
    reading.day_from_email = reading.day is not None
    reading.refund = reading.direction == 'in' and bool(_REVERSAL.search(f'{context} {subject or ""}'))
    reading.card_bill_payment = reading.direction == 'in' and bool(re.search(
        r'(?i)\b(?:payment|paid)\b[^.\n]{0,80}\b(?:on|towards|for) your\b[^.\n]{0,40}\bcredit card\b', context))
    return reading
