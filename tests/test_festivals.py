"""The festival table: looked-up dates, never a silent gap."""
import unittest
from datetime import date, timedelta

from src.festivals import FESTIVALS, covered_until, missing, occurrences


class FestivalTableTest(unittest.TestCase):
    def test_the_table_covers_a_year_ahead_of_today(self):
        # Fails on purpose about a year before the dates run out: add the next
        # years to src/festivals.py (checked against several calendars).
        self.assertGreaterEqual(covered_until(), date.today() + timedelta(days=365),
                                'festival dates run out within a year: add the next years to src/festivals.py')

    def test_2028_to_2030_dates_as_published(self):
        days = {item['key'] + str(item['day'].year): item['day'] for item in occurrences(date(2028, 1, 1), date(2030, 12, 31))}
        self.assertEqual(days['diwali2028'], date(2028, 10, 17))
        self.assertEqual(days['diwali2029'], date(2029, 11, 5))
        self.assertEqual(days['diwali2030'], date(2030, 10, 26))
        self.assertEqual(days['holi2029'], date(2029, 3, 1))
        self.assertEqual(len([key for key in days if key.endswith(('2028', '2029', '2030'))]), 3 * len(FESTIVALS))

    def test_a_day_the_calendars_disagree_on_is_marked(self):
        found = {item['key'] + str(item['day'].year): item for item in occurrences(date(2028, 1, 1), date(2030, 12, 31))}
        self.assertTrue(found['raksha_bandhan2029']['moon'])
        self.assertFalse(found['raksha_bandhan2028']['moon'])

    def test_each_year_keeps_the_festival_order_and_windows_apart(self):
        for year in (2028, 2029, 2030):
            items = occurrences(date(year, 1, 1), date(year, 12, 31))
            for before, after in zip(items, items[1:]):
                self.assertLess(before['end'], after['start'])
            for item in items:
                self.assertLessEqual(item['start'], item['day'])

    def test_a_missing_date_is_named_not_dropped(self):
        self.assertEqual(missing(date(2026, 11, 21), date(2027, 11, 21)), [])
        gaps = missing(date(2031, 1, 1), date(2031, 12, 31))
        self.assertIn({'name': 'Diwali', 'known_until': 2030}, gaps)
        self.assertEqual(len(gaps), len(FESTIVALS))


if __name__ == '__main__':
    unittest.main()
