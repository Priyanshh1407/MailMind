"""Bank alerts in the Money tab: scanning, kinds and categories, rules you
teach once, the never-repeat guarantee, learned masking, one payment counted
once, and money received. All emails synthetic (the bank-alert benchmark)."""
import json
from pathlib import Path
from unittest.mock import Mock

from src import learned_masks
from src.database import connection
from src.investment_privacy import guard_payload, guard_text
from src.ledger_store import (export_csv, investments, ledger_summary, list_rules, load_book, review_queue,
                              set_category, teach_answer, teach_queue)
from src.privacy import external_email
from tests.test_ledger import A, ApiBase

CASES = {case['id']: case for case in json.loads(
    (Path(__file__).resolve().parent.parent / 'fixtures' / 'bank_alerts_benchmark' / 'emails.json').read_text(encoding='utf-8'))}


class BankAlertBase(ApiBase):
    def setUp(self):
        super().setUp()
        learned_masks.reset()
        self.addCleanup(learned_masks.reset)
        self.never_called = Mock(side_effect=AssertionError('a bank alert must never reach a provider'))

    def alert(self, case_id, email_id=None, **changes):
        case = {**CASES[case_id], **changes}
        email_id = email_id or case_id
        self.seed(email_id, body=case['body'], sender=case['sender'], subject=case['subject'],
                  created_at=case['received'].replace('Z', '.000000Z'))
        auth = case['auth']
        with connection(self.settings.db_path) as conn:
            conn.execute(
                """INSERT INTO email_signals(account_id,email_id,signals_version,thread_id,from_address,from_domain,
                       reply_to_domain,return_path_domain,auth_spf,auth_dkim,auth_dmarc,list_unsubscribe,
                       list_unsubscribe_post,links_json,hidden_text,captured_at)
                   VALUES (?,?,1,'t','a@b','b','','',?,?,?,'',0,'[]','','2026-11-20T00:00:00.000000Z')""",
                (A, email_id, auth['spf'], auth['dkim'], auth['dmarc']))
        return email_id

    def book(self):
        with connection(self.settings.db_path) as conn:
            return {entry['email_id']: entry for entry in load_book(conn, A).entries}

    def run_scan(self):
        # One step reads up to 20 emails: more than any test here seeds.
        return self.scan(self.never_called)


class ScanTests(BankAlertBase):
    def test_alerts_are_read_locally_with_their_bank_facts(self):
        for case_id in ('hdfc-upi-merchant', 'hdfc-upi-wallet', 'hdfc-upi-jio', 'hdfc-upi-person', 'hdfc-upi-lic',
                        'icici-salary', 'icici-cc-refund', 'icici-cc-payment', 'hdfc-declined', 'hdfc-loan-offer'):
            self.alert(case_id)
        counts = self.run_scan()
        self.never_called.assert_not_called()  # no provider, for any bank email
        self.assertEqual(counts['bank_alerts'], 9)  # the loan offer is not an alert
        book = self.book()
        google = book['hdfc-upi-merchant']
        self.assertEqual((google['bank'], google['method'], google['account_hint'], google['reference']),
                         ('HDFC Bank', 'upi', '4821', '629384710562'))
        self.assertEqual(google['merchant_display'], 'Google India Digital Services')
        self.assertIn('Rs.1630.00', google['evidence'])
        self.assertEqual((google['status'], google['reason']), ('counted', 'spent'))
        self.assertEqual(google['occurred_at'][:10], '2026-10-19')
        # The owner's decisions: wallet loads are Wallet top-ups (counted), Jio
        # Platforms is an investment (not spending), people are Paid to people.
        self.assertEqual((book['hdfc-upi-wallet']['category'], book['hdfc-upi-wallet']['status']),
                         ('wallet_topups', 'counted'))
        self.assertEqual((book['hdfc-upi-jio']['kind'], book['hdfc-upi-jio']['status'], book['hdfc-upi-jio']['category']),
                         ('investment', 'not_counted', 'investments'))
        self.assertEqual(book['hdfc-upi-person']['category'], 'paid_to_person')
        self.assertEqual(book['hdfc-upi-lic']['category'], 'insurance')
        # Money in is never spending; a refund reduces spending; a card bill
        # payment is a transfer; a declined payment is not stored.
        self.assertEqual((book['icici-salary']['kind'], book['icici-salary']['reason']), ('credit', 'money_in'))
        self.assertEqual(book['icici-cc-refund']['reason'], 'refund')
        self.assertEqual((book['icici-cc-payment']['kind'], book['icici-cc-payment']['category']), ('transfer', 'card_payment'))
        self.assertNotIn('hdfc-declined', book)
        self.assertNotIn('hdfc-loan-offer', book)

    def test_a_sender_that_failed_its_checks_is_never_counted(self):
        self.alert('hdfc-spoofed')
        self.run_scan()
        entry = self.book()['hdfc-spoofed']
        self.assertEqual((entry['status'], entry['reason']), ('not_counted', 'unverified_sender'))

    def test_an_alert_that_cannot_be_proved_waits_for_you_and_is_never_guessed(self):
        self.alert('hdfc-upi-merchant', email_id='two-amounts', body=(
            'Dear Customer,\nRs.100.00 and Rs.250.00 were debited from your account ending 4821 on 19-10-26.'))
        self.run_scan()
        self.assertNotIn('two-amounts', self.book())
        with connection(self.settings.db_path) as conn:
            queue = review_queue(conn, A)
        self.assertEqual([item['email_id'] for item in queue['alerts']], ['two-amounts'])
        self.assertEqual(queue['total'], 1)

    def test_money_in_is_shown_apart_from_spending(self):
        self.alert('icici-salary')
        self.alert('hdfc-upi-merchant', email_id='nov-spend', body=CASES['hdfc-upi-youtube']['body'],
                   received='2026-11-01T06:00:00Z')
        self.run_scan()
        with connection(self.settings.db_path) as conn:
            summary = ledger_summary(conn, A, '2026-11')
        totals = summary['totals']['INR']
        self.assertEqual((totals['spent_minor'], totals['money_in_minor']), (11900, 4500000))

    def test_a_bank_payment_to_a_fund_is_listed_with_investments_but_never_added(self):
        self.alert('icici-mf-upi')
        self.run_scan()
        with connection(self.settings.db_path) as conn:
            view = investments(conn, A, '2026-11')
        self.assertEqual([(item['payee'], item['amount_minor']) for item in view['bank_payments']],
                         [('Ppfas Mutual Fund', 200000)])
        self.assertEqual(view['bank_payments'][0]['confirmed_fund'], None)


class OneCorrectionTests(BankAlertBase):
    """Correct once, never asked again, never repeated."""

    def test_teach_once_applies_to_every_past_and_future_payment_and_is_never_asked_again(self):
        unknown = ('Dear Customer,\nRs.{amount} is debited from your account ending 4821 towards VPA '
                   'bluecanvas.studio@okicici (BLUECANVAS STUDIO PRIVATE) on {day}.\nUPI transaction reference no.: {ref}.')
        self.alert('hdfc-upi-merchant', email_id='u1', body=unknown.format(amount='500.00', day='10-11-26', ref='631000000101'),
                   received='2026-11-10T06:00:00Z')
        self.alert('hdfc-upi-merchant', email_id='u2', body=unknown.format(amount='700.00', day='12-11-26', ref='631000000102'),
                   received='2026-11-12T06:00:00Z')
        self.run_scan()
        with connection(self.settings.db_path) as conn:
            queue = teach_queue(conn, A)
        self.assertEqual([(item['name'], item['count']) for item in queue['items']], [('Bluecanvas Studio', 2)])
        key = queue['items'][0]['payee_key']
        with connection(self.settings.db_path) as conn:
            self.assertTrue(teach_answer(conn, A, key, name='BlueCanvas Design', kind='spending', category='education'))
        book = self.book()
        self.assertEqual({book[e]['category'] for e in ('u1', 'u2')}, {'education'})
        self.assertEqual(book['u1']['merchant_display'], 'BlueCanvas Design')
        # A later email, with the bank's masked address and a name cut short,
        # follows the rule too, and the payee is never put in Teach MailMind again.
        self.alert('hdfc-upi-merchant', email_id='u3', body=unknown.format(amount='900.00', day='15-11-26', ref='631000000103')
                   .replace('bluecanvas.studio@okicici', '********studio@okicici').replace('BLUECANVAS STUDIO PRIVATE', 'BLUECANVAS STUD'),
                   received='2026-11-15T06:00:00Z')
        self.run_scan()
        self.never_called.assert_not_called()
        book = self.book()
        self.assertEqual((book['u3']['category'], book['u3']['merchant_display']), ('education', 'BlueCanvas Design'))
        with connection(self.settings.db_path) as conn:
            self.assertEqual(teach_queue(conn, A)['items'], [])
            rules = list_rules(conn, A)['rules']
        self.assertEqual([(rule['name'], rule['kind'], rule['category'], rule['payments']) for rule in rules],
                         [('BlueCanvas Design', 'spending', 'education', 3)])

    def test_skipping_is_remembered(self):
        self.alert('hdfc-upi-merchant', email_id='s1', body=CASES['hdfc-upi-merchant']['body'].replace(
            'Google India Digital Services Pvt Ltd', 'QWERTY BAZAAR HUB'))
        self.run_scan()
        with connection(self.settings.db_path) as conn:
            key = teach_queue(conn, A)['items'][0]['payee_key']
            self.assertTrue(teach_answer(conn, A, key, skip=True))
            self.assertEqual(teach_queue(conn, A)['items'], [])

    def test_choosing_a_not_spending_category_makes_every_payment_that_kind(self):
        # The built-in rules call "Jio Platforms" an investment; a payee the
        # owner says is an investment becomes one for good, and the reverse.
        self.alert('hdfc-upi-merchant', email_id='j1', body=CASES['hdfc-upi-merchant']['body'].replace(
            'Google India Digital Services Pvt Ltd', 'ACME WEALTH HUB'))
        self.run_scan()
        key = self.book()['j1']['merchant_key']
        with connection(self.settings.db_path) as conn:
            self.assertTrue(set_category(conn, A, key, 'investments'))
        entry = self.book()['j1']
        self.assertEqual((entry['kind'], entry['status'], entry['category']), ('investment', 'not_counted', 'investments'))
        self.alert('hdfc-upi-merchant', email_id='j2', body=CASES['hdfc-upi-merchant']['body'].replace(
            'Google India Digital Services Pvt Ltd', 'ACME WEALTH HUB').replace('1630.00', '2200.00'),
            received='2026-11-19T06:00:00Z')
        self.run_scan()
        self.assertEqual(self.book()['j2']['reason'], 'investment')
        with connection(self.settings.db_path) as conn:
            self.assertTrue(set_category(conn, A, self.book()['j1']['merchant_key'], 'shopping'))
        self.assertEqual({self.book()[e]['reason'] for e in ('j1', 'j2')}, {'spent'})

    def test_the_api_teaches_lists_and_undoes(self):
        self.alert('hdfc-upi-merchant', email_id='a1', body=CASES['hdfc-upi-merchant']['body'].replace(
            'Google India Digital Services Pvt Ltd', 'ZYX TRADERS'))
        self.run_scan()
        client = self.client_for(self.settings)
        items = client.get('/ledger/teach').json()['items']
        self.assertEqual(len(items), 1)
        answered = client.put('/ledger/teach', json={'payee_key': items[0]['payee_key'], 'action': 'answer',
                                                     'name': 'ZYX Traders', 'kind': 'spending', 'category': 'household'})
        self.assertEqual(answered.status_code, 200, answered.text)
        self.assertEqual(client.get('/ledger/teach').json()['items'], [])
        rules = client.get('/ledger/rules').json()['rules']
        self.assertEqual(rules[0]['category'], 'household')
        self.assertEqual(client.delete('/ledger/rules/' + rules[0]['payee_key']).status_code, 200)
        self.assertEqual(client.get('/ledger/rules').json()['rules'], [])
        self.assertEqual(client.put('/ledger/teach', json={'payee_key': 'nobody', 'action': 'skip'}).status_code, 404)
        self.assertEqual(client.put('/ledger/teach', json={'payee_key': 'x', 'action': 'answer'}).status_code, 422)


class OnePaymentOnceTests(BankAlertBase):
    def run_scan(self):
        return self.scan(None)  # local rules for the receipts too (one cloud slot per step would defer one)

    def receipt(self, email_id, merchant_sender, amount='119', day='2026-11-01T05:00:00.000000Z'):
        self.seed(email_id, body=f'Thanks for your payment.\nAmount paid: Rs {amount}\nYouTube Premium monthly.',
                  sender=merchant_sender, subject='Your YouTube Premium receipt', created_at=day)

    def test_an_alert_for_a_counted_receipt_becomes_its_proof(self):
        self.receipt('r1', 'YouTube <no-reply@youtube.com>')
        self.alert('hdfc-upi-youtube')
        self.run_scan()
        book = self.book()
        self.assertEqual(book['r1']['status'], 'counted')
        self.assertEqual((book['hdfc-upi-youtube']['reason'], book['hdfc-upi-youtube']['related_to']),
                         ('also_in_receipt', book['r1']['entry_id']))

    def test_two_possible_receipts_wait_for_you_and_no_name_match_merges_nothing(self):
        self.receipt('r1', 'YouTube <no-reply@youtube.com>')
        self.receipt('r2', 'YouTube Premium <billing@youtube.com>', day='2026-11-01T07:00:00.000000Z')
        self.alert('hdfc-upi-youtube')
        self.alert('hdfc-upi-merchant', email_id='other', body=CASES['hdfc-upi-youtube']['body'].replace('YouTube', 'Corner Shop'))
        self.run_scan()
        book = self.book()
        self.assertEqual(book['hdfc-upi-youtube']['reason'], 'possible_duplicate')
        self.assertEqual(book['other']['status'], 'counted')


class LearnedMaskTests(BankAlertBase):
    def test_what_the_reader_finds_is_masked_in_every_outgoing_request(self):
        self.alert('icici-acct-upi-person')   # a person, a reference
        self.alert('sbi-neft-in')             # an alphanumeric UTR
        self.alert('hdfc-upi-jio')            # an investment payee
        self.run_scan()
        text = ('RAJESH NAIR asked about 630791234567 and SBIN426311234567. '
                'Jio Platforms Limite charged 13428.00 last month.')
        guarded = guard_text(text)
        for secret in ('RAJESH NAIR', '630791234567', 'SBIN426311234567', '13428.00'):
            self.assertNotIn(secret, guarded)
        self.assertIn('[PERSON]', guarded)
        payload = guard_payload(json.dumps({'note': 'Karan Mehta paid me', 'ref': 'SBIN426311234567'}))
        self.assertNotIn('SBIN426311234567', payload)
        email = external_email('x', 'Re: money', 'Rajesh Nair sent the rent')
        self.assertNotIn('Rajesh Nair', email['body'])

    def test_masks_are_reloaded_from_disk_and_purged_with_the_account(self):
        self.alert('icici-acct-upi-person')
        self.run_scan()
        learned_masks.reset()
        with connection(self.settings.db_path) as conn:
            learned_masks.load(conn)
        self.assertNotIn('RAJESH NAIR', guard_text('RAJESH NAIR'))
        manager = self.connected()
        token, _ = manager.open_session()
        browser, _ = manager.session(token)
        manager.purge(browser, Mock())
        with connection(self.settings.db_path) as conn:
            for table in ('ledger_learned_masks', 'ledger_payee_rules', 'ledger_teach_state'):
                self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0, table)

    def test_investment_bank_payments_never_show_an_amount_in_the_csv(self):
        self.alert('hdfc-upi-jio')
        self.run_scan()
        with connection(self.settings.db_path) as conn:
            text = export_csv(conn, A)
        self.assertNotIn('13428', text)
        self.assertIn('Hidden (investment)', text)


class MigrationTests(BankAlertBase):
    def test_a_version_23_database_upgrades_keeping_every_row(self):
        from unittest.mock import patch
        from src import database
        from src.database import initialize_database
        import tempfile
        folder = tempfile.TemporaryDirectory(prefix='mailmind-v23-')
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'old.db'
        with patch.object(database, 'migration_24', lambda conn: None), \
                patch.object(database, 'TABLES_BY_VERSION', database.TABLES_BY_VERSION[:-1]):
            initialize_database(path)  # every migration up to 23, as a real older install has
        with connection(path) as conn:
            conn.execute('PRAGMA user_version=23')
            self.assertNotIn('bank', [row[1] for row in conn.execute('PRAGMA table_info(ledger_entries)')])
            conn.execute("INSERT INTO accounts(account_id) VALUES (?)", (A,))
            for email_id, sender in (('receipt', 'Swiggy <noreply@swiggy.in>'), ('alert', 'HDFC <alerts@hdfcbank.net>')):
                conn.execute("""INSERT INTO email_logs(account_id,email_id,sender,subject,body,prediction,message_type,
                                    processing_state,created_at) VALUES (?,?,?,'s','b','UPDATES','gmail','complete',
                                    '2026-11-01T08:00:00.000000Z')""", (A, email_id, sender))
                conn.execute("""INSERT INTO ledger_scans(account_id,email_id,status,extraction_version,updated_at)
                                VALUES (?,?,'done','ledger-v2','x')""", (A, email_id))
            conn.execute("""INSERT INTO ledger_entries(account_id,email_id,kind,amount_minor,currency,merchant,occurred_at,
                                evidence,source,extraction_version,created_at,updated_at)
                            VALUES (?,'receipt','purchase',26500,'INR','Swiggy','2026-11-01T08:00:00.000000Z',
                                    'Order total: Rs 265','local','ledger-v2','x','x')""", (A,))
            conn.execute("""INSERT INTO ledger_merchant_categories(account_id,merchant_key,category,created_at,updated_at)
                            VALUES (?,'swiggy','groceries','x','x')""", (A,))
        initialize_database(path)
        with connection(path) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], database.SCHEMA_VERSION)
            self.assertEqual(conn.execute('SELECT merchant,amount_minor FROM ledger_entries').fetchall()[0][:], ('Swiggy', 26500))
            self.assertEqual(conn.execute('SELECT category FROM ledger_merchant_categories').fetchone()[0], 'groceries')
            # The bank email is read again by the new reader; the receipt is not.
            self.assertEqual([row[0] for row in conn.execute('SELECT email_id FROM ledger_scans')], ['receipt'])
            conn.execute("""INSERT INTO ledger_merchant_categories(account_id,merchant_key,category,created_at,updated_at)
                            VALUES (?,'amazon pay balance','wallet_topups','x','x')""", (A,))
            conn.execute("""UPDATE ledger_entries SET kind='credit', bank='HDFC Bank', method='upi'""")
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])


class FoundByTheSandboxTests(BankAlertBase):
    """Found by `python -m scripts.demo_money` (23 Nov 2026)."""

    def test_an_investing_app_order_is_never_spending(self):
        case = json.loads((Path(__file__).resolve().parent.parent / 'fixtures' / 'investment_apps_benchmark'
                           / 'emails.json').read_text(encoding='utf-8'))
        order = next(item for item in case if item['id'] == 'coin-order')
        self.seed('coin-order', body=order['body'], sender=order['sender'], subject=order['subject'])
        self.scan(None)
        entry = self.book().get('coin-order')
        if entry is not None:
            self.assertEqual((entry['kind'], entry['status']), ('investment', 'not_counted'))

    def test_money_received_never_gets_a_spending_category_and_a_labelled_amount_is_proved(self):
        self.alert('icici-salary')
        self.alert('sbi-debit-card-table')
        self.run_scan()
        book = self.book()
        self.assertNotEqual(book['icici-salary']['category'], 'paid_to_person')
        self.assertEqual((book['sbi-debit-card-table']['status'], book['sbi-debit-card-table']['reason']), ('counted', 'spent'))
