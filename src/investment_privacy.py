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
