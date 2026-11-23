"""The bank-alert reader: one reader for every bank (all emails synthetic)."""
from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from src.bank_alerts import alert_gate, bank_of, read_alert, sentences

FIXTURES = Path(__file__).resolve().parent.parent / 'fixtures' / 'bank_alerts_benchmark' / 'emails.json'
RECEIVED = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)
PASS = {'spf': 'pass', 'dkim': 'pass', 'dmarc': 'pass'}
HDFC = 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>'


def read(body, sender=HDFC, subject='Alert', auth=PASS, received=RECEIVED):
    return read_alert(sender, subject, body, received, auth)


class BenchmarkTest(unittest.TestCase):
    """Every case of the frozen benchmark, both splits (scripts.evaluate_bank_alerts
    prints the same numbers)."""

    def test_every_case_reads_as_written(self):
        from scripts.evaluate_bank_alerts import load, score
        for split in ('tuning', 'held_out'):
            totals, mismatches = score([case for case in load() if case['split'] == split])
            self.assertEqual(mismatches, [], split)
            self.assertEqual((totals['wrong_amount'], totals['wrong_direction'], totals['in_read_as_out']), (0, 0, 0))

    def test_the_benchmark_is_the_frozen_one(self):
        cases = json.loads(FIXTURES.read_text(encoding='utf-8'))
        self.assertEqual(len(cases), 44)
        self.assertEqual({case['split'] for case in cases}, {'tuning', 'held_out'})
        held_banks = {bank_of(case['sender']) for case in cases if case['split'] == 'held_out'}
        tuning_banks = {bank_of(case['sender']) for case in cases if case['split'] == 'tuning'}
        self.assertEqual(tuning_banks, {'HDFC Bank', 'ICICI Bank'})
        self.assertFalse(held_banks & tuning_banks)


class SenderTest(unittest.TestCase):
    def test_banks_by_domain_including_any_bank_in_domain(self):
        self.assertEqual(bank_of('Alerts <alerts@hdfcbank.bank.in>'), 'HDFC Bank')
        self.assertEqual(bank_of('x <noreply@mail.sbicard.com>'), 'SBI Card')
        self.assertEqual(bank_of('x <alerts@newbank.bank.in>'), 'Newbank Bank')  # only banks can register .bank.in

    def test_the_display_name_and_lookalike_domains_prove_nothing(self):
        self.assertIsNone(bank_of('HDFC Bank <alerts@gmail.com>'))
        self.assertIsNone(bank_of('HDFC Bank <alerts@hdfc-bank-secure.com>'))
        self.assertIsNone(bank_of('ICICI <alerts@icicibank.com.example.net>'))

    def test_a_failed_sender_check_is_read_but_marked(self):
        reading = read('Rs.100.00 is debited from your account ending 1234 towards VPA a@b (SHOP) on 18-11-26.',
                       auth={'spf': 'fail', 'dmarc': 'fail'})
        self.assertFalse(reading.sender_verified)
        self.assertTrue(read('Rs.100.00 is debited from your account ending 1234 on 18-11-26.', auth=None).sender_verified)


class NeverGuessTest(unittest.TestCase):
    def test_helpline_numbers_and_banners_are_never_amounts(self):
        body = ('Go big with 10,000+ offers\nDear Customer,\nYour UPI PIN was changed.\n'
                'If you did not authorize this transaction, please call 1800 258 6161.')
        self.assertIsNone(read(body))

    def test_offers_balances_and_statements_are_not_alerts(self):
        self.assertEqual(alert_gate(HDFC, 'Offer', 'Get a pre-approved loan of up to Rs.5,00,000. Apply now.')[1], 'offer')
        self.assertIsNotNone(alert_gate(HDFC, 'Balance', 'Your available balance is Rs. 5,000.00 as of today.')[1])
        self.assertIsNotNone(alert_gate(HDFC, 'Statement', 'Total Amount Due: Rs. 8,450.00\nMinimum Amount Due: Rs. 430.00')[1])

    def test_two_different_payments_in_one_sentence_are_never_split_by_guessing(self):
        reading = read('Rs.100.00 and Rs.250.00 were debited from your account ending 1234 on 18-11-26.')
        self.assertIsNone(reading.amount_minor)
        self.assertIn('amount', reading.missing)

    def test_the_balance_and_limit_are_never_the_payment(self):
        reading = read('Your Credit Card XX5521 has been used for a transaction of INR 2,349.00 on Nov 12, 2026 '
                       'at 18:42:10, available limit INR 47,651.00.', sender='x <cards@icicibank.com>')
        self.assertEqual(reading.amount_minor, 234900)

    def test_a_status_the_reader_does_not_know_never_becomes_a_spend(self):
        body = ('Transaction Amount\nINR 640\nMerchant Name\nUBER\nAxis Bank Credit Card No.\nXX8818\n'
                'Transaction Status\nON HOLD')
        reading = read(body, sender='Axis <alerts@axisbank.com>')
        self.assertIn('direction', reading.missing)

    def test_declined_and_reversed_are_never_spending(self):
        self.assertEqual(read('Your transaction of Rs.2,000.00 at AMAZON was declined.').direction, 'declined')
        reading = read('A transaction reversal of Rs. 299.00 has been initiated to your HDFC Bank Credit Card ending 7710.')
        self.assertEqual((reading.direction, reading.refund), ('in', True))

    def test_a_date_far_from_arrival_is_not_trusted(self):
        reading = read('Rs.100.00 is debited from your account ending 1234 towards VPA a@b (SHOP) on 18-01-24.')
        self.assertFalse(reading.day_from_email)  # two years before the email arrived: the arrival date is used

    def test_a_payment_address_is_never_the_account(self):
        reading = read('Rs.475.00 is debited from your account ending 4821 towards VPA ********01-1@nyes (A B) on 24-10-26.')
        self.assertEqual(reading.account, '4821')
        self.assertEqual(reading.payee_address, '********01-1@nyes')


class TextTest(unittest.TestCase):
    def test_sentences_keep_abbreviations_together(self):
        self.assertEqual(sentences('INR 5.00 credited to A/c no. XX9702 on 16-11-26. Info: NEFT/AB12/X.'),
                         ['INR 5.00 credited to A/c no. XX9702 on 16-11-26.', 'Info: NEFT/AB12/X.'])


if __name__ == '__main__':
    unittest.main()
