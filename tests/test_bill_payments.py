"""A bill and the email confirming it was paid count once, whatever the
reader called the confirmation, and every look-alike stays what it is.
Found in manual testing: the AI read "We have received your payment" as a
second bill, so the payment looked like a duplicate of the bill.
Every email here is synthetic."""
import re
import unittest

from src.database import connection
from src.ledger_store import ledger_summary, load_book, review_queue
from src.money_book import confirms_payment, month_calculation
from tests.test_ledger import A, LedgerBase
from tests.test_money_book import decided, row

BILL = dict(kind='bill', subject='Your Tata Power electricity bill', evidence='Bill amount: Rs 1,840',
            body='Bill amount: Rs 1,840. Due date: 20 December 2026.')


def bill(day='2026-11-02', **overrides):
    return row('Tata Power', 184000, day=day, **{**BILL, **overrides})


def paid(subject, evidence, *, kind='bill', merchant='Tata Power', day='2026-11-05', amount=184000, **extra):
    return row(merchant, amount, day=day, kind=kind, subject=subject, evidence=evidence, body=evidence, **extra)


def spent(book):
    return month_calculation(book.entries, 'INR')['spent']['amount_minor']


# (subject, quoted sentence): ways billers say "you paid", each read as a bill.
CONFIRMATIONS = (
    ('Payment received - Tata Power', 'We have received your payment of Rs 1,840 towards your Tata'),
    ('Payment successful', 'Your payment of Rs 1,840 was successful.'),
    ('Thank you for your payment', 'Thank you for your payment of Rs 1,840.'),
    ('Bill paid', 'Your electricity bill of Rs 1,840 has been paid.'),
    ('Receipt', 'Payment of Rs 1,840 has been received for consumer number 1100223344.'),
    ('Transaction update', 'You have paid Rs 1,840 towards your electricity bill.'),
    ('Payment confirmation', 'Rs 1,840 paid successfully on 5 Nov.'),
    ('Your Tata Power payment', 'Payment of Rs 1,840 is confirmed.'),
    ('Dues cleared', 'Your dues of Rs 1,840 are paid. Thanks for your payment.'),
)

# (subject, quoted sentence): bills and notices that only mention paying.
STILL_BILLS = (
    ('Your December electricity bill', 'Bill amount: Rs 1,840'),
    ('Thanks for your payment! Here is your new bill', 'Bill amount: Rs 1,840. Due date: 20 December.'),
    ('Payment due soon', 'Payment due on 20 December: Rs 1,840.'),
    ('Reminder', 'Please pay Rs 1,840 by 20 December to avoid a late fee.'),
    ('Your payment is pending', 'Your payment of Rs 1,840 is pending.'),
    ('Auto-pay scheduled', 'Rs 1,840 will be debited on 20 December. Amount payable: Rs 1,840.'),
    ('Pay now', 'Pay now: outstanding amount Rs 1,840.'),
)


class WhatAConfirmationIsTests(unittest.TestCase):
    def test_every_way_of_saying_you_paid_is_a_payment(self):
        for subject, evidence in CONFIRMATIONS:
            with self.subTest(subject=subject):
                self.assertTrue(confirms_payment({'subject': subject, 'evidence': evidence, 'body': evidence}))

    def test_bills_and_reminders_that_mention_paying_stay_bills(self):
        for subject, evidence in STILL_BILLS:
            with self.subTest(subject=subject):
                self.assertFalse(confirms_payment({'subject': subject, 'evidence': evidence, 'body': evidence}))

    def test_a_card_statement_that_thanks_you_for_a_payment_is_never_a_payment(self):
        statement = {'subject': 'Your HDFC Bank Credit Card statement',
                     'evidence': 'Thank you for your payment. Total Amount Due: Rs. 8,450.00',
                     'body': 'Your credit card statement is ready. Thank you for your payment.'}
        self.assertFalse(confirms_payment(statement))


class BillAndPaymentTests(unittest.TestCase):
    def test_each_confirmation_settles_its_bill_and_spent_counts_once(self):
        for subject, evidence in CONFIRMATIONS:
            with self.subTest(subject=subject):
                rows = [bill(), paid(subject, evidence)]
                book, status = decided(rows)
                self.assertEqual(status[rows[0]['entry_id']], ('counted', 'spent'))
                self.assertEqual(status[rows[1]['entry_id']], ('not_counted', 'pays_bill'))
                payment = next(entry for entry in book.entries if entry['entry_id'] == rows[1]['entry_id'])
                self.assertEqual(payment['related_to'], rows[0]['entry_id'])
                self.assertEqual(spent(book), 184000)

    def test_the_same_whether_the_ai_or_the_local_rules_read_it(self):
        for kind in ('bill', 'purchase'):
            with self.subTest(kind=kind):
                rows = [bill(), paid(*CONFIRMATIONS[0], kind=kind)]
                book, status = decided(rows)
                self.assertEqual(status[rows[1]['entry_id']], ('not_counted', 'pays_bill'))
                self.assertEqual(spent(book), 184000)

    def test_a_new_bill_that_thanks_you_for_the_last_payment_is_its_own_bill(self):
        # Same amount every month: November's bill, its payment, then December's bill.
        rows = [bill(), paid(*CONFIRMATIONS[0]),
                bill(day='2026-12-02', subject='Thanks for your payment! Here is your new bill',
                     evidence='Bill amount: Rs 1,840', body='Bill amount: Rs 1,840. Due date: 20 January 2027.')]
        book, status = decided(rows)
        self.assertEqual([status[item['entry_id']] for item in rows],
                         [('counted', 'spent'), ('not_counted', 'pays_bill'), ('counted', 'spent')])

    def test_monthly_bills_of_the_same_amount_each_pair_with_their_own_payment(self):
        rows = [bill(day='2026-10-02'), paid(*CONFIRMATIONS[0], day='2026-10-06'),
                bill(day='2026-11-02'), paid(*CONFIRMATIONS[1], day='2026-11-07')]
        book, status = decided(rows)
        self.assertEqual([status[item['entry_id']][1] for item in rows], ['spent', 'pays_bill', 'spent', 'pays_bill'])
        related = {entry['entry_id']: entry['related_to'] for entry in book.entries}
        self.assertEqual(related[rows[1]['entry_id']], rows[0]['entry_id'])
        self.assertEqual(related[rows[3]['entry_id']], rows[2]['entry_id'])

    def test_a_bill_sent_twice_and_paid_once_counts_once(self):
        rows = [bill(), bill(day='2026-11-02'), paid(*CONFIRMATIONS[0])]
        book, status = decided(rows)
        self.assertEqual([status[item['entry_id']] for item in rows],
                         [('counted', 'spent'), ('not_counted', 'duplicate'), ('not_counted', 'pays_bill')])
        self.assertEqual(spent(book), 184000)

    def test_a_bank_alert_for_the_bill_is_its_payment(self):
        alert = paid('You have done a UPI txn', 'Rs.1840.00 has been debited from account 1234 to TATA POWER COMPANY LTD',
                     kind='purchase', merchant='TATA POWER COMPANY LTD')
        alert.update(bank='HDFC Bank', method='upi', sender_verified=1)
        rows = [bill(), alert]
        book, status = decided(rows)
        self.assertEqual(status[rows[1]['entry_id']], ('not_counted', 'pays_bill'))
        self.assertEqual(spent(book), 184000)

    def test_a_confirmation_with_no_bill_in_the_mailbox_is_counted_once_as_a_payment(self):
        rows = [paid(*CONFIRMATIONS[0])]
        book, status = decided(rows)
        self.assertEqual(status[rows[0]['entry_id']], ('counted', 'spent'))
        self.assertEqual((book.entries[0]['kind'], spent(book)), ('purchase', 184000))

    def test_no_pair_across_merchants_or_amounts(self):
        for payment in (paid(*CONFIRMATIONS[0], merchant='Mahanagar Gas'),
                        paid(*CONFIRMATIONS[0], amount=100000)):
            with self.subTest(merchant=payment['merchant'], amount=payment['amount_minor']):
                rows = [bill(), payment]
                _book, status = decided(rows)
                self.assertNotEqual(status[rows[1]['entry_id']][1], 'pays_bill')

    def test_a_payment_long_after_the_bill_is_not_paired(self):
        # Beyond 45 days MailMind does not guess that it settles this bill.
        rows = [bill(day='2026-09-01'), paid(*CONFIRMATIONS[0], day='2026-11-05')]
        _book, status = decided(rows)
        self.assertEqual(status[rows[1]['entry_id']], ('counted', 'spent'))

    def test_a_kind_you_set_yourself_is_kept(self):
        rows = [bill(), paid(*CONFIRMATIONS[0], corrected=1)]
        book, _status = decided(rows)
        self.assertEqual(book.entries[1]['kind'], 'bill')

    def test_a_confirmation_that_restates_the_bill_still_settles_it(self):
        rows = [bill(), paid('Payment received', 'Payment of Rs 1,840 received against amount due Rs 1,840.')]
        book, status = decided(rows)
        self.assertEqual(status[rows[1]['entry_id']], ('not_counted', 'pays_bill'))
        self.assertEqual(spent(book), 184000)

    def test_a_new_bill_quoting_the_last_payment_stays_a_bill(self):
        for evidence in ('Bill amount: Rs 2,100. Last payment received: Rs 1,840 on 2 Nov.',
                         'Previous payment of Rs 1,840 received. Amount due: Rs 2,100'):
            with self.subTest(evidence=evidence):
                self.assertFalse(confirms_payment({'subject': 'Your December bill', 'evidence': evidence, 'body': evidence}))

    def test_a_card_statement_that_thanks_you_is_still_never_added(self):
        rows = [row('HDFC Bank', 845000, kind='bill', subject='Your HDFC Bank Credit Card statement',
                    evidence='Thank you for your payment. Total Amount Due: Rs. 8,450.00',
                    body='Your credit card statement is ready. Thank you for your payment. Total Amount Due: Rs. 8,450.00')]
        book, status = decided(rows)
        self.assertEqual(status[rows[0]['entry_id']], ('not_counted', 'card_statement'))
        self.assertEqual(spent(book), 0)


class ScanTests(LedgerBase):
    """The whole path: the AI calls both emails a bill; the Money tab counts once."""

    def test_the_scan_of_a_bill_and_its_payment_counts_once_with_nothing_to_check(self):
        self.seed('bill', sender='Tata Power <billing@tatapower.example>', subject='Your Tata Power electricity bill',
                  body='Dear Customer, your bill is ready. Bill amount: Rs 1,840. Due date: 20 December 2026.',
                  created_at='2026-11-02T06:00:00.000000Z')
        self.seed('paid', sender='Tata Power <billing@tatapower.example>', subject='Payment received - Tata Power',
                  body='Thank you. We have received your payment of Rs 1,840 towards your Tata Power electricity bill.',
                  created_at='2026-11-02T06:05:00.000000Z')

        def extract(contents, recorder, guard):
            # As the AI answered in testing: both emails are a "bill".
            key = re.search(r'\[(AMOUNT_\d+)\]', contents).group(1)
            sentence = re.search(r'[^.|\n]*\[' + key + r'\][^.|\n]*', contents).group(0).strip()
            return {'kind': 'bill', 'total_ref': key, 'merchant': 'Tata Power', 'renews_on': None,
                    'period': 'none', 'evidence': sentence}, 'gemini'

        for _ in range(2):  # one cloud reading per cycle
            self.scan(extract)
        with connection(self.settings.db_path) as conn:
            book = {entry['email_id']: entry for entry in load_book(conn, A).entries}
            self.assertEqual({key: (entry['source'], entry['status'], entry['reason']) for key, entry in book.items()},
                             {'bill': ('gemini', 'counted', 'spent'), 'paid': ('gemini', 'not_counted', 'pays_bill')})
            totals = ledger_summary(conn, A, '2026-11')['totals']['INR']
            self.assertEqual((totals['spent_minor'], totals['bills_minor']), (184000, 184000))
            self.assertEqual(review_queue(conn, A)['total'], 0)


if __name__ == '__main__':
    unittest.main()
