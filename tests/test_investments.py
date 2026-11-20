"""Investments: SIPs read exactly from the confirmations, each installment
counted once. Every email here is invented: the layouts follow the public
shape of a distributor's SIP table and registrar confirmations, and every
fund, folio, amount, NAV, date and ID is made up."""
from datetime import date
import random
import unittest

from src.database import connection
from src.investments import load_investments, month_view, parse_mail, reconcile
from tests.test_ledger import A, ApiBase

NJ = 'Distributor <ewealth@trxn.njindiaonline.com>'
NJ_NOTICE = 'Distributor <alerts@notify.njindiaonline.in>'
CAMS = 'Alpha Mutual Fund <donotreply@camsonline.com>'
KFIN = 'Gamma Mutual Fund <service@kfintech.com>'
FUNDS = [('Alpha Bluechip Fund - Gr', '70000000001'), ('Beta Flexi Cap Fund - Gr', '80000002'),
         ('Gamma Value Fund - Gr', '90000003'), ('Delta Hybrid Fund - Gr', '600000000004')]


def email(email_id, sender, subject, body, spf=None, dmarc=None):
    return {'email_id': email_id, 'sender': sender, 'subject': subject, 'body': body, 'auth_spf': spf, 'auth_dmarc': dmarc}


def distributor_table(email_id, day, lines, *, layout='old', printed=None, first_id=5100000000):
    """lines: [(fund index, amount)]. 'old' has a brokerage column, 'new' a submission date column."""
    rows = []
    for index, (fund, amount) in enumerate(lines, start=1):
        scheme, folio = FUNDS[fund]
        dates = f'{day}' if layout == 'old' else f'03/{day[3:]} {day}'
        tail = f'{amount}(A) 0.0 {amount}' if layout == 'old' else f'{amount}(A) {amount}'
        rows.append(f'{index} {first_id + index} {dates} EXAMPLE BANK LIMITED-X0000 {scheme}-Growth Physical '
                    f'{folio} {7000000000 + first_id % 1000 * 100 + index} {tail}')
    total = sum(amount for _fund, amount in lines) if printed is None else printed
    header = ('Sr No NJ Transaction ID Transaction Date Bank A/C Scheme Name Demat/ Physical Mode Folio No Exchange '
              'Order ID Amount/ Units Brokerage Total Amount')
    total_line = f'Total {total} 0.0 {total}' if layout == 'old' else f'Total {total} {total}'
    return email(email_id, NJ, 'SIP Transaction Confirmation for UCC 0000001 - TEST INVESTOR',
                 f'Dear TEST INVESTOR, This is to inform you that your below mentioned SIP transaction(s) have been processed '
                 f'successfully. E-Wealth A/C: 0000001 {header} {" ".join(rows)} {total_line} Thank you for investing.')


def alpha(email_id, amount, day, units='10.000', nav='250.0000'):
    """A registrar confirmation that states amount, NAV and units."""
    return email(email_id, CAMS, 'Folio 70000000001 - Processing of Purchase in Alpha Mutual Fund',
                 f'Dear Test Investor, Thank you for your investment in Alpha Mutual Fund! Your purchase request in Alpha '
                 f'Bluechip Fund - Growth for Rs. {amount} has been processed at the NAV of {nav} on {day} for {units} Units. '
                 f'This is an automatic transaction confirmation mail.')


def delta(email_id, gross, net, day):
    return email(email_id, KFIN, 'Your Systematic Investment Plan (SIP) Transaction request is processed - Delta Mutual Fund',
                 f'Dear Test Investor, your Systematic Investment Plan (SIP) has been processed successfully. Transaction '
                 f'Reference Number 400000001 Transaction date {day} Folio Number 600000000004 Scheme – Plan Details DELTA '
                 f'HYBRID FUND - GROWTH PLAN SIP Amount (₹) {gross} NAV Date {day} NAV (₹ per unit) 50.0000 Units (Nos.) '
                 f'allotted 10.000 Stamp Duty (₹) 0.03 Net amount (₹) {net}')


def no_amount(email_id, day):
    return email(email_id, 'Alpha MF <emf@kfintech.com>', 'Systematic Investment Plan (SIP) Transaction Confirmation - Folio No. 70000000001',
                 f'Hi TEST INVESTOR, Your Systematic Investment Plan (SIP) transaction has been successfully processed and '
                 f'the units have been allocated to your account. SIP Transaction Details Scheme name ALPHA BLUECHIP FUND - '
                 f'GROWTH Transaction date {day} For your reference, we have attached your statement.')


def view(rows, month, today=date(2026, 6, 30)):
    parsed = parse_mail(rows)
    return month_view(reconcile(parsed), parsed.schedules, parsed.problems, month, today)


PLAN = [(0, 2500), (0, 500), (1, 1500), (2, 1000), (3, 500)]  # Rs 6,000 in five installments (invented)


class DistributorTests(unittest.TestCase):
    def test_both_table_layouts_are_read_exactly(self):
        # INV-01: the newer layout has a submission-date column and no
        # brokerage column; it was first misread, and the printed-total check
        # refused it instead of counting a wrong number.
        for layout in ('old', 'new'):
            result = view([distributor_table('c', '05/03/2026', PLAN, layout=layout)], '2026-03')
            self.assertEqual((result['invested_minor'], result['count'], result['problems']), (600000, 5, []), layout)
            self.assertEqual({item['fund']: item['amount_minor'] for item in result['funds']},
                             {'Alpha': 300000, 'Beta': 150000, 'Gamma': 100000, 'Delta': 50000})

    def test_a_table_that_does_not_add_up_to_its_printed_total_is_not_used(self):
        result = view([distributor_table('c', '05/03/2026', PLAN, printed=7000)], '2026-03')
        self.assertEqual(result['invested_minor'], 0)
        self.assertIn('add up to Rs 6,000.00, but the email prints Rs 7,000.00', result['problems'][0]['why'])

    def test_the_same_confirmation_saved_twice_is_counted_once(self):
        result = view([distributor_table('a', '05/03/2026', PLAN), distributor_table('b', '05/03/2026', PLAN)], '2026-03')
        self.assertEqual((result['invested_minor'], result['count']), (600000, 5))

    def test_a_debit_notice_is_a_schedule_never_a_payment(self):
        notice = email('n', NJ_NOTICE, 'SIP Debit Intimation for UCC 0000001 - TEST INVESTOR',
                       'This is to inform you that the below mentioned SIP installment(s) will be debited from your bank '
                       'account on 04-03-2026. Sr No Scheme Name Investment Amount (Rs) Brokerage (Rs) Total Debit Amount (Rs) '
                       '1 Alpha Bluechip Fund - Gr 2500 0 2500 2 Beta Flexi Cap Fund - Gr 1500 0 1500 Total Debit Amount 4000 Thank you')
        result = view([notice], '2026-03')
        self.assertEqual(result['invested_minor'], 0)
        self.assertEqual((result['schedule']['amount_minor'], result['schedule']['debit_on']), (400000, '2026-03-04'))


class ReconciliationTests(unittest.TestCase):
    def test_fund_house_confirmations_prove_lines_without_adding_to_them(self):
        # A registrar states the amount after stamp duty (a few paise less):
        # one installment with two proofs, counted at the distributor's amount.
        rows = [distributor_table('c', '05/03/2026', PLAN), alpha('a1', '2499.88', '05-Mar-2026', '9.999', '250.0000'),
                delta('d1', '500.00', '499.97', '05/03/2026'), no_amount('x1', '05/03/2026')]
        result = view(rows, '2026-03')
        self.assertEqual((result['invested_minor'], result['count']), (600000, 5))
        proofs = {(item['fund'], item['amount_minor']): len(item['proofs']) for item in result['installments']}
        self.assertEqual(proofs[('Alpha', 250000)], 2)
        self.assertEqual(proofs[('Alpha', 50000)], 2)   # the confirmation without an amount proves the free line
        self.assertEqual(proofs[('Delta', 50000)], 2)
        self.assertFalse(result['net_of_stamp_duty'])

    def test_a_month_without_the_distributor_email_counts_what_the_fund_houses_confirm(self):
        rows = [distributor_table('c', '05/03/2026', PLAN), alpha('a1', '2499.88', '05-Feb-2026', '9.999', '250.0000'),
                no_amount('x1', '05/02/2026'), no_amount('x2', '05/02/2026')]
        result = view(rows, '2026-02')
        self.assertEqual((result['invested_minor'], result['count'], result['unstated']), (249988, 1, 1))
        self.assertEqual(result['unstated_emails'], 2)
        self.assertTrue(result['net_of_stamp_duty'])
        self.assertEqual(result['incomplete'], {'found': 2, 'usual': 5, 'usual_month': '2026-03',
                                                'missing_funds': ['Beta', 'Delta', 'Gamma']})

    def test_the_month_is_the_trade_date_not_the_day_the_email_was_saved(self):
        rows = [distributor_table('feb', '05/02/2026', PLAN), distributor_table('mar', '05/03/2026', PLAN, first_id=5200000000)]
        self.assertEqual(view(rows, '2026-02')['invested_minor'], 600000)
        self.assertEqual(view(rows, '2026-03')['invested_minor'], 600000)

    def test_only_real_confirmations_from_the_real_senders_count(self):
        advert = email('ad', CAMS, 'Monthly Portfolio Disclosure', 'Invest Rs. 1000 in our new fund. Folio statements inside.')
        spoof = {**alpha('sp', '2499.88', '05-Mar-2026'), 'sender': 'Alpha <alerts@camsonline.com.example.net>'}
        lookalike = {**alpha('lk', '2499.88', '05-Mar-2026'), 'sender': 'Alpha <alerts@camsonIine.com>'}
        failed = {**alpha('fa', '2499.88', '05-Mar-2026'), 'auth_dmarc': 'fail'}
        result = view([advert, spoof, lookalike, failed], '2026-03')
        self.assertEqual(result['invested_minor'], 0)
        self.assertEqual([item['email_id'] for item in result['problems']], ['fa'])
        self.assertIn('failed sender authentication', result['problems'][0]['why'])

    def test_random_months_add_up_to_their_distinct_installments(self):
        """500 random months: tables in either layout, saved once or twice,
        with random fund-house copies: the total is always the sum of the
        distinct distributor lines."""
        generator = random.Random(20260305)
        for _ in range(500):
            lines = [(generator.randrange(len(FUNDS)), generator.choice([500, 1000, 1500, 2000, 2500, 5000]))
                     for _ in range(generator.randint(1, 10))]
            rows = [distributor_table('c', '05/04/2026', lines, layout=generator.choice(['old', 'new']))]
            if generator.random() < 0.3:
                rows.append(dict(rows[0], email_id='copy'))
            for index, (fund, amount) in enumerate(lines):
                if fund == 0 and generator.random() < 0.7:
                    for copy in range(generator.choice([1, 1, 2])):
                        units = f'{(amount - 0.12) / 250:.3f}'
                        rows.append(alpha(f'a{index}-{copy}', f'{amount - 0.12:.2f}', '05-Apr-2026', units))
            result = view(rows, '2026-04')
            self.assertEqual(result['invested_minor'], sum(amount for _fund, amount in lines) * 100)
            self.assertEqual(result['count'], len(lines))


class InvestmentApiTests(ApiBase):
    def test_route_and_summary_show_the_invested_total(self):
        rows = [distributor_table('nj-1', '16/09/2026', PLAN), alpha('a-1', '2499.88', '16-Sep-2026', '9.999')]
        for row in rows:
            self.seed(row['email_id'], body=row['body'], sender=row['sender'], subject=row['subject'], prediction='SPAM')
        client = self.client_for(self.settings)
        invested = client.get('/ledger/investments?month=2026-09').json()
        self.assertEqual((invested['invested_minor'], invested['count']), (600000, 5))
        self.assertEqual(len(invested['trend']), 12)
        # The chart by fund adds up to the month's total, in every month.
        for month in invested['trend']:
            self.assertEqual(sum(month['funds'].values()), month['invested_minor'], month['month'])
        summary = client.get('/ledger/summary?month=2026-09').json()
        self.assertEqual(summary['invested'], {'amount_minor': 600000, 'count': 5, 'unstated': 0, 'incomplete': False,
                                               'problems': 0, 'needs_check': 0})
        self.assertEqual(summary['totals'].get('INR', {}).get('spent_minor', 0), 0)  # never spending
        with connection(self.settings.db_path) as conn:
            self.assertEqual(len(load_investments(conn, 'someone-else@example.test')[0]), 0)
            self.assertEqual(len(load_investments(conn, A)[0]), 5)


if __name__ == '__main__':
    unittest.main()
