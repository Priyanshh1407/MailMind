"""Investment mail never leaves this computer in readable form.

Classification, Ask, the daily brief and Telegram alerts send a minimised
copy of an email to a cloud service. For an investment record, even the
usual minimisation (amounts and long numbers masked) would still reveal
which funds you hold, units, NAVs and dates. So the text is replaced
before it is built:

- An email from investment infrastructure (registrars, depositories,
  exchanges, distributors, investing platforms and fund houses) that records
  a transaction, a statement or an upcoming debit becomes one neutral
  sentence: "an investment transaction confirmation from a mutual fund
  registrar". No fund, folio, amount, unit, NAV or date is sent.
- Any other email whose text reads like an investment record (a folio with
  units or a NAV, units allotted) gets the same treatment, so a forwarded
  statement is protected too.

Marketing from the same domains (newsletters, fund launches) records
nothing about you and is sent as usual, so it can still be sorted as
promotional. The investment calculations themselves (src/investments.py)
never call a provider at all.
"""
from email.utils import parseaddr
import re

# Registrable domains, by what they are. A subdomain matches its parent
# ("service.icicipruamc.com" is icicipruamc.com).
INVESTMENT_SENDERS = {
    'a mutual fund registrar': ('camsonline.com', 'kfintech.com', 'karvy.com', 'karvymfs.com', 'mfcentral.com'),
    'a depository': ('cdslindia.com', 'cdslindia.co.in', 'nsdl.co.in', 'nsdl.com', 'camsrepository.com'),
    'an exchange': ('bseindia.com', 'bsestarmf.in', 'nseindia.com', 'nse.co.in', 'mfuindia.com'),
    'an investing platform or distributor': (
        'njindiaonline.com', 'njindiaonline.in', 'njwealth.co.in', 'groww.in', 'zerodha.com', 'zerodha.net', 'kite.trade',
        'kuvera.in', 'paytmmoney.com', 'etmoney.com', 'indmoney.com', 'upstox.com', 'angelone.in', 'angelbroking.com',
        'scripbox.com', 'fundsindia.com', 'smallcase.com', 'dhan.co', '5paisa.com', 'icicidirect.com', 'hdfcsec.com',
        'kotaksecurities.com', 'sharekhan.com', 'motilaloswal.com', 'prudentcorporate.com', 'fundzbazar.com',
        'coin.zerodha.com', 'axisdirect.in', 'sbisecurities.in', 'jiofinance.com', 'navi.com', 'wealthy.in'),
    'a fund house': (
        'hdfcfund.com', 'icicipruamc.com', 'sbimf.com', 'kotakmf.com', 'kotak-amc.com', 'nipponindiaim.com',
        'nipponindia.email', 'axismf.com', 'utimf.com', 'tatamutualfund.com', 'tataamc.com', 'dspim.com',
        'miraeassetmf.co.in', 'edelweissmf.com', 'whiteoakamc.com', 'ppfas.com', 'amc.ppfas.com', 'motilaloswalmf.com',
        'adityabirlacapital.com', 'franklintempletonindia.com', 'quantmutual.com', 'canararobeco.com', 'bandhanmutual.com',
        'licmf.com', 'invescomutualfund.com', 'sundarammutual.com', 'unionmf.com', 'barodabnpparibasmf.in',
        'mahindramanulife.com', 'pgimindiamf.com', 'hsbcmf.co.in', 'idfcmf.com', 'jmfinancialmf.com', 'itiamc.com',
        'trustmf.com', 'samcomf.com', 'helioscapital.in', 'zerodhafundhouse.com', 'growwmf.in', 'bankofindiamf.com'),
}
# Says this email records something about the recipient's holdings.
_RECORD = re.compile(
    r'(?i)\b(?:has been processed|have been processed|processed successfully|successfully processed|'
    r'units? (?:have been |has been |were |are )?(?:allott?ed|allocated|credited|redeemed)|allotment of units|'
    r'redemption (?:request|of)|switch (?:request|in|out)|statement of account|account statement|'
    r'consolidated account statement|transaction confirmation|transaction request|debit intimation|will be debited|'
    r'sip (?:instal+ment|registration|cancel+ation)|folio(?: no\.?| number)?\s*[:.]?\s*\d)')
# Content alone: a folio with units or a NAV, or units allotted (a forward).
_CONTENT_RECORD = re.compile(r'(?i)\bfolio\b[\s\S]{0,400}?\b(?:units?|nav)\b|\bunits? (?:have been |were )?allott?ed\b'
                             r'|\bnav (?:of|date|as on)\b[\s\S]{0,200}?\bunits?\b')


def sender_kind(sender):
    """What kind of investment sender this is, or None."""
    domain = (parseaddr(sender or '')[1].rpartition('@')[2] or '').casefold().strip('.')
    if not domain:
        return None
    for kind, domains in INVESTMENT_SENDERS.items():
        if any(domain == item or domain.endswith('.' + item) for item in domains):
            return kind
    return None


def record_kind(subject, body):
    text = f'{subject or ""} {(body or "")[:6000]}'
    if re.search(r'(?i)\b(?:debit intimation|will be debited|upcoming (?:sip|debit))\b', text):
        return 'upcoming debit notice'
    if re.search(r'(?i)\b(?:statement of account|account statement|consolidated account statement|\bcas\b)', text):
        return 'account statement'
    return 'transaction confirmation'


def investment_record(sender, subject, body):
    """A neutral description if this email records the recipient's
    investments ('an investment transaction confirmation from a mutual fund
    registrar'), else None."""
    text = f'{subject or ""}\n{(body or "")[:20000]}'
    kind = sender_kind(sender)
    if kind and _RECORD.search(text):
        return f'an investment {record_kind(subject, body)} from {kind}'
    if _CONTENT_RECORD.search(text):
        return f'an investment {record_kind(subject, body)}'
    return None


def shield(sender, subject, body):
    """(subject, body) safe to send anywhere: unchanged for ordinary mail; a
    neutral description, with nothing about the holdings, for an
    investment record."""
    description = investment_record(sender, subject, body)
    if description is None:
        return subject, body
    return ('Investment record', f'This email is {description} about the recipient\'s own investments. Its details '
            '(funds, folio, amounts, units, prices and dates) stay on the recipient\'s computer.')


def investment_notices(conn, account_id, email_ids):
    """For the Inbox: which of these emails are investment records, whether
    the sender is known investment infrastructure, and whether it failed
    sender authentication. Used to warn before a real confirmation is
    treated as spam (and to flag a fake one)."""
    if not account_id or not email_ids:
        return {}
    marks = ','.join('?' * len(email_ids))
    found = {}
    for row in conn.execute(
            f"""SELECT e.email_id,e.sender,e.subject,substr(e.body,1,20000) AS body,s.auth_spf,s.auth_dmarc
                FROM email_logs e LEFT JOIN email_signals s ON s.account_id=e.account_id AND s.email_id=e.email_id
                WHERE e.account_id=? AND e.email_id IN ({marks})""", (account_id, *email_ids)):
        description = investment_record(row['sender'], row['subject'], row['body'])
        if description:
            found[row['email_id']] = {'description': description, 'known_sender': sender_kind(row['sender']) is not None,
                                      'auth_failed': 'fail' in (row['auth_spf'], row['auth_dmarc'])}
    return found


def records_in_spam(conn, account_id, limit=20):
    """Investment records from known senders that were sorted into Spam."""
    found = []
    for row in conn.execute(
            """SELECT e.email_id,e.sender,e.subject,substr(e.body,1,20000) AS body,e.created_at,s.auth_spf,s.auth_dmarc
               FROM email_logs e LEFT JOIN email_signals s ON s.account_id=e.account_id AND s.email_id=e.email_id
               WHERE e.account_id=? AND COALESCE(e.human_label,e.prediction)='SPAM' ORDER BY e.created_at DESC""",
            (account_id,)):
        if sender_kind(row['sender']) and 'fail' not in (row['auth_spf'], row['auth_dmarc']) \
                and investment_record(row['sender'], row['subject'], row['body']):
            found.append({'email_id': row['email_id'], 'received_at': row['created_at'],
                          'description': investment_record(row['sender'], row['subject'], row['body'])})
            if len(found) >= limit:
                break
    return found


# ---- The last check before anything leaves this computer -------------------
# `shield` replaces a whole investment record. This is the second, wider net,
# applied at every exit (AI providers and Telegram), whatever path the text
# took: near any investment word, a bare number that could be an amount,
# units or a NAV (1,000 / 1000.00 / 12.3456) and any ISIN become placeholders.
# Ordinary text with no investment word is untouched.
_INVEST_WORD = re.compile(r'(?i)\b(?:sips?|systematic investment|mutual funds?|folios?|navs?|units?|schemes?|amcs?|'
                          r'invest(?:ed|ment|ments|ing)?|redemptions?|allot(?:ted|ment)|isin|elss|demat|stocks?|shares?)\b')
# A whole number, never part of a longer one: "81.0012," and "1,000." are
# caught; "[AMOUNT_1]", "ledger:entry:123" and "2026-10-12" are not numbers here.
_BARE_NUMBER = re.compile(r'(?<![\w:/\[-])(?<!\d[.,])(?:\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+\.\d{2,4}|\d{3,7})'
                          r'(?![\w/:\]-])(?![.,]\d)')
_ISIN = re.compile(r'\bIN[EF][A-Z0-9]{9}\b')
_YEAR = re.compile(r'(?:19|20)\d\d')
_NEAR = 160


def guard_text(text):
    """`text` with the values learned from your mail masked (references,
    people, payment addresses), and every investment-like number near an
    investment word masked. A payee you or MailMind marked as an investment
    ("Jio Platforms") counts as an investment word."""
    if not isinstance(text, str):
        return text
    from .learned_masks import investment_payees, mask as mask_learned
    payees = [re.compile(r'(?i)(?<!\w)' + r'\s+'.join(map(re.escape, name.split())) + r'(?!\w)')
              for name in investment_payees()]

    def investment_word(window):
        return _INVEST_WORD.search(window) or any(pattern.search(window) for pattern in payees)
    # Investment numbers first, while the payee names are still readable;
    # then the learned references, people and payment addresses.
    if investment_word(text):
        text = _ISIN.sub('[ISIN]', text)
        original = text

        def mask(match):
            if _YEAR.fullmatch(match.group(0)):
                return match.group(0)  # a year is a date, not an amount
            window = original[max(0, match.start() - _NEAR):match.end() + _NEAR]
            return '[AMOUNT]' if investment_word(window) else match.group(0)
        text = _BARE_NUMBER.sub(mask, text)
    return mask_learned(text)


def _walk(value):
    if isinstance(value, str):
        return guard_text(value)
    if isinstance(value, list):
        return [_walk(item) for item in value]
    if isinstance(value, dict):
        return {key: _walk(item) for key, item in value.items()}
    return value


def guard_payload(contents):
    """A provider payload (text, JSON text, or a list/dict) with `guard_text`
    applied to every string; JSON stays valid JSON, and an unchanged payload
    is returned exactly as it was."""
    import json
    if isinstance(contents, (list, dict)):
        return _walk(contents)
    if not isinstance(contents, str):
        return contents
    try:
        parsed = json.loads(contents)
    except ValueError:
        return guard_text(contents)
    if not isinstance(parsed, (list, dict)):
        return guard_text(contents)
    guarded = _walk(parsed)
    return contents if guarded == parsed else json.dumps(guarded, ensure_ascii=False)
