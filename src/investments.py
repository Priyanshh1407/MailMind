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

Parsing is deterministic and local; nothing here calls a provider. A table
whose rows do not add up to its own printed total is not used, and an email
that failed sender authentication is never counted: both wait for your
check. Read on every request from the saved mail, so nothing is stored.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from email.utils import parseaddr
import re

DISTRIBUTOR_DOMAINS = ('njindiaonline.com', 'njindiaonline.in')
REGISTRAR_DOMAINS = ('camsonline.com', 'kfintech.com')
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
_AMOUNTS = (
    re.compile(r'(?i)SIP Amount \(₹\)\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\bnet value of Rs\.?\s*(' + _NUMBER + ')'),
    re.compile(r'(?i)\bfor Rs\.?\s*(' + _NUMBER + r')(?= has been processed| at NAV)'),
    re.compile(r'(?i)\bPurchase request in .{3,120}? for Rs\.?\s*(' + _NUMBER + ')'),
)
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


_HOUSES = {'hdfc': 'HDFC', 'icici': 'ICICI', 'sbi': 'SBI', 'uti': 'UTI', 'dsp': 'DSP', 'ppfas': 'PPFAS', 'lic': 'LIC',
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


@dataclass
class Parsed:
    installments: list = field(default_factory=list)
    schedules: list = field(default_factory=list)
    problems: list = field(default_factory=list)   # [(email_id, subject, why)]


def parse_distributor(email_id, text):
    rows = list(_NJ_ROW.finditer(text))
    if not rows:
        return [], 'No installment rows could be read from this confirmation.'
    total = _NJ_TOTAL.search(text, rows[-1].end())
    printed = _minor(total.group(total.lastindex)) if total else None
    found = [Installment(email_id, fund_name(row.group(6)), row.group(6).strip(), row.group(7),
                         datetime.strptime(row.group(4), '%d/%m/%Y').date(), _minor(row.group(11)), 'distributor',
                         _SPACE.sub(' ', row.group(0)).strip()[:200], reference=row.group(2)) for row in rows]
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
    evidence = amount.group(0) if amount else when.group(0)
    return Installment(email_id, fund_name(scheme), scheme.strip()[:90], folio.group(1), _day(*when.groups()),
                       _minor(amount.group(1)) if amount else None, 'registrar', _SPACE.sub(' ', evidence)[:200],
                       fingerprint=_fingerprint(text)), None


def parse_mail(rows):
    """rows: saved emails (email_id, sender, subject, body, auth_spf,
    auth_dmarc). Returns everything readable, plus what could not be used."""
    parsed = Parsed()
    for row in rows:
        domain = _domain(row['sender'])
        distributor, registrar = _from(domain, DISTRIBUTOR_DOMAINS), _from(domain, REGISTRAR_DOMAINS)
        if not (distributor or registrar):
            continue
        subject = row['subject'] or ''
        text = _SPACE.sub(' ', f"{subject} {row['body'] or ''}")
        if 'fail' in (row.get('auth_spf'), row.get('auth_dmarc')):
            if _CONFIRMED.search(text) or 'SIP' in subject:
                parsed.problems.append((row['email_id'], subject, 'This email failed sender authentication, so it may '
                                        'not really come from ' + domain + '.'))
            continue
        if distributor and re.match(r'(?i)SIP Transaction Confirmation', subject):
            found, why = parse_distributor(row['email_id'], text)
            parsed.installments += found
            if why:
                parsed.problems.append((row['email_id'], subject, why))
        elif distributor and re.match(r'(?i)SIP Debit Intimation', subject):
            schedule = parse_schedule(row['email_id'], text)
            if schedule:
                parsed.schedules.append(schedule)
        elif registrar:
            item, why = parse_registrar(row['email_id'], subject, text)
            if item:
                parsed.installments.append(item)
            elif why:
                parsed.problems.append((row['email_id'], subject, why))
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


def month_view(installments, schedules, problems, month, today):
    """The month's invested total, with every installment and its proofs."""
    rows = [item for item in installments if item.trade_date.strftime('%Y-%m') == month]
    plan = usual_plan(installments)
    found_funds = {item.fund for item in rows}
    incomplete = None
    if rows and plan and len(rows) < plan['installments']:
        incomplete = {'found': len(rows), 'usual': plan['installments'], 'usual_month': plan['month'],
                      'missing_funds': [fund for fund in plan['funds'] if fund not in found_funds]}
    counted = [item for item in rows if item.amount_minor is not None]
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
        'installments': [{
            'fund': item.fund, 'scheme': item.scheme, 'folio': item.folio, 'trade_date': item.trade_date.isoformat(),
            'amount_minor': item.amount_minor, 'source': item.source, 'reference': item.reference,
            'proofs': item.proofs,
        } for item in rows],
        'schedule': ({'debit_on': latest_schedule['debit_on'].isoformat(), 'amount_minor': latest_schedule['amount_minor'],
                      'installments': latest_schedule['installments'], 'funds': latest_schedule['funds'],
                      'email_id': latest_schedule['email_id'], 'evidence': latest_schedule['evidence'],
                      'upcoming': bool(upcoming)} if latest_schedule else None),
        'problems': [{'email_id': email_id, 'subject': subject[:120], 'why': why} for email_id, subject, why in problems],
        'incomplete': incomplete,
        'plan': plan,
        'net_of_stamp_duty': any(item.source == 'registrar' and item.amount_minor is not None for item in rows),
    }


def load_investments(conn, account_id):
    """Every saved email from the distributor and registrar domains (any
    category, Spam included: these parsers only read exact templates)."""
    clauses = ' OR '.join(["e.sender LIKE ?"] * (len(DISTRIBUTOR_DOMAINS) + len(REGISTRAR_DOMAINS)))
    rows = [dict(row) for row in conn.execute(
        f"""SELECT e.email_id, e.sender, e.subject, substr(e.body,1,30000) AS body, s.auth_spf, s.auth_dmarc
            FROM email_logs e LEFT JOIN email_signals s ON s.account_id=e.account_id AND s.email_id=e.email_id
            WHERE e.account_id=? AND ({clauses})""",
        (account_id, *[f'%{domain}%' for domain in (*DISTRIBUTOR_DOMAINS, *REGISTRAR_DOMAINS)]))]
    parsed = parse_mail(rows)
    return reconcile(parsed), parsed.schedules, parsed.problems
