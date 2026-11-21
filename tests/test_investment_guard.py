"""The last check before text leaves this computer: an investment amount is
never sent to an AI provider, Telegram or an exported file. Invented data."""
import json
import unittest

from src.investment_privacy import guard_payload, guard_text
from src.privacy import external_email


class GuardTests(unittest.TestCase):
    def test_numbers_near_investment_words_are_masked_and_names_stay(self):
        text = 'Your SIP of 1,000.00 in Alpha Flexi Cap Fund was processed: 12.3456 units at NAV 81.0012, ISIN INF123A01AB4.'
        guarded = guard_text(text)
        for secret in ('1,000.00', '12.3456', '81.0012', 'INF123A01AB4'):
            self.assertNotIn(secret, guarded)
        self.assertIn('Alpha Flexi Cap Fund', guarded)  # the name may go; the amount may not
        self.assertIn('SIP', guarded)
        self.assertEqual(guarded.count('[AMOUNT]'), 3)

    def test_plain_integers_and_amounts_without_a_symbol(self):
        self.assertNotIn('5000', guard_text('Invested 5000 this month'))
        self.assertNotIn('2,500', guard_text('mutual fund purchase 2,500'))

    def test_ordinary_text_dates_years_and_placeholders_are_untouched(self):
        plain = 'Your order 4521 of Rs 499 ships on 12 Oct 2026.'
        self.assertEqual(guard_text(plain), plain)  # no investment word: nothing changes
        kept = guard_text('SIP debited in 2026 for folio holders; see [AMOUNT_1] and {{ledger:entry:123}}.')
        self.assertIn('2026', kept)
        self.assertIn('[AMOUNT_1]', kept)
        self.assertIn('{{ledger:entry:123}}', kept)

    def test_json_payloads_stay_valid_and_unchanged_ones_are_identical(self):
        payload = json.dumps({'email': {'text': 'SIP of 1500.00 debited'}, 'count': 3})
        guarded = guard_payload(payload)
        self.assertNotIn('1500.00', guarded)
        self.assertEqual(json.loads(guarded)['count'], 3)
        same = json.dumps({'email': {'text': 'Lunch at 1 pm'}})
        self.assertIs(guard_payload(same), same)
        self.assertEqual(guard_payload(['SIP 2000.00']), ['SIP [AMOUNT]'])

    def test_every_provider_and_alert_copy_goes_through_it(self):
        # A forwarded note that is not a full record (so `shield` keeps it) still loses the amount.
        minimized = external_email('friend@example.test', 'My SIP', 'I put 3,000.00 into my mutual fund SIP today')
        self.assertNotIn('3,000.00', minimized['body'])


if __name__ == '__main__':
    unittest.main()


class ExportTests(unittest.TestCase):
    def test_an_exported_file_never_holds_an_investment_amount(self):
        import csv
        import io
        from types import SimpleNamespace
        from unittest.mock import patch
        from src.ledger_store import export_csv

        def row(entry_id, kind, amount, evidence):
            return {'entry_id': entry_id, 'email_id': f'e{entry_id}', 'occurred_at': '2026-11-03T09:00:00.000000Z',
                    'merchant_display': 'Alpha Mutual Fund' if kind == 'investment' else 'Swiggy', 'merchant': 'x',
                    'category_label': 'Investments' if kind == 'investment' else 'Food delivery', 'kind': kind,
                    'status': 'not_counted' if kind == 'investment' else 'counted', 'reason_label': 'r',
                    'reason': 'investment' if kind == 'investment' else 'spent', 'amount_minor': amount,
                    'currency': 'INR', 'evidence': evidence, 'source': 'local', 'user_corrected': False}
        book = SimpleNamespace(entries=[row(1, 'investment', 123456, 'SIP installment of 1,234.56 processed'),
                                        row(2, 'purchase', 47000, 'Order total: Rs 470')])
        with patch('src.ledger_store.load_book', return_value=book):
            text = export_csv(None, 'someone@example.test')
        self.assertNotIn('1234.56', text)
        self.assertNotIn('1,234.56', text)
        lines = list(csv.reader(io.StringIO(text)))
        rows = {line[1]: dict(zip(lines[0], line)) for line in lines[1:3]}
        self.assertEqual(rows['Alpha Mutual Fund']['Amount'], 'Hidden (investment)')  # the row stays; the amount does not
        self.assertEqual(rows['Swiggy']['Amount'], '470.00')
