"""The Money book: every row gets one decision, and every total is the sum of
the rows it lists. Cases come from the 20 Nov 2026 review of real stored
rows (MONEY-01..08), re-created here with synthetic text."""
from datetime import date
import random
import unittest

from src.database import connection
from src.ledger import cancellation_notice, extract_by_rules, is_transaction
from src.ledger_store import ledger_summary, list_entries, subscriptions
from src.money_book import (REASONS, add_period, build_book, canonical_merchant, month_calculation,
                            monthly_share)
from tests.test_ledger import A, ORIGIN, ApiBase, LedgerBase

ME = 'me@example.test'
_ids = iter(range(1, 10 ** 6))


def row(merchant='Shop', amount=50000, day='2026-10-10', kind='purchase', evidence=None, body='', subject='',
        sender='Shop <billing@shop.example>', email_id=None, period=None, renews_on=None, corrected=0):
    entry_id = next(_ids)
    return {'entry_id': entry_id, 'email_id': email_id or f'e-{entry_id}', 'kind': kind, 'amount_minor': amount,
            'currency': 'INR', 'merchant': merchant, 'occurred_at': day + 'T09:00:00.000000Z',
            'renews_on': renews_on, 'period': period,
            'evidence': f'Paid Rs {amount // 100}' if evidence is None else evidence,
            'source': 'local', 'revision': 0, 'user_corrected': corrected, 'sender': sender, 'subject': subject,
            'body': body}


def decided(rows, **kwargs):
    kwargs.setdefault('today', date(2026, 11, 20))
    kwargs.setdefault('account_address', ME)
    book = build_book(rows, **kwargs)
    return book, {entry['entry_id']: (entry['status'], entry['reason']) for entry in book.entries}


class MerchantTests(unittest.TestCase):
    def test_one_company_one_name_but_real_names_kept(self):
        # MONEY-02: "Canva", "Canva Pty Ltd" and "EB Canva" were three merchants.
        for name in ('Canva', 'Canva Pty Ltd', 'EB Canva', 'EB *CANVA', 'CANVA PTY. LTD.'):
            self.assertEqual(canonical_merchant(name), 'Canva', name)
        self.assertEqual(canonical_merchant('Anthropic, PBC'), 'Anthropic')
        self.assertEqual(canonical_merchant('Bank of India'), 'Bank of India')
        self.assertEqual(canonical_merchant('Amazon Web Services'), 'Amazon Web Services')

    def test_mail_you_sent_never_makes_you_the_merchant(self):
        # MONEY-05: the account owner's own name was shown as a merchant.
        book, status = decided([row(merchant='Test Owner', sender='Test Owner <me@example.test>')])
        self.assertEqual(book.entries[0]['merchant_display'], 'Unknown merchant')
        self.assertEqual(status[book.entries[0]['entry_id']], ('needs_check', 'from_you'))
        self.assertEqual(extract_by_rules('Me <me@example.test>', 'Fwd', 'Refund of Rs 1,299 processed',
                                          date(2026, 10, 1), ME)['merchant'], 'Unknown merchant')


class DuplicateTests(unittest.TestCase):
    def test_a_copy_needs_proof_and_a_second_order_is_kept(self):
        # MONEY-01: copies of one payment were counted twice. A copy shares an
        # order number or is the same email word for word; different numbers
        # are two real payments; without proof either way, you decide.
        same_ref = [row(body='Order ID: 405-1111 paid Rs 470'), row(body='Reminder. Order ID: 405-1111 paid Rs 470')]
        other_ref = [row(body='Order ID: 405-1111'), row(body='Order ID: 405-2222')]
        identical = [row(subject='Bill', body='Pay Rs 470'), row(subject='Bill', body='Pay Rs 470')]
        unknown = [row(body='Thanks for your order'), row(body='Your order is on its way')]
        for rows, expected in ((same_ref, ('not_counted', 'duplicate')), (other_ref, ('counted', 'spent')),
                               (identical, ('not_counted', 'duplicate')), (unknown, ('needs_check', 'possible_duplicate'))):
            book, status = decided(rows)
            self.assertEqual(status[rows[0]['entry_id']], ('counted', 'spent'))
            self.assertEqual(status[rows[1]['entry_id']], expected)
        years = [row(body='Receipt 2026. Thanks'), row(body='Receipt 2026. Order on its way')]
        self.assertEqual(decided(years)[1][years[1]['entry_id']], ('needs_check', 'possible_duplicate'))
        far = [row(day='2026-10-01', body='x'), row(day='2026-10-05', body='x')]
        self.assertEqual(decided(far)[1][far[1]['entry_id']], ('counted', 'spent'))

    def test_a_bill_sent_twice_is_due_once(self):
        bills = [row(kind='bill', amount=1250000, subject='Invoice', body='Please pay Rs 12,500'),
                 row(kind='bill', amount=1250000, subject='Invoice', body='Please pay Rs 12,500')]
        book, status = decided(bills)
        self.assertEqual(status[bills[1]['entry_id']], ('not_counted', 'duplicate'))
        # A bill counts when it arrives (decided 23 Nov 2026), and only once.
        self.assertEqual(status[bills[0]['entry_id']], ('counted', 'spent'))
        self.assertEqual(month_calculation(book.entries, 'INR')['spent']['amount_minor'], 1250000)

    def test_a_bill_counts_once_with_its_payment_and_a_card_statement_never(self):
        rows = [row('Tata Power', 184000, kind='bill', subject='Electricity bill', body='Amount payable Rs 1,840 by 20 Nov'),
                row('Tata Power', 184000, subject='Payment received', body='Payment of Rs 1,840 received. Thank you.'),
                row('HDFC Bank', 845000, kind='bill', subject='Your HDFC Bank Credit Card statement',
                    body='Your credit card statement is ready. Total Amount Due: Rs. 8,450.00')]
        book, status = decided(rows)
        self.assertEqual(status[rows[0]['entry_id']], ('counted', 'spent'))
        self.assertEqual(status[rows[1]['entry_id']], ('not_counted', 'pays_bill'))
        self.assertEqual(status[rows[2]['entry_id']], ('not_counted', 'card_statement'))
        self.assertEqual(month_calculation(book.entries, 'INR')['spent']['amount_minor'], 184000)

    def test_a_payment_confirmation_read_as_a_bill_still_settles_the_bill(self):
        # Found in use: the AI called "We have received your payment" a bill,
        # so the payment looked like a second copy of the bill.
        rows = [row('Tata Power', 184000, kind='bill', subject='Your Tata Power electricity bill',
                    evidence='Bill amount: Rs 1,840', body='Bill amount: Rs 1,840. Due date: 20 December 2026.'),
                row('Tata Power', 184000, kind='bill', subject='Payment received - Tata Power',
                    evidence='We have received your payment of Rs 1,840 towards your Tata',
                    body='Thank you. We have received your payment of Rs 1,840 towards your bill.')]
        book, status = decided(rows)
        self.assertEqual(status[rows[0]['entry_id']], ('counted', 'spent'))
        self.assertEqual(status[rows[1]['entry_id']], ('not_counted', 'pays_bill'))
        self.assertEqual(month_calculation(book.entries, 'INR')['spent']['amount_minor'], 184000)

    def test_a_new_bill_that_mentions_the_last_payment_is_still_a_bill(self):
        rows = [row('Tata Power', 210000, kind='bill', subject='Your December electricity bill',
                    evidence='Bill amount: Rs 2,100',
                    body='Bill amount: Rs 2,100. Last payment received: Rs 1,840 on 2 Nov. Thank you for your payment.')]
        book, status = decided(rows)
        self.assertEqual((book.entries[0]['kind'], status[rows[0]['entry_id']]), ('bill', ('counted', 'spent')))


class NotSpendingTests(unittest.TestCase):
    def test_card_checks_pair_with_their_own_refund(self):
        # MONEY-02/03: two ₹1 checks, each refunded, were "subscriptions".
        rows = [row('EB Canva', 100, kind='subscription', body='Canva order code paAAA1X'),
                row('Canva', 100, body='Canva order code paBBB2Y'),
                row('Canva', 100, kind='refund', body='Refund. Canva order code paBBB2Y'),
                row('Canva', 100, kind='refund', body='Refund. Canva order code paAAA1X')]
        book, status = decided(rows)
        self.assertTrue(all(value == ('not_counted', 'card_check') for value in status.values()))
        pairs = {entry['entry_id']: entry['related_to'] for entry in book.entries}
        self.assertEqual(pairs[rows[0]['entry_id']], rows[3]['entry_id'])
        self.assertEqual(pairs[rows[1]['entry_id']], rows[2]['entry_id'])
        lone = [row('Canva', 100, body='code 1')]
        self.assertEqual(decided(lone)[1][lone[0]['entry_id']], ('counted', 'spent'))  # never refunded: real money

    def test_a_price_notice_is_not_a_charge(self):
        # MONEY-03: "will renew at the standard rate of ₹1,999" was counted
        # beside the real (lower, discounted) charge.
        notice = row('OpenAI', 199900, kind='subscription', period='monthly',
                     evidence='Your subscription will automatically renew at the standard rate of ₹1,999/month')
        charge = row('OpenAI', 154321, kind='subscription', period='monthly', evidence='Plus plan ₹1543.21 paid')
        book, status = decided([notice, charge])
        self.assertEqual(status[notice['entry_id']], ('not_counted', 'price_notice'))
        self.assertEqual(status[charge['entry_id']], ('counted', 'spent'))

    def test_declined_payments_and_investments_are_not_spending(self):
        # MONEY-04: mutual-fund allotments were refunds; declined payments were bills.
        declined = row('Google Play', 195000, kind='bill', subject='Payment declined',
                       body='Your payment from UPI was declined. Amount Due ₹1,950.00')
        fund = row('Example Capital Mutual Fund', 50000, kind='refund',
                   body='12.5 units have been allotted for your Purchase request')
        corrected = row('Example Capital Mutual Fund', 50000, kind='purchase', corrected=1,
                        body='12.5 units have been allotted for your Purchase request')
        book, status = decided([declined, fund, corrected])
        self.assertEqual(status[declined['entry_id']], ('not_counted', 'failed'))
        self.assertEqual(status[fund['entry_id']], ('not_counted', 'investment'))
        self.assertEqual(status[corrected['entry_id']], ('counted', 'spent'))  # your kind is never second-guessed
        self.assertFalse(is_transaction('Payment declined', 'Your payment from UPI was declined. Amount due Rs 1,950'))
        self.assertEqual(extract_by_rules('CAMS <x@camsonline.com>', 'Allotment', '37.8 units have been allotted '
                                          'for your purchase of Rs. 833.00', date(2026, 9, 23))['kind'], 'investment')

    def test_a_quote_must_show_its_amount(self):
        rows = [row(amount=83300, evidence='Thank you for your purchase')]
        self.assertEqual(decided(rows)[1][rows[0]['entry_id']], ('needs_check', 'unquoted'))

    def test_your_decisions_win_and_undo(self):
        rows = [row(body='a'), row(body='b'), row(kind='bill')]
        decisions = {('entry', rows[0]['email_id']): 'exclude', ('entry', rows[1]['email_id']): 'count'}
        book, status = decided(rows, decisions=decisions)
        self.assertEqual(status[rows[0]['entry_id']], ('not_counted', 'excluded_by_you'))
        self.assertEqual(status[rows[1]['entry_id']], ('counted', 'spent'))
        self.assertEqual(decided(rows)[1][rows[1]['entry_id']], ('needs_check', 'possible_duplicate'))


class InvariantTests(unittest.TestCase):
    def test_every_total_is_the_sum_of_its_listed_rows_and_nothing_is_lost(self):
        """2,000 random mixed months: spent + refunds + every left-out bucket
        equals the sum of all rows, and spent equals the counted rows listed."""
        generator = random.Random(20261120)
        kinds = ('purchase', 'subscription', 'refund', 'bill', 'debit', 'investment', 'transfer')
        for _ in range(2000):
            rows = [row(generator.choice(['A', 'B', 'Canva', 'EB Canva']), generator.choice([100, 47000, 64900, 1999]),
                        f'2026-10-{generator.randint(1, 28):02d}', generator.choice(kinds),
                        body=generator.choice(['', 'Order ID: 11111', 'Order ID: 22222', 'units have been allotted']),
                        sender=generator.choice(['S <s@shop.example>', 'Me <me@example.test>']),
                        evidence=generator.choice([None, 'no number here']))
                    for _ in range(generator.randint(1, 12))]
            decisions = {('entry', item['email_id']): generator.choice(['count', 'exclude'])
                         for item in rows if generator.random() < 0.2}
            book = build_book(rows, decisions=decisions, account_address=ME, today=date(2026, 11, 20))
            calc = month_calculation(book.entries, 'INR')
            spent = [entry for entry in book.entries if entry['status'] == 'counted' and entry['reason'] == 'spent']
            self.assertEqual(calc['spent']['amount_minor'], sum(entry['amount_minor'] for entry in spent))
            self.assertEqual(calc['spent']['amount_minor'] + calc['refunds']['amount_minor']
                             + sum(item['amount_minor'] for item in calc['not_counted']),
                             sum(item['amount_minor'] for item in rows))
            self.assertEqual(len(book.entries), len(rows))
            self.assertTrue(all(entry['reason'] in REASONS for entry in book.entries))
            self.assertTrue(all(isinstance(entry['amount_minor'], int) for entry in book.entries))


class SubscriptionStatusTests(unittest.TestCase):
    def series(self, merchant, days, amount=64900, **kwargs):
        return [row(merchant, amount, day, kind='subscription', period='monthly', **kwargs) for day in days]

    def test_active_ended_and_cancelled_by_email(self):
        # MONEY-06: cancelled subscriptions stayed in the monthly total forever.
        active = self.series('Netflix', ['2026-10-05', '2026-11-05'])
        ended = self.series('OpenAI', ['2026-09-23'])
        cancelled = self.series('Spotify', ['2026-11-01'], sender='Spotify <no-reply@spotify.com>')
        notice = {'email_id': 'n-1', 'merchant': 'Spotify', 'sender_domain': 'spotify.com',
                  'occurred_at': '2026-11-03T09:00:00.000000Z', 'evidence': 'Your subscription has been cancelled'}
        old_notice = {**notice, 'email_id': 'n-0', 'occurred_at': '2026-10-01T09:00:00.000000Z'}
        book, _ = decided(active + ended + cancelled, events=[notice])
        found = {item['merchant']: item for item in book.subscriptions}
        self.assertEqual((found['Netflix']['status'], found['Netflix']['renews_on']), ('active', '2026-12-05'))
        self.assertEqual(found['OpenAI']['status'], 'ended')
        self.assertEqual((found['Spotify']['status'], found['Spotify']['cancel_email_id']), ('cancelled', 'n-1'))
        self.assertEqual([item['counted_monthly_minor'] for item in book.subscriptions], [64900, 0, 0])
        # A cancellation before the last charge was undone by that charge.
        book, _ = decided(cancelled, events=[old_notice])
        self.assertEqual(book.subscriptions[0]['status'], 'active')

    def test_your_choice_overrides_and_only_active_ones_cost(self):
        rows = self.series('Netflix', ['2026-11-05']) + self.series('OpenAI', ['2026-09-23'])
        decisions = {('subscription', 'netflix|INR'): 'cancelled', ('subscription', 'openai|INR'): 'active'}
        book, _ = decided(rows, decisions=decisions)
        found = {item['merchant']: item for item in book.subscriptions}
        self.assertEqual((found['Netflix']['status'], found['Netflix']['counted_monthly_minor']), ('cancelled', 0))
        self.assertEqual(found['OpenAI']['status'], 'active')
        self.assertGreaterEqual(found['OpenAI']['renews_on'], '2026-11-20')
        removed = decided(rows, decisions={('subscription', 'netflix|INR'): 'not_subscription'})[0].subscriptions
        self.assertEqual({item['merchant']: item['status'] for item in removed}['Netflix'], 'removed')

    def test_repeat_orders_at_different_prices_are_not_a_subscription(self):
        orders = [row('Swiggy', amount, day) for amount, day in ((47000, '2026-08-01'), (31000, '2026-09-01'),
                                                                 (52000, '2026-10-01'))]
        self.assertEqual(decided(orders)[0].subscriptions, [])
        same = [row('Gym', 150000, day) for day in ('2026-09-01', '2026-10-01', '2026-11-01')]
        self.assertEqual(decided(same)[0].subscriptions[0]['basis'], 'repeated charges')

    def test_exact_money_arithmetic(self):
        self.assertEqual(monthly_share(149900, 'yearly'), 12492)   # 12491.67 rounds up to the paisa
        self.assertEqual(monthly_share(120000, 'yearly'), 10000)
        self.assertEqual(monthly_share(30000, 'quarterly'), 10000)
        self.assertEqual(monthly_share(10000, 'weekly'), 43333)     # 52 weeks / 12 months
        self.assertEqual(add_period(date(2026, 1, 31), 'monthly'), date(2026, 2, 28))
        self.assertEqual(add_period(date(2028, 1, 31), 'monthly'), date(2028, 2, 29))
        self.assertEqual(add_period(date(2026, 12, 15), 'monthly'), date(2027, 1, 15))

    def test_cancellation_notices_must_say_it_is_done(self):
        self.assertEqual(cancellation_notice('Cancelled', 'Your membership has been cancelled. Thanks.'),
                         'Your membership has been cancelled')
        self.assertIsNone(cancellation_notice('Payment issue', 'Your subscription will be cancelled if you do not pay.'))


class StoreTests(LedgerBase):
    def test_scan_records_cancellations_and_forgets_rows_that_are_no_longer_payments(self):
        self.seed('cancel', subject='Subscription cancelled', sender='Netflix <info@netflix.com>',
                  body='Your Netflix subscription has been cancelled. You can rejoin any time.')
        self.seed('declined', subject='Payment declined', body='Your payment of Rs 649 was declined.')
        self.seed('kept', subject='Payment declined', body='Your payment of Rs 649 was declined.')
        with connection(self.settings.db_path) as conn:
            for email_id, corrected in (('declined', 0), ('kept', 1)):
                conn.execute("""INSERT INTO ledger_entries(account_id,email_id,kind,amount_minor,currency,merchant,
                                    occurred_at,evidence,source,extraction_version,user_corrected,created_at,updated_at)
                                VALUES (?,?,'bill',64900,'INR','Shop','2026-09-01T08:00:00.000000Z','Rs 649','local',
                                        'ledger-v1',?,'x','x')""", (A, email_id, corrected))
        counts = self.scan(extract=None)
        with connection(self.settings.db_path) as conn:
            events = conn.execute('SELECT email_id,merchant,sender_domain FROM ledger_events').fetchall()
            self.assertEqual([tuple(item) for item in events], [('cancel', 'Netflix', 'netflix.com')])
        self.assertEqual(counts['cancellations'], 1)
        self.assertEqual([item['email_id'] for item in self.entries()], ['kept'])  # your correction survives

    def test_summary_lists_its_working(self):
        self.seed('a', body='Order ID: 1001. Order total: Rs 470')
        self.seed('b', body='Order ID: 1001. Order total: Rs 470', created_at='2026-09-01T09:00:00.000000Z',
                  subject='Your Swiggy order (copy)')
        self.seed('c', body='Order ID: 2002. Order total: Rs 300', created_at='2026-09-02T09:00:00.000000Z')
        self.scan(extract=None)
        with connection(self.settings.db_path) as conn:
            summary = ledger_summary(conn, A, '2026-09')
            counted, total = list_entries(conn, A, month='2026-09', status='counted')
            left_out, _ = list_entries(conn, A, month='2026-09', status='not_counted')
        self.assertEqual(summary['totals']['INR']['spent_minor'], 77000)
        self.assertEqual(summary['calculation']['spent'], {'count': 2, 'amount_minor': 77000})
        self.assertEqual(sum(item['amount_minor'] for item in counted), 77000)
        self.assertEqual([(item['email_id'], item['reason']) for item in left_out], [('b', 'duplicate')])
        self.assertEqual(summary['calculation']['not_counted'][0]['reason'], 'duplicate')


class DecisionApiTests(ApiBase):
    def test_decide_recalculate_undo_and_purge(self):
        self.seed('m-1')
        self.seed('m-2', created_at='2026-09-01T09:00:00.000000Z', subject='Order update', body='Order total: Rs 265')
        self.scan(extract=None)
        client = self.client_for(self.settings)
        spent = lambda: client.get('/ledger/summary?month=2026-09').json()['totals']['INR']['spent_minor']
        needs = client.get('/ledger/entries?month=2026-09&status=needs_check').json()['entries']
        self.assertEqual([(item['email_id'], item['reason']) for item in needs], [('m-2', 'possible_duplicate')])
        self.assertEqual(spent(), 26500)
        put = lambda body: client.put('/ledger/decisions', json=body)
        self.assertEqual(put({'target': 'entry', 'key': 'm-2', 'decision': 'count'}).status_code, 200)
        self.assertEqual(spent(), 53000)
        self.assertEqual(put({'target': 'entry', 'key': 'm-1', 'decision': 'exclude'}).status_code, 200)
        self.assertEqual(spent(), 26500)
        undo = put({'target': 'entry', 'key': 'm-1', 'decision': None})
        self.assertEqual((undo.status_code, undo.json()['message']), (200, 'Undone. Totals recalculated.'))
        self.assertEqual(spent(), 53000)
        self.assertEqual(put({'target': 'entry', 'key': 'm-1', 'decision': 'cancelled'}).status_code, 422)
        self.assertEqual(put({'target': 'entry', 'key': 'nope', 'decision': 'count'}).status_code, 404)
        self.assertEqual(put({'target': 'subscription', 'key': 'nope|INR', 'decision': 'cancelled'}).status_code, 404)
        self.assertEqual(client.get('/ledger/entries?status=bogus').status_code, 422)
        with connection(self.settings.db_path) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM ledger_decisions').fetchone()[0], 1)
        manager = self.connected()
        token, _ = manager.open_session()
        browser, _ = manager.session(token)
        from unittest.mock import Mock
        manager.purge(browser, Mock())
        with connection(self.settings.db_path) as conn:
            for table in ('ledger_decisions', 'ledger_events', 'ledger_entries'):
                self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0, table)

    def test_the_browser_may_send_money_decisions_and_read_an_export_name(self):
        # REGRESSION (found while building the export): PUT was missing from
        # the CORS methods, so the real browser blocked every Money decision
        # before it reached the API; the mocked browser tests could not see it.
        client = self.client_for(self.settings)
        preflight = client.options('/ledger/decisions', headers={'Origin': ORIGIN, 'Access-Control-Request-Method': 'PUT',
                                                                 'Access-Control-Request-Headers': 'content-type,x-csrf-token'})
        self.assertEqual(preflight.status_code, 200)
        self.assertIn('PUT', preflight.headers['access-control-allow-methods'])
        self.seed('m-1')
        self.scan(extract=None)
        export = client.get('/ledger/export.csv', headers={'Origin': ORIGIN})
        self.assertIn('content-disposition', export.headers['access-control-expose-headers'].casefold())

    def test_a_subscription_can_be_cancelled_and_restored(self):
        for index, day in enumerate(('2026-09-05', '2026-10-05')):
            self.seed(f'n-{index}', sender='Netflix <info@netflix.com>', subject='Netflix receipt',
                      body=f'Your subscription renews every month. Order ID: 77{index}. Amount charged: Rs 649',
                      created_at=day + 'T08:00:00.000000Z')
        self.scan(extract=None)
        client = self.client_for(self.settings)
        with connection(self.settings.db_path) as conn:
            found = subscriptions(conn, A, today=date(2026, 10, 20))['subscriptions']
        self.assertEqual([(item['key'], item['status']) for item in found], [('netflix|INR', 'active')])
        self.assertEqual(client.put('/ledger/decisions', json={'target': 'subscription', 'key': 'netflix|INR',
                                                                'decision': 'cancelled'}).status_code, 200)
        with connection(self.settings.db_path) as conn:
            result = subscriptions(conn, A, today=date(2026, 10, 20))
        self.assertEqual((result['subscriptions'][0]['status'], result['totals']), ('cancelled', []))
        self.assertEqual(client.put('/ledger/decisions', json={'target': 'subscription', 'key': 'netflix|INR',
                                                                'decision': None}).status_code, 200)


if __name__ == '__main__':
    unittest.main()
