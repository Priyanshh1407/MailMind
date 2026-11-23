"""Who a payment went to, and the rules you teach once.

Order, strictly: your rule for the payee, then MailMind's built-in rules,
then nothing (the payee waits in Teach MailMind). No AI provider is asked
about a payee: a rule you set is never second-guessed, so a mistake you
correct cannot come back.

A payee is matched by:
- its key (the cleaned-up name: "JIO PLATFORMS LIMITED" -> "jio platforms limited");
- a name the bank cut short ("Jio Platforms Limite" is the same payee as
  "Jio Platforms Limited"): one key is the start of the other and the shorter
  one has at least 12 letters;
- the spellings you approved (aliases);
- its payment address, compared on the part the bank did not mask
  ("********lity@okpayaxis" matches "googleplay.utility@okpayaxis").

Your rule says what the money is (spending, investment, a transfer between
your accounts, or money received), the company name to show, and through
the category you choose (stored with the existing per-merchant categories)
where it goes. It applies at once to every past payment and every future one.

Teach MailMind lists each payee MailMind cannot place, once, with how many
payments and how much. Answering sets a rule; skipping is remembered, so the
same payee is never put in front of you again.
"""
import json
import re

from .database import utc_timestamp

RULE_KINDS = ('spending', 'investment', 'transfer', 'money_in')
KIND_WORDS = {'spending': 'Spending', 'investment': 'Investment (not spending)',
              'transfer': 'Transfer between my accounts (not spending)', 'money_in': 'Money I received'}
MIN_PREFIX = 12

# Money loaded into a wallet (counted as a Wallet top-up).
_WALLET = re.compile(r'(?i)\b(?:amazon pay (?:balance|wallet|later top ?up)|add(?:ed)? money|money added|'
                     r'paytm (?:wallet|add money)|phonepe wallet|mobikwik|freecharge wallet|wallet (?:load|top ?-?up|recharge)|'
                     r'load (?:money|wallet))\b')
# Payees that are investments, whatever the payment says (a fund house, a
# registrar, a broker or exchange, a government scheme). Jio Platforms is an
# investment by the owner's decision (JioBlackRock mutual fund collections).
_INVESTMENT_PAYEE = re.compile(
    r'(?i)\b(?:mutual fund|\bmf\b|amc|asset management|securities|broking|stock ?broker|zerodha|groww|upstox|angel one|'
    r'kfin ?tech|kfintech|cams|camsonline|bse limited|nse clearing|indian clearing|nps trust|national pension|ppf|'
    r'sukanya|jio platforms|jio financial|jio ?blackrock|smallcase|kuvera|paytm money|coin by zerodha)\b')
_INVESTMENT_ADDRESS = re.compile(r'(?i)(?:^|[.\-_])(?:mf|amc|sip|nps|bse|cams|kfin)(?:[.\-_]|@)|\.mf@|mutualfund')
# Words that make a name a business, not a person.
_COMPANY = re.compile(
    r'(?i)\b(?:pvt|privat\w*|ltd|limit\w*|llp|platforms?|inc|corp|company|co|services|service|technologies|technology|tech|store|stores|'
    r'mart|market|marketplace|enterprises?|traders?|trading|solutions?|bank|finance|financial|industries|india|digital|'
    r'online|payments?|pay|wallet|billdesk|razorpay|payu|cashfree|ventures|retail|global|international|foundation|'
    r'trust|society|school|college|university|academy|clinic|hospital|labs?|pharmacy|medical|medicals|agency|agencies|'
    r'cent(?:re|er)|software|softwares|infosystems|labs|desk|motors|fuels?|petroleum|infotech|foods?|restaurant|cafe|hotel|travels?|tours|electricals?|'
    r'electronics|hardware|kirana|general|provision|bakery|sweets|dairy|stationers|chemists?|garments|textiles|'
    r'jewell?ers|associates|consultants?|systems|networks|communications|media|entertainment|education|insurance|'
    r'fund|capital|investments?|securities|holdings|group|club|gym|salon|studio|shop|house|depot|bazaar|super)\b')


def payee_key(name):
    from .money_book import merchant_key
    return merchant_key(name or '')


def same_key(left, right):
    """Two payee keys name the same payee: equal, or a name the bank cut
    short ("jio platforms limite" / "jio platforms limited")."""
    if not left or not right:
        return False
    if left == right:
        return True
    short, long = sorted((left, right), key=len)
    return len(short.replace(' ', '')) >= MIN_PREFIX and long.startswith(short)


def visible_address(address):
    """The part of a payment address the bank did not mask, lower case."""
    return re.sub(r'^[*xX•]+', '', (address or '').strip()).casefold()


def same_address(left, right):
    """'********lity@okpayaxis' and 'googleplay.utility@okpayaxis' are the
    same address: one unmasked part ends the other, with the same handle,
    and at least 4 characters are visible before the '@'."""
    a, b = visible_address(left), visible_address(right)
    if not a or not b or '@' not in a or '@' not in b:
        return False
    if a.split('@')[1] != b.split('@')[1]:
        return False
    short, long = sorted((a, b), key=len)
    return len(short.split('@')[0]) >= 4 and long.endswith(short)


def is_wallet_topup(name, address=None):
    if _WALLET.search(name or ''):
        return True
    visible = visible_address(address)
    return bool(visible) and visible.endswith('@apl') and visible.split('@')[0].endswith('load')


def builtin_kind(name, address=None):
    """'investment' for a fund house, broker, registrar or Jio Platforms,
    else None (the payment's own words decide)."""
    if _INVESTMENT_PAYEE.search(name or ''):
        return 'investment'
    if address and _INVESTMENT_ADDRESS.search(visible_address(address)):
        return 'investment'
    return None


def looks_like_person(name):
    """A person's name: two to four words of letters, no company words.
    'RAHUL VERMA' yes; 'LIC BILLDESK', 'Zepto Marketplace', 'YouTube' no."""
    words = (name or '').replace('.', ' ').split()
    return (2 <= len(words) <= 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z'-]*", word) for word in words)
            and not _COMPANY.search(name))


# --- your rules ----------------------------------------------------------------------------

def load_rules(conn, account_id):
    return [{'payee_key': row['payee_key'], 'name': row['name'], 'kind': row['kind'],
             'aliases': json.loads(row['aliases']), 'addresses': json.loads(row['addresses']),
             'updated_at': row['updated_at']}
            for row in conn.execute('SELECT * FROM ledger_payee_rules WHERE account_id=? ORDER BY name', (account_id,))]


def rule_for(rules, key, address=None):
    """Your rule for a payee (by key, a cut-short name, a spelling you
    approved, or its payment address), or None."""
    for rule in rules:
        if same_key(key, rule['payee_key']) or any(same_key(key, alias) for alias in rule['aliases']):
            return rule
        if address and any(same_address(address, known) for known in rule['addresses']):
            return rule
    return None


def apply_rule(entry, rule):
    """Your rule changes the row as the book reads it (never the stored row):
    the company name and what kind of money it is. A payment you corrected
    one by one keeps your correction."""
    entry['merchant_display'] = rule['name']
    entry['payee_rule'] = rule['payee_key']
    if entry.get('user_corrected'):
        return entry
    kind = rule['kind']
    if kind == 'investment':
        entry['kind'] = 'investment'
    elif kind == 'transfer':
        entry['kind'] = 'transfer'
    elif kind == 'money_in':
        entry['kind'] = 'credit' if entry['kind'] != 'refund' else 'refund'
    elif entry['kind'] in ('investment', 'transfer', 'credit'):
        entry['kind'] = 'purchase' if entry['kind'] != 'credit' else 'credit'
    return entry


def set_rule(conn, account_id, *, payee_key, name, kind, category=None, aliases=(), addresses=()):
    """Save your rule (and the category for it) and mark the payee as
    answered, so Teach MailMind never asks about it again."""
    from .spending_categories import CHOOSABLE
    name = ' '.join((name or '').split())[:80]
    if not payee_key or not name or kind not in RULE_KINDS:
        raise ValueError('A payee, a name and a kind are required.')
    if category is not None and category not in CHOOSABLE:
        raise ValueError('Unknown category.')
    stamp = utc_timestamp()
    existing = conn.execute('SELECT aliases,addresses FROM ledger_payee_rules WHERE account_id=? AND payee_key=?',
                            (account_id, payee_key)).fetchone()
    old_aliases = json.loads(existing['aliases']) if existing else []
    old_addresses = json.loads(existing['addresses']) if existing else []
    alias_list = sorted({key for key in [*old_aliases, *(payee_key_of(item) for item in aliases)] if key and key != payee_key})
    address_list = sorted({item for item in [*old_addresses, *addresses] if item and '@' in item})[:40]
    conn.execute(
        """INSERT INTO ledger_payee_rules(account_id,payee_key,name,kind,aliases,addresses,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(account_id,payee_key) DO UPDATE SET name=excluded.name,kind=excluded.kind,
               aliases=excluded.aliases,addresses=excluded.addresses,updated_at=excluded.updated_at""",
        (account_id, payee_key, name, kind, json.dumps(alias_list[:60]), json.dumps(address_list), stamp, stamp))
    if category is not None:
        target = payee_key_of(name)
        conn.execute(
            """INSERT INTO ledger_merchant_categories(account_id,merchant_key,category,created_at,updated_at)
               VALUES (?,?,?,?,?) ON CONFLICT(account_id,merchant_key) DO UPDATE SET
               category=excluded.category,updated_at=excluded.updated_at""",
            (account_id, target, category, stamp, stamp))
    mark_teach(conn, account_id, payee_key, 'answered')
    if kind == 'investment':
        from .learned_masks import remember
        remember(conn, account_id, [(name, 'investment_payee')])


def payee_key_of(name):
    return payee_key(name)


def delete_rule(conn, account_id, payee_key):
    """Undo: the payee goes back to the built-in rules (and may be asked
    about again, because the answer is gone)."""
    row = conn.execute('SELECT name FROM ledger_payee_rules WHERE account_id=? AND payee_key=?',
                       (account_id, payee_key)).fetchone()
    conn.execute('DELETE FROM ledger_payee_rules WHERE account_id=? AND payee_key=?', (account_id, payee_key))
    if row:
        conn.execute('DELETE FROM ledger_merchant_categories WHERE account_id=? AND merchant_key=?',
                     (account_id, payee_key_of(row['name'])))
    conn.execute('DELETE FROM ledger_teach_state WHERE account_id=? AND payee_key=?', (account_id, payee_key))
    return row is not None


def mark_teach(conn, account_id, payee_key, state):
    conn.execute(
        """INSERT INTO ledger_teach_state(account_id,payee_key,state,updated_at) VALUES (?,?,?,?)
           ON CONFLICT(account_id,payee_key) DO UPDATE SET state=excluded.state,updated_at=excluded.updated_at""",
        (account_id, payee_key, state, utc_timestamp()))


def teach_state(conn, account_id):
    return {row['payee_key']: row['state'] for row in conn.execute(
        'SELECT payee_key,state FROM ledger_teach_state WHERE account_id=?', (account_id,))}


def teach_list(entries, states, limit=50):
    """One row per payee MailMind could not place (uncategorised, counted or
    waiting for your check), never one you answered or skipped. Most
    payments first."""
    found = {}
    for entry in entries:
        if entry.get('category') != 'uncategorised' or entry['status'] == 'not_counted' or entry.get('payee_rule'):
            continue
        key = entry['merchant_key']
        if not key or states.get(key) or any(same_key(key, other) and states.get(other) for other in states):
            continue
        item = found.setdefault(key, {'payee_key': key, 'name': entry['merchant_display'], 'count': 0,
                                      'totals': {}, 'addresses': [], 'banks': [], 'email_ids': []})
        item['count'] += 1
        item['totals'][entry['currency']] = item['totals'].get(entry['currency'], 0) + entry['amount_minor']
        if entry.get('payee_address') and entry['payee_address'] not in item['addresses']:
            item['addresses'].append(entry['payee_address'])
        if entry.get('bank') and entry['bank'] not in item['banks']:
            item['banks'].append(entry['bank'])
        if len(item['email_ids']) < 3:
            item['email_ids'].append(entry['email_id'])
    return sorted(found.values(), key=lambda item: (-item['count'], item['name']))[:limit]
