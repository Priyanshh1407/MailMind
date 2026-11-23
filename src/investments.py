"""Investments: SIP and mutual-fund purchases, read exactly from the
confirmations your distributor and the fund registrars send.

One monthly SIP is described by several emails:

- the distributor's transaction confirmation (NJ "SIP Transaction
  Confirmation"): one table with every installment processed that day, each
  with its own transaction ID, folio and amount, and a printed total;
- the registrar's confirmation per installment (CAMS or KFintech, on behalf
  of the fund house): the same money, often net of stamp duty (a few paise
  less than the installment), and sometimes with no amount at all;
- the distributor's debit intimation: a notice *before* the debit ("will be
  debited on <date>"). A schedule, not a payment.

Counting each email would triple the total. Instead every email is parsed
into installments and reconciled: a registrar confirmation that matches a
distributor line (same folio, trade date within 3 days, amount within Rs 1)
becomes a second proof of that line, never a second installment. A month
is dated by the trade date written in the email, not when it was saved.

Every platform is covered through the fund houses: whichever app or
distributor placed the order (Groww, Zerodha Coin, Kuvera, a bank, an
exchange...), the units are allotted by the fund house, whose registrar
(CAMS, KFintech) or the fund house itself confirms them by email. Those
confirmations are read for the amount, the units and the NAV, and counted
only when units x NAV equals the amount (within rounding and stamp duty).
Platform order emails ("SIP order placed") are orders, not allotments, and
are never counted. A distributor's own table is read by an adapter (NJ is
the first) and must add up to its printed total. A confirmation no reader
understands is listed for your check, never guessed.

Parsing is deterministic and local; nothing here calls a provider. A table
whose rows do not add up to its own printed total is not used, and an email
that failed sender authentication is never counted: both wait for your
check. Read on every request from the saved mail, so nothing is stored.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from email.utils import parseaddr
import re

from decimal import Decimal

from .investment_privacy import INVESTMENT_SENDERS, investment_record, sender_kind

# Distributor adapters: (name, domains, confirmation subject, debit-notice subject).
DISTRIBUTOR_ADAPTERS = (
    ('NJ', ('njindiaonline.com', 'njindiaonline.in'), r'(?i)SIP Transaction Confirmation', r'(?i)SIP Debit Intimation'),
)
DISTRIBUTOR_DOMAINS = tuple(domain for _name, domains, _c, _s in DISTRIBUTOR_ADAPTERS for domain in domains)
# Fund houses and their registrars confirm every allotment, whatever the platform.
REGISTRAR_DOMAINS = INVESTMENT_SENDERS['a mutual fund registrar'] + INVESTMENT_SENDERS['a fund house']
ALL_DOMAINS = tuple(domain for domains in INVESTMENT_SENDERS.values() for domain in domains)
MATCH_DAYS = 3
MATCH_TOLERANCE_MINOR = 100  # stamp duty is 0.005%: a few paise off the installment
MONTHS = {name: index for index, name in enumerate(
    ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), start=1)}

_SPACE = re.compile(r'\s+')
_NUMBER = r'\d[\d,]*(?:\.\d{1,4})?'
_DATE = r'(\d{1,2})[-/ ](\d{1,2}|[A-Za-z]{3})[-/ ](\d{4})'
# One distributor row: Sr, NJ transaction ID, [submission date], trade date,
# bank, scheme, mode, folio, exchange order ID, amount "(A)", [brokerage], total.
_NJ_ROW = re.compile(
    r'(?:^|\s)(\d{1,2}) (\d{8,12}) (?:(\d{2}/\d{2}/\d{4}) )?(\d{2}/\d{2}/\d{4}) (.+?-X\d{3,6}) (.+?) (?:Physical|Demat) '
    r'([\d/]{4,20}) (\d{6,14}) (' + _NUMBER + r')\(A\) (?:(\d+\.\d+) )?(' + _NUMBER + r')(?=\s|$)')
_NJ_TOTAL = re.compile(r'\bTotal (' + _NUMBER + r')(?: (' + _NUMBER + r'))?(?: (' + _NUMBER + r'))?\b')
_NJ_SCHEDULE_ROW = re.compile(
    r'(?:^|\s)(\d{1,2}) ([A-Za-z][A-Za-z0-9 .&()\'-]{3,80}?) (' + _NUMBER + r') (' + _NUMBER + r') (' + _NUMBER + r')'
    r'(?= \d{1,2} [A-Za-z]| Total Debit Amount)')
_NJ_SCHEDULE_TOTAL = re.compile(r'Total Debit Amount (' + _NUMBER + r')')
_NJ_DEBIT_DATE = re.compile(r'will be debited from your bank account on ' + _DATE)
_CONFIRMED = re.compile(r'(?i)\b(?:has been processed|have been processed|processed successfully|been successfully processed|'
                        r'units have been allotted|have allotted|units have been allocated|processed purchase transaction)\b')
_FOLIO = re.compile(r'(?i)\bfolio(?: no\.?(?:/dp id)?| number)?\s*[:.]?\s*(\d[\d/]{3,20})')
_TRADE_DATE = re.compile(r'(?i)(?:transaction date|value date|nav date:?|nav of [\d.,]+ on|trade date)\s*' + _DATE)
_RUPEE = r'(?:Rs\.?|INR|₹)'
# Specific layouts first, then the common labelled forms.
_AMOUNTS = (
    re.compile(r'(?i)SIP Amount \(₹\)\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\bnet value of Rs\.?\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\bfor Rs\.?\s*(' + _NUMBER + r')(?= has been processed| at NAV)'),
    re.compile(r'(?i)\bPurchase request in .{3,120}? for Rs\.?\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\b(?:gross |net |purchase |investment |transaction |instal+ment |sip |subscription )?amount'
               r'\s*(?:\(' + _RUPEE + r'\))?\s*(?:[:=-]|is)?\s*' + _RUPEE + r'\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\b(?:gross |net |purchase |investment |transaction |instal+ment |sip )?amount\s*\(' + _RUPEE +
               r'\)\s*[:=-]?\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)' + _RUPEE + r'\s*(' + _NUMBER + r')\s+(?:has been|was|have been) (?:invested|processed|received)'),
)
# Units and NAV are always written with decimals (units 3 or 4, NAV 2 to 4).
# The labelled form first ("Units (Nos.) allotted 10.000"): in that layout the
# number just before the label is the NAV, never the units.
_UNITS = (re.compile(r'(?i)\bunits?\s*(?:\(nos\.?\))?\s*(?:allotted|allocated|credited)\s*[:=-]?\s*(\d[\d,]*\.\d{3,4})'),
          re.compile(r'(?i)(\d[\d,]*\.\d{3,4})\s*units\b(?!\s*\(nos)'))
_NAV = re.compile(r'(?i)\bnav\b(?:\s*\(₹ per unit\))?(?:\s*(?:of|is|@|:|=))?\s*(?:Rs\.?\s*|₹\s*)?(\d[\d,]*\.\d{2,4})')
# A notice to every investor in a scheme (dividend declaration, addendum).
_PUBLIC_NOTICE = re.compile(r'(?i)\b(?:notice is hereby given|idcw declaration|dividend declaration|addendum|'
                            r'record date|scheme information document)\b')
# A platform's order email: an order, not an allotment (the fund house confirms later).
_ORDER = re.compile(r'(?i)\b(?:order (?:has been |was )?(?:placed|received|submitted|executed|successful)|'
                    r'(?:sip|purchase|buy) (?:order|instal+ment) (?:has been |was |is )?(?:placed|successful|received|'
                    r'scheduled)|order id)\b')
_SCHEME = (
    re.compile(r'(?i)Scheme(?: name| – Plan Details| - Plan Details)\s+(.{4,90}?)\s+(?:Transaction date|NAV Date|SIP Amount)'),
    re.compile(r'(?i)purchase request in (.{4,90}?) for Rs'),
    re.compile(r'(?i)\bin ?(Tata .{4,80}?)(?: Please| Click|$)'),
)


def _minor(text):
    whole, _, fraction = text.replace(',', '').partition('.')
    return int(whole) * 100 + int((fraction + '00')[:2])


def _day(day, month, year):
    month = MONTHS.get(month[:3].casefold()) if not month.isdigit() else int(month)
    try:
        return date(int(year), month, int(day))
    except (TypeError, ValueError):
        return None


def _domain(sender):
    return (parseaddr(sender or '')[1].rpartition('@')[2] or '').casefold()


def _from(domain, allowed):
    return any(domain == item or domain.endswith('.' + item) for item in allowed)


_HOUSES = {'hdfc': 'HDFC', 'icici': 'ICICI', 'sbi': 'SBI', 'uti': 'UTI', 'dsp': 'DSP', 'ppfas': 'PPFAS', 'parag': 'PPFAS', 'lic': 'LIC',
           'idfc': 'IDFC', 'whiteoak': 'WhiteOak', 'axis': 'Axis', 'tata': 'Tata', 'hsbc': 'HSBC', 'jm': 'JM'}


def fund_name(text):
    """'Alpha Bluechip Fund - Gr-Growth' and 'ALPHA BLUECHIP FUND - GROWTH
    (REGULAR PLAN)' are one fund house: its first word names it."""
    words = re.sub(r'[^a-z0-9 ]+', ' ', (text or '').casefold()).split()
    return (_HOUSES.get(words[0]) or words[0].capitalize()) if words else 'Unknown fund'


def folio_key(folio):
    return (folio or '').split('/')[0].lstrip('0')


@dataclass
class Installment:
    email_id: str
    fund: str
    scheme: str
    folio: str
    trade_date: date
    amount_minor: int | None
    source: str              # 'distributor' or 'registrar'
    evidence: str
    reference: str | None = None
    proofs: list = field(default_factory=list)
    fingerprint: str = ''  # the email's text, normalised: identical copies share it
    check: str | None = None  # how the amount was verified: 'printed total', 'units x NAV'
    units: str | None = None
    nav: str | None = None


@dataclass
class Parsed:
    installments: list = field(default_factory=list)
    schedules: list = field(default_factory=list)
    problems: list = field(default_factory=list)   # [(email_id, subject, why)]
    unrecognised: list = field(default_factory=list)  # [(email_id, subject, description)]
    orders: int = 0


def parse_distributor(email_id, text):
    rows = list(_NJ_ROW.finditer(text))
    if not rows:
        return [], 'No installment rows could be read from this confirmation.'
    total = _NJ_TOTAL.search(text, rows[-1].end())
    printed = _minor(total.group(total.lastindex)) if total else None
    found = [Installment(email_id, fund_name(row.group(6)), row.group(6).strip(), row.group(7),
                         datetime.strptime(row.group(4), '%d/%m/%Y').date(), _minor(row.group(11)), 'distributor',
                         _SPACE.sub(' ', row.group(0)).strip()[:200], reference=row.group(2), check='printed total')
             for row in rows]
    if printed is None or sum(item.amount_minor for item in found) != printed:
        return [], (f'The {len(found)} rows add up to Rs {sum(item.amount_minor for item in found) / 100:,.2f}, '
                    f'but the email prints {"no total" if printed is None else f"Rs {printed / 100:,.2f}"}.')
    return found, None


def parse_schedule(email_id, text):
    rows = list(_NJ_SCHEDULE_ROW.finditer(text))
    total = _NJ_SCHEDULE_TOTAL.search(text)
    when = _NJ_DEBIT_DATE.search(text)
    if not rows or not total or not when:
        return None
    lines = [(fund_name(row.group(2)), _minor(row.group(5))) for row in rows]
    printed = _minor(total.group(1))
    if sum(amount for _fund, amount in lines) != printed:
        return None
    return {'email_id': email_id, 'debit_on': _day(*when.groups()), 'amount_minor': printed, 'installments': len(lines),
            'funds': sorted({fund for fund, _amount in lines}), 'evidence': f'Total Debit Amount {total.group(1)}'}


def _fingerprint(text):
    import hashlib
    return hashlib.sha256(_SPACE.sub(' ', text).strip().casefold().encode('utf-8')).hexdigest()


def parse_registrar(email_id, subject, text):
    if not _CONFIRMED.search(text):
        return None, None
    folio = _FOLIO.search(subject) or _FOLIO.search(text)
    when = _TRADE_DATE.search(text)
    if not folio or not when:
        return None, 'The folio or the trade date could not be read.'
    amount = next((match for match in (pattern.search(text) for pattern in _AMOUNTS) if match), None)
    scheme = next((match.group(1) for match in (pattern.search(text) for pattern in _SCHEME) if match), subject)
    units = next((match.group(1) for match in (pattern.search(text) for pattern in _UNITS) if match), None)
    nav = _NAV.search(text)
    nav = nav.group(1) if nav else None
    evidence = amount.group(0) if amount else when.group(0)
    item = Installment(email_id, fund_name(scheme), scheme.strip()[:90], folio.group(1), _day(*when.groups()),
                       _minor(amount.group(1)) if amount else None, 'registrar', _SPACE.sub(' ', evidence)[:200],
                       fingerprint=_fingerprint(text), units=units, nav=nav)
    if item.amount_minor is not None and units and nav:
        if not units_match(item.amount_minor, units, nav):
            return None, (f'The amount (Rs {item.amount_minor / 100:,.2f}) does not equal units x NAV '
                          f'({units} x {nav}), so it is not counted.')
        item.check = 'units x NAV'
    return item, None


# --- any investing app or fund house: one generic reader ---------------------------------
# Every app confirms a purchase with the same facts: the fund, the amount, the
# units allotted, the NAV and the date. Each is found by words apps share, and
# the installment is counted only when units x NAV equals the amount.
_APP_DONE = re.compile(r'(?i)\b(?:units? (?:have been |has been |were |are )?(?:allott?ed|allocated|credited)|'
                       r'(?:have |has )?(?:been )?allott?ed\b|allotment (?:confirmation|date)|has been processed|'
                       r'processed successfully|(?:was|is|were) successful|sip successful|is complete|invested in)')
_REDEMPTION = re.compile(r'(?i)\b(?:redemption|redeemed|withdrawal|switch(?:ed)? out|sell order|sold)\b')
_APP_AMOUNTS = (
    re.compile(r'(?i)\b(?:amount(?: invested| paid)?|investment amount|sip amount|purchase amount)\s*(?:\(' + _RUPEE + r'\))?'
               r'\s*[:=-]\s*' + _RUPEE + r'?\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\b(?:instal+ment|investment|purchase|sip)\s+of\s+' + _RUPEE + r'\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\bfor your purchase of\s+' + _RUPEE + r'\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)' + _RUPEE + r'\s*(' + _NUMBER + r')\s+invested\b'),
)
_APP_UNITS = (re.compile(r'(?i)\bunits?(?: allotted| allocated| credited)?\s*[:=-]\s*(\d[\d,]*\.\d{3,4})'),
              re.compile(r'(?i)\ballott?ed\s+(\d[\d,]*\.\d{3,4})\s+units\b'),
              *_UNITS)
_APP_FUND = (
    re.compile(r'(?im)^\s*(?:fund|scheme)(?: name)?\s*[:-]\s*([^\n|]{4,100}?)\s*$'),
    re.compile(r'(?i)\b(?:in|for|units of)\s+([A-Z][^\n.|:]{3,100}?\b(?:Fund|Growth|Plan|ETF|IDCW)\b'
               r'(?:\s*-\s*(?:Direct|Regular)(?:\s+Plan)?(?:\s*-\s*(?:Growth|IDCW))?)?)'),
)
_APP_DATE = re.compile(r'(?i)\b(?:allotment date|nav date|transaction date|trade date|value date|date|as on|on)\s*[:|]?\s*'
                       + _DATE)


def parse_app(email_id, subject, text, source):
    """A purchase confirmation from any investing app or fund house, or
    None. Returns (installment, problem): counted when units x NAV equals
    the amount ('units x NAV'); with an amount but no units and NAV it is
    listed, not added; a mismatch is a problem, never counted. Orders,
    redemptions and newsletters are not purchases."""
    if _REDEMPTION.search(text) or not _APP_DONE.search(text):
        return None, None
    amount = next((match for match in (pattern.search(text) for pattern in _APP_AMOUNTS) if match), None)
    fund = next((match.group(1) for match in (pattern.search(text) for pattern in _APP_FUND) if match), None)
    when = _APP_DATE.search(text)
    if not amount or not fund or not when:
        return None, None
    try:
        trade_date = _day(*when.groups())
    except (ValueError, KeyError):
        return None, None
    units = next((match.group(1) for match in (pattern.search(text) for pattern in _APP_UNITS) if match), None)
    nav = _NAV.search(text)
    nav = nav.group(1) if nav else None
    folio = _FOLIO.search(text)
    item = Installment(email_id, fund_name(fund), fund.strip()[:90], folio.group(1) if folio else '', trade_date,
                       _minor(amount.group(1)), source, _SPACE.sub(' ', amount.group(0))[:200],
                       fingerprint=_fingerprint(text), units=units, nav=nav)
    if units and nav:
        if not units_match(item.amount_minor, units, nav):
            return None, (f'The amount (Rs {item.amount_minor / 100:,.2f}) does not equal units x NAV '
                          f'({units} x {nav}), so it is not counted.')
        item.check = 'units x NAV'
    return item, None


def units_match(amount_minor, units, nav):
    """Units x NAV equals the amount, allowing for units rounded to three
    decimals (half a thousandth of a unit times the NAV), stamp duty and the
    gross/net difference (0.02% of the amount) and paise rounding."""
    units, nav = Decimal(units.replace(',', '')), Decimal(nav.replace(',', ''))
    amount = Decimal(amount_minor) / 100
    return abs(units * nav - amount) <= nav * Decimal('0.0005') + amount * Decimal('0.0002') + Decimal('0.05')


def _adapter(domain):
    return next((adapter for adapter in DISTRIBUTOR_ADAPTERS if _from(domain, adapter[1])), None)


def _body_lines(subject, body):
    """The subject and body with their lines kept (labels such as 'Fund:'
    sit at the start of a line), whitespace inside lines folded."""
    lines = [_SPACE.sub(' ', line).strip() for line in f'{subject or ""}\n{body or ""}'.split('\n')]
    return '\n'.join(line for line in lines if line)


def parse_mail(rows):
    """rows: saved emails (email_id, sender, subject, body, auth_spf,
    auth_dmarc). Returns everything readable, plus what could not be used."""
    parsed = Parsed()
    for row in rows:
        domain = _domain(row['sender'])
        if not _from(domain, ALL_DOMAINS):
            continue
        subject = row['subject'] or ''
        text = _SPACE.sub(' ', f"{subject} {row['body'] or ''}")
        record = investment_record(row['sender'], subject, row['body'])
        if 'fail' in (row.get('auth_spf'), row.get('auth_dmarc')):
            if record or _CONFIRMED.search(text):
                parsed.problems.append((row['email_id'], subject, 'This email failed sender authentication, so it may '
                                        'not really come from ' + domain + '.'))
            continue
        adapter = _adapter(domain)
        if adapter and re.match(adapter[2], subject):
            found, why = parse_distributor(row['email_id'], text)
            parsed.installments += found
            if why:
                parsed.problems.append((row['email_id'], subject, why))
            continue
        if adapter and re.match(adapter[3], subject):
            schedule = parse_schedule(row['email_id'], text)
            if schedule:
                parsed.schedules.append(schedule)
            continue
        if _from(domain, REGISTRAR_DOMAINS):
            item, why = parse_registrar(row['email_id'], subject, text)
            if item:
                parsed.installments.append(item)
                continue
            if why and not why.startswith('The folio or the trade date'):
                parsed.problems.append((row['email_id'], subject, why))
                continue
        # Any app or fund house, in any layout: the generic reader.
        source = 'registrar' if _from(domain, REGISTRAR_DOMAINS) else 'platform'
        item, problem = parse_app(row['email_id'], subject, _body_lines(subject, row['body']), source)
        if item:
            parsed.installments.append(item)
            continue
        if problem:
            parsed.problems.append((row['email_id'], subject, problem))
            continue
        if _from(domain, REGISTRAR_DOMAINS) and why:
            parsed.problems.append((row['email_id'], subject, why))
            continue
        if not record or 'statement' in record or 'debit notice' in record:
            continue  # marketing, a statement or a notice: nothing to count
        if _PUBLIC_NOTICE.search(text) and not _CONFIRMED.search(text):
            continue  # a notice to every investor in a scheme, not your transaction
        if _ORDER.search(text) and not _CONFIRMED.search(text):
            parsed.orders += 1  # an order; the fund house's confirmation is what counts
            continue
        parsed.unrecognised.append((row['email_id'], subject, record))
    return parsed


def reconcile(parsed):
    """One list of installments. Distributor lines first (a line whose
    transaction ID was already seen is the same confirmation saved twice).
    Each registrar confirmation then either proves a distributor line (same
    folio, trade date within 3 days, amount within Rs 1, a line not yet
    proved by another registrar email), or is a word-for-word copy of an
    email already used (a proof, not an installment), or stands on its own
    as an installment: two different emails are never merged into one."""
    unique, references, used = [], set(), {}
    for item in sorted((i for i in parsed.installments if i.source == 'distributor'),
                       key=lambda line: (line.trade_date, line.email_id, line.reference or '')):
        if item.reference in references:
            continue
        references.add(item.reference)
        item.proofs = [{'email_id': item.email_id, 'source': 'distributor', 'evidence': item.evidence}]
        unique.append(item)
    for item in sorted((i for i in parsed.installments if i.source == 'registrar'),
                       key=lambda line: (line.trade_date, line.email_id)):
        proof = {'email_id': item.email_id, 'source': 'registrar', 'evidence': item.evidence}
        target = next((line for line in unique if line.source == 'distributor'
                       and folio_key(line.folio) == folio_key(item.folio)
                       and abs((line.trade_date - item.trade_date).days) <= MATCH_DAYS
                       and (item.amount_minor is None
                            or abs(line.amount_minor - item.amount_minor) <= MATCH_TOLERANCE_MINOR)
                       and not any(existing['source'] == 'registrar' for existing in line.proofs)), None)
        if item.fingerprint in used and (target is None or item.amount_minor is not None):
            # A word-for-word copy of an email already used. (Without an amount,
            # two identical emails may be two installments: each takes its own
            # distributor line while one is free.)
            copy_of = used[item.fingerprint]
            if all(existing['email_id'] != item.email_id for existing in copy_of.proofs):
                copy_of.proofs.append(proof)
            continue
        if target is not None:
            target.proofs.append(proof)
            used[item.fingerprint] = target
            continue
        item.proofs = [proof]
        unique.append(item)
        used[item.fingerprint] = item
    # An app's confirmation (no folio, often) proves a line already found for
    # the same fund house, trade date within 3 days and amount within Rs 1;
    # otherwise it is its own installment. A copy of a used email is a proof.
    for item in sorted((i for i in parsed.installments if i.source == 'platform'),
                       key=lambda line: (line.trade_date, line.email_id)):
        proof = {'email_id': item.email_id, 'source': 'platform', 'evidence': item.evidence}
        if item.fingerprint in used:
            if all(existing['email_id'] != item.email_id for existing in used[item.fingerprint].proofs):
                used[item.fingerprint].proofs.append(proof)
            continue
        target = next((line for line in unique if line.fund == item.fund
                       and abs((line.trade_date - item.trade_date).days) <= MATCH_DAYS
                       and line.amount_minor is not None and item.amount_minor is not None
                       and abs(line.amount_minor - item.amount_minor) <= MATCH_TOLERANCE_MINOR
                       and not any(existing['source'] == 'platform' for existing in line.proofs)), None)
        if target is not None:
            target.proofs.append(proof)
            if target.check is None and item.check is not None:
                target.check, target.units, target.nav = item.check, item.units, item.nav
            used[item.fingerprint] = target
            continue
        item.proofs = [proof]
        unique.append(item)
        used[item.fingerprint] = item
    return sorted(unique, key=lambda line: (line.trade_date, line.fund, line.amount_minor or 0))


def usual_plan(installments):
    """The most recent month confirmed by the distributor: how many
    installments, and in which funds. Used only to say a month is
    incomplete, never to add an amount."""
    months = {}
    for item in installments:
        if item.source == 'distributor':
            months.setdefault(item.trade_date.strftime('%Y-%m'), []).append(item)
    if not months:
        return None
    latest = months[max(months)]
    return {'month': max(months), 'installments': len(latest), 'funds': sorted({item.fund for item in latest}),
            'amount_minor': sum(item.amount_minor for item in latest)}


def _by_folio(items):
    found = {}
    for item in items:
        key = (item.fund, folio_key(item.folio), item.scheme)
        count, amount = found.get(key, (0, 0))
        found[key] = (count + 1, amount + item.amount_minor)
    return found


def month_view(installments, schedules, problems, month, today, unrecognised=(), orders=0):
    """The month's invested total, with every installment and its proofs."""
    rows = [item for item in installments if item.trade_date.strftime('%Y-%m') == month]
    plan = usual_plan(installments)
    found_funds = {item.fund for item in rows}
    incomplete = None
    if rows and plan and len(rows) < plan['installments']:
        incomplete = {'found': len(rows), 'usual': plan['installments'], 'usual_month': plan['month'],
                      'missing_funds': [fund for fund in plan['funds'] if fund not in found_funds]}
    def proved(item):
        # A distributor line is proved by its table's printed total; a fund
        # house's confirmation on its own, by units x NAV.
        return item.check is not None or any(proof['source'] == 'distributor' for proof in item.proofs)
    counted = [item for item in rows if item.amount_minor is not None and proved(item)]
    unverified = [item for item in rows if item.amount_minor is not None and not proved(item)]
    unstated = [item for item in rows if item.amount_minor is None]
    funds = {}
    for item in counted:
        bucket = funds.setdefault(item.fund, {'fund': item.fund, 'count': 0, 'amount_minor': 0})
        bucket['count'] += 1
        bucket['amount_minor'] += item.amount_minor
    upcoming = sorted((item for item in schedules if item['debit_on'] and item['debit_on'] >= today),
                      key=lambda item: item['debit_on'])
    latest_schedule = max(schedules, key=lambda item: item['debit_on'] or date.min, default=None)
    return {
        'month': month,
        'invested_minor': sum(item.amount_minor for item in counted),
        'count': len(counted),
        'unstated': len(unstated),
        'funds': sorted(funds.values(), key=lambda item: (-item['amount_minor'], item['fund'])),
        'unstated_emails': sum(len(item.proofs) for item in unstated),
        'unverified': len(unverified),
        'by_folio': sorted(({'fund': fund, 'folio': folio, 'scheme': scheme, 'count': count, 'amount_minor': amount}
                            for (fund, folio, scheme), (count, amount) in _by_folio(counted).items()),
                           key=lambda item: (-item['amount_minor'], item['fund'], item['folio'])),
        'installments': [{
            'fund': item.fund, 'scheme': item.scheme, 'folio': item.folio, 'trade_date': item.trade_date.isoformat(),
            'amount_minor': item.amount_minor, 'source': item.source, 'reference': item.reference,
            'proofs': item.proofs, 'counted': item in counted,
            'check': item.check or ('printed total' if any(p['source'] == 'distributor' for p in item.proofs) else None),
            'units': item.units, 'nav': item.nav,
        } for item in rows],
        'schedule': ({'debit_on': latest_schedule['debit_on'].isoformat(), 'amount_minor': latest_schedule['amount_minor'],
                      'installments': latest_schedule['installments'], 'funds': latest_schedule['funds'],
                      'email_id': latest_schedule['email_id'], 'evidence': latest_schedule['evidence'],
                      'upcoming': bool(upcoming)} if latest_schedule else None),
        'problems': [{'email_id': email_id, 'subject': subject[:120], 'why': why} for email_id, subject, why in problems],
        'unrecognised': [{'email_id': email_id, 'subject': subject[:120], 'description': description}
                         for email_id, subject, description in unrecognised][:20],
        'orders': orders,
        'incomplete': incomplete,
        'plan': plan,
        'net_of_stamp_duty': any(item.source == 'registrar' and item.amount_minor is not None for item in rows),
    }


def load_investments(conn, account_id):
    """Every saved email from investment senders (any category, Spam
    included: only exact layouts and verified amounts are counted)."""
    clauses = ' OR '.join(['e.sender LIKE ?'] * len(ALL_DOMAINS))
    rows = [dict(row) for row in conn.execute(
        f"""SELECT e.email_id, e.sender, e.subject, substr(e.body,1,30000) AS body, s.auth_spf, s.auth_dmarc
            FROM email_logs e LEFT JOIN email_signals s ON s.account_id=e.account_id AND s.email_id=e.email_id
            WHERE e.account_id=? AND ({clauses})""",
        (account_id, *[f'%{domain}%' for domain in ALL_DOMAINS]))]
    parsed = parse_mail(rows)
    return reconcile(parsed), parsed.schedules, parsed.problems, parsed.unrecognised, parsed.orders
