"""See the Money features work, in a throwaway sandbox.

    python -m scripts.demo_money

Creates a temporary database (deleted at the end), loads synthetic emails
from the committed benchmarks (bank alerts, investing apps, bills), runs the
real Money scan with no AI provider, and prints what MailMind decided.
Nothing touches your data folder, your Gmail or the internet.
"""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
OWNER = 'sandbox-owner@example.test'
BANK_CASES = ('hdfc-upi-merchant', 'hdfc-upi-person', 'hdfc-upi-wallet', 'hdfc-upi-jio', 'hdfc-upi-lic',
              'icici-salary', 'icici-cc-refund', 'icici-cc-payment', 'hdfc-spoofed', 'hdfc-declined',
              'hdfc-loan-offer', 'kotak-cc-spend', 'axis-cc-card', 'sbi-debit-card-table')
BILLS = (
    ('bill-1', 'Tata Power <billing@tatapower.example>', 'Your electricity bill', 'Bill amount: Rs 1,840. Due date: 20 Nov 2026.',
     '2026-11-02T06:00:00.000000Z'),
    ('bill-2', 'Tata Power <billing@tatapower.example>', 'Payment received', 'Payment of Rs 1,840 received. Thank you.',
     '2026-11-05T06:00:00.000000Z'),
    ('bill-3', 'Card Services <statements@cards.example>', 'Your credit card statement',
     'Your credit card statement is ready. Total Amount Due: Rs. 8,450.00. Minimum Amount Due: Rs. 430.00.',
     '2026-11-06T06:00:00.000000Z'),
)


def load(name):
    return json.loads((ROOT / 'fixtures' / name / 'emails.json').read_text(encoding='utf-8'))


def money(minor):
    return f'Rs {minor / 100:,.2f}'


def main():
    from src.account_state import AccountManager
    from src.config import Settings
    from src.database import connection, initialize_database
    from src.investments import load_investments
    from src.investment_privacy import guard_text
    from src.ledger_store import ledger_summary, load_book, review_queue, scan_ledger, teach_answer, teach_queue
    from src import learned_masks
    from src.work_queue import claim_cycle, fence

    with tempfile.TemporaryDirectory(prefix='mailmind-money-demo-') as folder:
        settings = Settings(data_dir=Path(folder), ledger_enabled=True, local_only=True)
        initialize_database(settings.db_path)
        learned_masks.reset()
        bank = {case['id']: case for case in load('bank_alerts_benchmark')}
        apps = load('investment_apps_benchmark')
        with connection(settings.db_path) as conn:
            conn.execute('INSERT INTO accounts(account_id) VALUES (?)', (OWNER,))

            def add(email_id, sender, subject, body, created_at, auth=None):
                conn.execute("""INSERT INTO email_logs(account_id,email_id,sender,subject,body,prediction,message_type,
                                    processing_state,created_at) VALUES (?,?,?,?,?,'UPDATES','gmail','complete',?)""",
                             (OWNER, email_id, sender, subject, body, created_at))
                if auth:
                    conn.execute(
                        """INSERT INTO email_signals(account_id,email_id,signals_version,thread_id,from_address,from_domain,
                               reply_to_domain,return_path_domain,auth_spf,auth_dkim,auth_dmarc,list_unsubscribe,
                               list_unsubscribe_post,links_json,hidden_text,captured_at)
                           VALUES (?,?,1,'t','a@b','b','','',?,?,?,'',0,'[]','','2026-11-20T00:00:00.000000Z')""",
                        (OWNER, email_id, auth['spf'], auth['dkim'], auth['dmarc']))
            for case_id in BANK_CASES:
                case = bank[case_id]
                add(case_id, case['sender'], case['subject'], case['body'], case['received'].replace('Z', '.000000Z'),
                    case['auth'])
            unknown = bank['hdfc-upi-merchant']
            add('unknown-shop', unknown['sender'], unknown['subject'],
                unknown['body'].replace('********play@okpayaxis', 'bluecanvas.studio@okicici')
                .replace('Google India Digital Services Pvt Ltd', 'BLUECANVAS STUDIO PRIVATE').replace('1630.00', '700.00'),
                '2026-11-12T06:00:00.000000Z', unknown['auth'])
            for email_id, sender, subject, body, created_at in BILLS:
                add(email_id, sender, subject, body, created_at)
            for case in apps:
                add('app-' + case['id'], case['sender'], case['subject'], case['body'],
                    case['received'].replace('Z', '.000000Z'), case['auth'])

        manager = AccountManager(settings)
        token, _ = manager.open_session()
        browser, _ = manager.session(token)
        manager.finish_auth(manager.begin_auth(browser), (OWNER, '{}'))
        context = manager.worker_context()
        for _ in range(3):  # each step reads up to 20 emails
            step, _job = claim_cycle(manager, context)
            scan_ledger(manager, context, step, fence=fence, guard=lambda: None, extract=None)
            manager = AccountManager(settings)
            token, _ = manager.open_session()
            browser, _ = manager.session(token)
            manager.finish_auth(manager.begin_auth(browser), (OWNER, '{}'))
            context = manager.worker_context()

        with connection(settings.db_path) as conn:
            book = {entry['email_id']: entry for entry in load_book(conn, OWNER).entries}
            print('1. BANK ALERTS (read on this computer, no AI)')
            print(f"   {'email':<22} {'payee':<30} {'via':<5} {'category':<18} decision")
            for case_id in BANK_CASES:
                entry = book.get(case_id)
                if entry is None:
                    print(f'   {case_id:<22} -- not a payment (declined, or an offer)')
                    continue
                print(f"   {case_id:<22} {entry['merchant_display'][:30]:<30} {(entry['method'] or ''):<5} "
                      f"{entry['category']:<18} {entry['status']} ({entry['reason']})")

            print('\n2. BILLS')
            for email_id, _sender, subject, _body, _day in BILLS:
                entry = book[email_id]
                print(f"   {subject:<30} {money(entry['amount_minor']):>12}  {entry['status']} ({entry['reason']})")
            nov = ledger_summary(conn, OWNER, '2026-11')['totals']['INR']
            print(f"   November: spent {money(nov['spent_minor'])}, of which bills {money(nov['bills_minor'])}; "
                  f"money received {money(nov['money_in_minor'])} (never spending)")

            print('\n3. INVESTING APPS (counted only when units x NAV = amount)')
            installments, _schedules, problems, _unrecognised, _orders = load_investments(conn, OWNER)
            for line in installments:
                proofs = ', '.join(proof['email_id'].removeprefix('app-') for proof in line.proofs)
                state = 'counted' if line.check else 'listed, not added (no units/NAV)'
                print(f"   {line.fund:<8} {money(line.amount_minor):>12}  {line.trade_date}  {state:<32} proof: {proofs}")
            for email_id, _subject, why in problems:
                print(f"   NOT COUNTED {email_id.removeprefix('app-')}: {why[:70]}")

            print('\n4. NEEDS YOUR CHECK and TEACH MAILMIND')
            queue = review_queue(conn, OWNER)
            print(f"   needs your check: {queue['total']} item(s): {len(queue['entries'])} payment(s), "
                  f"{len(queue['investments'])} investment confirmation(s), {len(queue['alerts'])} unreadable bank alert(s)")
            items = teach_queue(conn, OWNER)['items']
            print(f"   Teach MailMind asks about: {[item['name'] for item in items]}")
            if items:
                first = items[0]
                teach_answer(conn, OWNER, first['payee_key'], name='BlueCanvas Design', kind='spending', category='education')
                print(f"   answered '{first['name']}' -> BlueCanvas Design, Education; asked again: "
                      f"{any(item['payee_key'] == first['payee_key'] for item in teach_queue(conn, OWNER)['items'])}")

            print('\n5. MASKING BEFORE ANY AI REQUEST')
            sample = 'RAHUL VERMA paid via 629701928374; Jio Platforms Limite charged 13428.00'
            print(f'   before: {sample}')
            print(f'   after:  {guard_text(sample)}')
        learned_masks.reset()
    print('\nSandbox deleted. Your data was never touched.')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    sys.exit(main())
