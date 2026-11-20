"""Investment mail is never sent anywhere readable, real confirmations in Spam
are flagged, and any platform is covered through the fund houses. All mail
here is invented."""
from datetime import date
import json
import re
import unittest
from unittest.mock import Mock, patch

from src import ledger_store, llm_api
from src.database import connection
from src.investment_privacy import investment_record, sender_kind, shield
from src.investments import month_view, parse_mail, reconcile
from src.ledger_store import scan_ledger
from src.privacy import provider_email_text, safe_subject
from src.work_queue import claim_cycle, fence
from tests.test_investments import CAMS, KFIN, PLAN, alpha, delta, distributor_table, email, no_amount
from tests.test_ledger import A, ApiBase, LedgerBase

RECORD_BODY = ('Your purchase request in Alpha Bluechip Fund - Growth for Rs. 2500.00 has been processed at the NAV of '
               '250.0000 on 05-Mar-2026 for 10.000 Units. Folio 70000000001.')


def view(rows, month='2026-03'):
    parsed = parse_mail(rows)
    return month_view(reconcile(parsed), parsed.schedules, parsed.problems, month, date(2026, 6, 30),
                      parsed.unrecognised, parsed.orders), parsed


class ShieldTests(unittest.TestCase):
    def test_an_investment_record_reaches_a_provider_as_one_neutral_sentence(self):
        text = provider_email_text('Folio 70000000001 - Processing of Purchase in Alpha Mutual Fund', RECORD_BODY, sender=CAMS)
        self.assertNotRegex(text, r'\d')
        for detail in ('Alpha', 'Bluechip', 'NAV', 'Folio 7', 'Units'):
            self.assertNotIn(detail, text)
        self.assertIn('an investment transaction confirmation from a mutual fund registrar', text)
        self.assertEqual(safe_subject('X <a@trxn.njindiaonline.com>', 'SIP Transaction Confirmation for UCC 0000001 - TEST'),
                         'Investment record')

    def test_marketing_scams_and_forwards(self):
        # Marketing from a fund house records nothing about you: sent as usual,
        # so it can still be sorted as promotional.
        self.assertEqual(shield('Alpha <news@hdfcfund.com>', 'New fund launch', 'Invest today.'), ('New fund launch', 'Invest today.'))
        # A scam promising returns is not an investment record: sent as usual, so it is caught.
        scam = ('Guaranteed investment', 'Guaranteed 40% returns. Send funds now.')
        self.assertEqual(shield('x@gmail.com', *scam), scam)
        # A statement you forwarded is protected by its content alone.
        self.assertEqual(shield('Me <me@example.test>', 'Fwd: allotment', 'Folio 123: 10.000 units at NAV 250.10')[0],
                         'Investment record')
        self.assertIsNone(sender_kind('Alpha <alerts@camsonline.com.example.net>'))
        self.assertEqual(sender_kind('Alpha <x@service.camsonline.com>'), 'a mutual fund registrar')

    def test_classification_precedents_and_alerts_never_carry_the_details(self):
        payload, _ = llm_api.build_classification_payload(CAMS, 'Folio 70000000001 - Processing of Purchase', RECORD_BODY, [
            {'email_id': f'p{index}', 'text': RECORD_BODY, 'label': 'UPDATES'} for index in range(3)])
        self.assertNotRegex(json.dumps(json.loads(payload)['email']), r'\d')
        self.assertNotIn('Bluechip', payload)
        self.assertNotIn('250.0000', payload)

    def test_the_grounding_text_is_the_text_the_provider_saw(self):
        # Actions found by the provider are verified against this same text.
        self.assertEqual(provider_email_text('S', RECORD_BODY, sender=CAMS),
                         provider_email_text('S', RECORD_BODY, sender=CAMS))
        self.assertNotEqual(provider_email_text('S', RECORD_BODY, sender=CAMS), provider_email_text('S', RECORD_BODY))
        self.assertIsNotNone(investment_record(None, 'S', RECORD_BODY))  # content alone still protects it


class OtherPlatformTests(unittest.TestCase):
    def test_a_fund_house_confirmation_counts_only_when_units_times_nav_equals_the_amount(self):
        good, parsed = view([alpha('ok', '2500.00', '05-Mar-2026', '10.000', '250.0000')])
        self.assertEqual((good['invested_minor'], good['installments'][0]['check']), (250000, 'units x NAV'))
        wrong, parsed = view([alpha('bad', '2500.00', '05-Mar-2026', '12.000', '250.0000')])
        self.assertEqual(wrong['invested_minor'], 0)
        self.assertIn('does not equal units x NAV', wrong['problems'][0]['why'])

    def test_an_amount_that_cannot_be_cross_checked_waits_for_you(self):
        unchecked = email('u', CAMS, 'Folio 70000000001 - Processing of Purchase in Alpha Mutual Fund',
                          'Your purchase request in Alpha Bluechip Fund for Rs. 2500.00 has been processed. Transaction date 05-Mar-2026.')
        result, _ = view([unchecked])
        self.assertEqual((result['invested_minor'], result['unverified']), (0, 1))
        self.assertFalse(result['installments'][0]['counted'])

    def test_the_labelled_units_win_over_the_number_before_them(self):
        # REGRESSION: in "NAV (₹ per unit) 50.0000 Units (Nos.) allotted 10.000"
        # the NAV was read as the units, and a correct confirmation was refused.
        result, _ = view([delta('d', '500.00', '499.97', '05/03/2026')])
        self.assertEqual((result['invested_minor'], result['installments'][0]['units']), (50000, '10.000'))

    def test_any_platform_is_covered_through_the_fund_house_and_orders_are_not_allotments(self):
        direct = {**alpha('amc', '1000.00', '05-Mar-2026', '4.000', '250.0000'), 'sender': 'Alpha AMC <noreply@sbimf.com>'}
        order = email('o', 'Platform <noreply@groww.in>', 'Your SIP order is placed',
                      'Your SIP instalment of Rs 1,000 for Alpha Bluechip Fund has been placed. Order ID 99887766. Folio 70000000001.')
        odd = email('?', 'Platform <noreply@zerodha.com>', 'Allotment', 'Units have been allotted in folio 70000000001: see app.')
        notice = email('n', 'Alpha AMC <noreply@sbimf.com>', 'IDCW Declaration', 'Notice is hereby given: record date for folio 1 units.')
        result, parsed = view([direct, order, odd, notice])
        self.assertEqual((result['invested_minor'], result['orders']), (100000, 1))
        self.assertEqual([item['email_id'] for item in result['unrecognised']], ['?'])

    def test_distributor_lines_still_win_when_both_exist(self):
        result, _ = view([distributor_table('c', '05/03/2026', PLAN), alpha('a', '2499.88', '05-Mar-2026', '9.999')])
        self.assertEqual((result['invested_minor'], result['unverified']), (600000, 0))


class ScanTests(LedgerBase):
    def test_an_investment_record_never_goes_to_the_cloud_money_step(self):
        self.seed('inv', sender=CAMS, subject='Folio 70000000001 - Processing of Purchase', body=RECORD_BODY + ' Amount paid Rs 2500')
        extract = Mock(side_effect=AssertionError('must not be called'))
        manager = self.connected()
        context = manager.worker_context()
        token, _job = claim_cycle(manager, context)
        scan_ledger(manager, context, token, fence=fence, guard=lambda: None, extract=extract, monotonic=iter(range(10 ** 6)).__next__)
        extract.assert_not_called()


class InboxWarningTests(ApiBase):
    def test_a_real_confirmation_in_spam_is_flagged_and_a_fake_one_is_called_out(self):
        self.seed('real', sender=CAMS, subject='Folio 70000000001 - Processing of Purchase', body=RECORD_BODY, prediction='SPAM')
        self.seed('fake', sender=CAMS, subject='Folio 70000000001 - Processing of Purchase', body=RECORD_BODY, prediction='SPAM',
                  created_at='2026-09-02T08:00:00.000000Z')
        self.seed('news', sender='Alpha <news@hdfcfund.com>', subject='New fund', body='Invest today.', prediction='SPAM')
        with connection(self.settings.db_path) as conn:
            conn.execute("""INSERT INTO email_signals(account_id,email_id,signals_version,auth_spf,auth_dkim,auth_dmarc,
                                captured_at) VALUES (?,?,1,'fail','fail','fail','x')""", (A, 'fake'))
        client = self.client_for(self.settings)
        rows = {row['id']: row.get('investment') for row in client.get('/emails?limit=10').json()['emails']}
        self.assertEqual((rows['real']['known_sender'], rows['real']['auth_failed']), (True, False))
        self.assertTrue(rows['fake']['auth_failed'])
        self.assertIsNone(rows['news'])
        invested = client.get('/ledger/investments?month=2026-09').json()
        self.assertEqual([item['email_id'] for item in invested['in_spam']], ['real'])
        # REGRESSION: the review count once came from payments only and showed 0
        # while an investment confirmation waited. One number, the queue's length.
        self.seed('odd', sender='Platform <noreply@zerodha.com>', subject='Allotment',
                  body='Units have been allotted in folio 70000000001: see app.', created_at='2026-09-03T08:00:00.000000Z')
        summary = client.get('/ledger/summary?month=2026-09').json()
        review = client.get('/ledger/review').json()
        self.assertEqual(summary['needs_check'], review['total'])
        self.assertGreaterEqual(summary['needs_check'], 1)
        self.assertEqual(summary['needs_check_payments'], len(review['entries']))


if __name__ == '__main__':
    unittest.main()
