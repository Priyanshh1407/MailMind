"""Money phase 2: spending categories decided locally with a reason, your
merchant-wide choice, category totals that add up exactly to Spent, the
Transactions filters and CSV export, and the review queue. Invented data."""
import csv
from datetime import date
import io
import random
import unittest

from src.database import connection
from src.money_book import build_book
from src.spending_categories import CATEGORIES, CHOOSABLE, LABELS, by_category, categorise
from tests.test_ledger import A, ApiBase


def entry(merchant, kind='purchase', **extra):
    return {'merchant': merchant, 'merchant_display': merchant, 'kind': kind, **extra}


class CategoriseTests(unittest.TestCase):
    def test_common_merchants_with_the_reason_shown(self):
        cases = {'Swiggy Instamart': 'groceries', 'Swiggy': 'food_delivery', 'Indian Oil COCO Pump': 'fuel',
                 'Sunrise Wines': 'food_dining', 'Living Liquidz': 'food_dining', 'Amazon Prime': 'entertainment',
                 'Amazon': 'shopping', 'Apollo Tyres': 'vehicle', 'Apollo Pharmacy': 'medical', 'DMRC': 'public_transport',
                 'Uber India': 'cabs', 'IRCTC': 'travel', 'BESCOM': 'electricity_water', 'Indane': 'gas', 'Jio': 'phone_internet',
                 'JioMart': 'groceries', 'HDFC Ergo': 'insurance', 'Netflix': 'entertainment', 'Cult.fit': 'fitness',
                 'Udemy': 'education', 'Urban Company': 'household', 'Nykaa': 'personal_care', 'NoBroker Rent': 'rent'}
        for merchant, expected in cases.items():
            category, reason, source = categorise(entry(merchant))
            self.assertEqual(category, expected, merchant)
            self.assertEqual(source, 'directory')
            self.assertIn('The merchant name contains', reason)

    def test_educational_expenses_are_education(self):
        # Requested 20 Nov: fees, exams, coaching, online courses and books.
        for merchant in ('UPSC', 'NTA Exam Fee', 'Pearson VUE', 'IELTS', 'DU Admission Fee', 'Delhi Public School',
                         'Allen Career Institute', 'Testbook', 'Classplus', 'Coursera', 'edX', 'Duolingo',
                         'LinkedIn Learning', 'Crossword Bookstore', 'Sapna Book House', 'Scholastic Books'):
            self.assertEqual(categorise(entry(merchant))[0], 'education', merchant)
        # Look-alikes stay where they belong.
        for merchant, expected in (('Allen Solly', 'uncategorised'), ('Brilliant Jewellers', 'uncategorised'),
                                   ('Yoga Classes', 'fitness'), ('LinkedIn Premium', 'entertainment'),
                                   ('Apollo Hospital Admission', 'medical')):
            self.assertEqual(categorise(entry(merchant))[0], expected, merchant)

    def test_whole_words_only_and_unknown_stays_unknown(self):
        # "Metro Shoes" is not public transport, "Olaf" is not a cab, "Shellac"
        # is not fuel: words must match whole.
        for merchant in ('Metro Shoes', 'Olaf Bakers Supply', 'Shellac Studio', 'Spice Garden'):
            self.assertEqual(categorise(entry(merchant))[0] in ('uncategorised', 'food_dining'), True, merchant)
        self.assertEqual(categorise(entry('Metro Shoes'))[0], 'uncategorised')
        self.assertEqual(categorise(entry('Spice Garden'))[2], 'none')

    def test_the_kind_comes_first_and_your_choice_comes_before_everything(self):
        self.assertEqual(categorise(entry('Swiggy', kind='investment'))[0], 'investments')
        self.assertEqual(categorise(entry('HDFC Bank', kind='transfer', evidence='Payment received towards your HDFC credit card'))[0],
                         'card_payment')
        self.assertEqual(categorise(entry('Own account', kind='transfer'))[0], 'self_transfer')
        mine = categorise(entry('Swiggy', merchant_key='swiggy'), {'swiggy': 'miscellaneous'})
        self.assertEqual((mine[0], mine[2]), ('miscellaneous', 'you'))

    def test_every_category_is_listed_once_and_alcohol_is_food(self):
        keys = [key for key, _label, _group in CATEGORIES]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn('alcohol', keys)
        self.assertNotIn('uncategorised', CHOOSABLE)


def book_row(index, merchant, amount, kind='purchase', day='2026-03-10'):
    return {'entry_id': index, 'email_id': f'e-{index}', 'kind': kind, 'amount_minor': amount, 'currency': 'INR',
            'merchant': merchant, 'occurred_at': day + 'T09:00:00.000000Z', 'renews_on': None, 'period': None,
            'evidence': f'Paid Rs {amount // 100}', 'source': 'local', 'revision': 0, 'user_corrected': 0,
            'sender': f'{merchant} <x@shop.example>', 'subject': '', 'body': f'Order ID: {9000 + index}'}


class InvariantTests(unittest.TestCase):
    def test_category_totals_always_add_up_to_spent(self):
        generator = random.Random(260310)
        merchants = ['Swiggy', 'Zepto', 'Indian Oil', 'Sunrise Wines', 'Netflix', 'Metro Shoes', 'Uber']
        for _ in range(1000):
            rows = [book_row(index, generator.choice(merchants), generator.choice([100, 47000, 99900, 250000]),
                             generator.choice(['purchase', 'purchase', 'refund', 'debit', 'investment']))
                    for index in range(1, generator.randint(2, 15))]
            choices = {'zepto': 'miscellaneous'} if generator.random() < 0.3 else {}
            book = build_book(rows, today=date(2026, 3, 31), merchant_categories=choices)
            spent = sum(item['amount_minor'] for item in book.entries if item['status'] == 'counted' and item['reason'] == 'spent')
            refunds = sum(item['amount_minor'] for item in book.entries if item['status'] == 'counted' and item['reason'] == 'refund')
            groups = by_category(book.entries, 'INR')
            self.assertEqual(sum(item['spent_minor'] for item in groups), spent)
            self.assertEqual(sum(item['refunds_minor'] for item in groups), refunds)
            self.assertTrue(all(item['category'] in LABELS for item in book.entries))


class CategoryApiTests(ApiBase):
    def seed_mail(self):
        self.seed('food', sender='Swiggy <noreply@swiggy.in>', body='Order ID: 1001. Order total: Rs 470')
        self.seed('fuel', sender='Indian Oil <alerts@iocl.example>', subject='Fuel receipt',
                  body='Transaction ID: 2002. Amount paid Rs 2,000 at Indian Oil', created_at='2026-09-02T08:00:00.000000Z')
        self.seed('shoe', sender='Metro Shoes <bill@metroshoes.example>', subject='Your bill',
                  body='Invoice No: 3003. Total paid Rs 1,299', created_at='2026-10-03T08:00:00.000000Z')
        self.scan(extract=None)
        return self.client_for(self.settings)

    def test_breakdown_choice_undo_filters_export_and_review(self):
        client = self.seed_mail()
        summary = client.get('/ledger/summary?month=2026-09').json()
        groups = {item['category']: item['spent_minor'] for item in summary['by_category']}
        self.assertEqual(sum(groups.values()), summary['totals']['INR']['spent_minor'])
        self.assertIn('food_delivery', groups)
        self.assertEqual(len(summary['categories']), len(CATEGORIES))
        # Every chart adds up to the number beside it: the 12 months by category
        # to each month's spent, and the days of the month to the month.
        self.assertRegex(summary['today'], r'^\d{4}-\d{2}-\d{2}$')  # from this computer's clock
        spent = summary['totals']['INR']['spent_minor']
        by_month = {row['month']: row['spent_minor'] for row in summary['trend']}
        for row in summary['category_trend']:
            self.assertEqual(sum(row['categories'].values()), by_month[row['month']], row['month'])
        self.assertEqual(sum(day['spent_minor'] for day in summary['daily']), spent)
        self.assertEqual(len(summary['daily']), 30)  # September, one row a day
        # Every category the twelve months have, largest first; none folded into "Other".
        twelve = {}
        for row in summary['category_trend']:
            for key, value in row['categories'].items():
                twelve[key] = twelve.get(key, 0) + value
        self.assertEqual(set(summary['top_categories']), {key for key, value in twelve.items() if value})
        self.assertEqual(summary['top_categories'], sorted(summary['top_categories'], key=lambda key: (-twelve[key], key)))
        entries = {item['email_id']: item for item in client.get('/ledger/entries').json()['entries']}
        self.assertEqual(entries['shoe']['category'], 'uncategorised')
        # One choice applies to every payment from that merchant, and undoes cleanly.
        choose = lambda category: client.put('/ledger/categories', json={'merchant_key': entries['shoe']['merchant_key'], 'category': category})
        self.assertEqual(choose('shopping').status_code, 200)
        self.assertEqual(client.get('/ledger/entries?category=shopping').json()['entries'][0]['category_source'], 'you')
        self.assertEqual(choose(None).status_code, 200)
        self.assertEqual(client.get('/ledger/entries?category=shopping').json()['total'], 0)
        self.assertEqual(choose('uncategorised').status_code, 422)
        self.assertEqual(client.put('/ledger/categories', json={'merchant_key': 'nobody', 'category': 'fuel'}).status_code, 404)
        # Filters: all months by default, or one month; kind; search.
        self.assertEqual(client.get('/ledger/entries').json()['total'], 3)
        self.assertEqual(client.get('/ledger/entries?month=2026-10').json()['total'], 1)
        self.assertEqual(client.get('/ledger/entries?search=indian%20oil').json()['entries'][0]['email_id'], 'fuel')
        self.assertEqual(client.get('/ledger/entries?kind=refund').json()['total'], 0)
        self.assertEqual(client.get('/ledger/entries?category=nonsense').status_code, 422)
        # Export: the same rows, with category, status and reason, and no formulas.
        export = client.get('/ledger/export.csv?month=2026-09')
        self.assertEqual(export.status_code, 200)
        self.assertIn('attachment; filename="mailmind-transactions-2026-09.csv"', export.headers['content-disposition'])
        lines = list(csv.reader(io.StringIO(export.text.lstrip('﻿'))))
        rows = [dict(zip(lines[0], line)) for line in lines[1:] if len(line) == len(lines[0])]
        self.assertEqual(lines[0][:3], ['Date', 'Merchant', 'Category'])
        self.assertEqual(sorted(row['Merchant'] for row in rows), ['Indian Oil', 'Swiggy'])
        self.assertEqual({row['Amount'] for row in rows}, {'470.00', '2000.00'})
        self.assertTrue(all(row['Category'] and row['Status'] == 'Counted' and row['Money'] == 'Out' for row in rows))
        # The file ends with its own total: the sum of the counted rows.
        self.assertIn(['', 'Total counted as spent', '', '', '', '', 'Out', '2470.00', 'INR'], lines)
        self.assertIn('2 payments listed', lines[-1][1])
        # A month with nothing is an honest empty file (headers only), never an error.
        empty = list(csv.reader(io.StringIO(client.get('/ledger/export.csv?month=2026-01').text.lstrip('﻿'))))
        self.assertEqual(len(empty), 1)
        review = client.get('/ledger/review').json()
        self.assertEqual(review['total'], len(review['entries']) + len(review['investments']))
        self.assertEqual(client.get('/status').status_code, 200)

    def test_a_spreadsheet_never_runs_a_cell(self):
        from src.ledger_store import _cell
        for dangerous in ('=HYPERLINK("x")', '+1', '-2+3', '@SUM(A1)'):
            self.assertTrue(_cell(dangerous).startswith("'"), dangerous)
        self.assertEqual(_cell('Swiggy'), 'Swiggy')

    def test_choices_are_purged_with_the_account(self):
        client = self.seed_mail()
        key = client.get('/ledger/entries').json()['entries'][0]['merchant_key']
        client.put('/ledger/categories', json={'merchant_key': key, 'category': 'miscellaneous'})
        manager = self.connected()
        token, _ = manager.open_session()
        browser, _ = manager.session(token)
        from unittest.mock import Mock
        manager.purge(browser, Mock())
        with connection(self.settings.db_path) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM ledger_merchant_categories').fetchone()[0], 0)
            from src.database import SCHEMA_VERSION
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)


if __name__ == '__main__':
    unittest.main()
