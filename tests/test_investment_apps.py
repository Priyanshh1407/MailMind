"""The generic investing-app reader (all emails synthetic)."""
import unittest

from scripts.evaluate_investment_apps import load, outcome, score
from src.investments import parse_app, parse_mail, reconcile


def mail(email_id, body, sender='Groww <noreply@groww.in>', subject='SIP installment successful', auth='pass'):
    return {'email_id': email_id, 'sender': sender, 'subject': subject, 'body': body, 'auth_spf': auth,
            'auth_dmarc': auth}


class BenchmarkTest(unittest.TestCase):
    def test_every_case_both_splits(self):
        every = load()
        self.assertEqual(len(every), 16)
        for split in ('tuning', 'held_out'):
            totals, mismatches = score([case for case in every if case['split'] == split], every)
            self.assertEqual(mismatches, [], split)
            self.assertEqual((totals['false_counted'], totals['wrong_amount'], totals['missed']), (0, 0, 0))

    def test_an_app_and_the_fund_house_confirming_one_installment_count_it_once(self):
        result, lines = outcome(load())
        both = [line for line in lines if {proof['email_id'] for proof in line.proofs}
                == {'groww-sip-allotted', 'fundhouse-same-installment'}]
        self.assertEqual(len(both), 1)


class NeverCountedTest(unittest.TestCase):
    def test_orders_redemptions_and_offers_are_not_purchases(self):
        for body in ('Your SIP order of ₹500 for Axis Bluechip Fund Direct Growth has been placed. Order ID: 1234567',
                     'Your redemption of 5.000 units of HDFC Liquid Fund Direct Growth for ₹25,012.40 has been processed.',
                     'Start a SIP of ₹500 in the best Fund today. Returns up to 32%.'):
            self.assertEqual(parse_app('x', 's', body, 'platform'), (None, None), body)

    def test_units_times_nav_must_equal_the_amount(self):
        item, problem = parse_app('x', 's', 'Your SIP installment of ₹2,000.00 for Quant Small Cap Fund Direct Growth '
                                  'has been processed.\nUnits allotted: 9.000\nNAV: ₹250.1000 (as on 08 Nov 2026)', 'platform')
        self.assertIsNone(item)
        self.assertIn('does not equal units x NAV', problem)

    def test_an_amount_without_units_and_nav_is_listed_not_added(self):
        item, _ = parse_app('x', 's', 'Your investment of ₹2,000 in Mirae Asset Large Cap Fund Direct Growth was '
                            'successful on 08 Nov 2026.', 'platform')
        self.assertIsNotNone(item)
        self.assertIsNone(item.check)  # unproved: the Investments view lists it, Invested does not add it

    def test_a_spoofed_app_email_is_reported_never_counted(self):
        parsed = parse_mail([mail('s1', 'Your SIP installment of ₹5,000.00 for Bonus Growth Fund has been processed.\n'
                                  'Units allotted: 50.000\nNAV: ₹100.0000 (as on 15 Nov 2026)', auth='fail')])
        self.assertEqual(parsed.installments, [])
        self.assertEqual([email_id for email_id, *_ in parsed.problems], ['s1'])

    def test_the_same_email_saved_twice_is_one_installment(self):
        body = ('Hi,\nYour SIP installment of ₹1,000.00 for Parag Parikh Flexi Cap Fund Direct Growth has been processed.\n'
                'Units allotted: 11.873\nNAV: ₹84.2245 (as on 05 Nov 2026)\nAmount: ₹1,000.00')
        lines = reconcile(parse_mail([mail('a', body), mail('b', body)]))
        self.assertEqual(len(lines), 1)
        self.assertEqual({proof['email_id'] for proof in lines[0].proofs}, {'a', 'b'})


if __name__ == '__main__':
    unittest.main()
