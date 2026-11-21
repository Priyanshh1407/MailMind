"""Money phase 3: plan ahead for festivals, trips and the next 30 days, only
from the user's own history, with every amount explained. Invented data."""
from datetime import date, timedelta
import unittest

from src.festivals import FESTIVALS, occurrences
from src.investments import Installment
from src.plan_ahead import Context, festival_plan, find_trips, next_month_day, trip_plan, upcoming_plan
from tests.test_ledger import ApiBase

_ids = iter(range(1, 10 ** 6))


def paid(day, amount, merchant='Shop', category='Shopping (clothes, electronics)'):
    index = next(_ids)
    return {'entry_id': index, 'email_id': f'e-{index}', 'status': 'counted', 'reason': 'spent', 'currency': 'INR',
            'occurred_at': day.isoformat() + 'T09:00:00.000000Z', 'amount_minor': amount, 'merchant_display': merchant,
            'category_label': category}


def context(entries, today, first_mail=date(2025, 1, 1)):
    return Context(entries=entries, local_day=lambda stamp: date.fromisoformat(stamp[:10]), first_mail=first_mail, today=today)


class CalendarTests(unittest.TestCase):
    def test_no_muslim_festivals_and_the_checked_dates(self):
        # Requested 20 Nov 2026: Eid and other Muslim festivals are not considered.
        names = ' '.join(festival.name.casefold() for festival in FESTIVALS)
        for excluded in ('eid', 'bakrid', 'muharram', 'ramzan', 'ramadan'):
            self.assertNotIn(excluded, names)
        dates = {festival.key: festival.dates for festival in FESTIVALS}
        self.assertEqual(dates['diwali'][2026], date(2026, 11, 8))
        self.assertEqual(dates['diwali'][2027], date(2027, 10, 29))
        self.assertEqual(dates['holi'][2027], date(2027, 3, 23))
        self.assertEqual(dates['navratri_dussehra'][2027], date(2027, 10, 9))

    def test_no_day_belongs_to_two_festivals(self):
        found = occurrences(date(2026, 1, 1), date(2027, 12, 31))
        days = [item['start'] + timedelta(days=offset) for item in found
                for offset in range((item['end'] - item['start']).days + 1)]
        self.assertEqual(len(days), len(set(days)))
        diwali = next(item for item in found if item['key'] == 'diwali' and item['day'].year == 2026)
        dussehra = next(item for item in found if item['key'] == 'navratri_dussehra' and item['day'].year == 2026)
        self.assertEqual(diwali['start'], dussehra['end'] + timedelta(days=1))  # Diwali shopping starts after Dussehra


class FestivalPlanTests(unittest.TestCase):
    def plan_for(self, entries, today, first_mail=date(2025, 1, 1), key='diwali'):
        return next(item for item in festival_plan(context(entries, today, first_mail)) if item['key'] == key)

    def test_the_extra_over_usual_spread_over_the_weeks_left(self):
        # Usual: Rs 100 a day for the 90 days before last Diwali's window
        # (leaving out Navratri). Around Diwali: Rs 100 a day plus Rs 9,000.
        entries = [paid(date(2026, 7, 1) + timedelta(days=offset), 10000) for offset in range(130)]
        entries.append(paid(date(2026, 11, 1), 900000, 'Jeweller'))
        result = self.plan_for(entries, today=date(2026, 11, 20))
        last, tip = result['last'], result['suggestion']
        window_total = sum(item['amount_minor'] for item in entries
                           if last['from'] <= item['occurred_at'][:10] <= last['to'])
        self.assertEqual(last['total_minor'], window_total)
        self.assertEqual(last['usual']['per_day_minor'], 10000)
        self.assertEqual(tip['basis'], 'extra over usual')
        self.assertEqual(tip['amount_minor'], window_total - last['usual']['for_window_minor'])
        self.assertGreaterEqual(tip['covers_minor'], tip['amount_minor'])  # rounded up, never short
        self.assertLess(tip['covers_minor'] - tip['amount_minor'], tip['weeks'])  # by less than a paisa a week
        self.assertEqual(tip['weekly_minor'] * tip['weeks'], tip['covers_minor'])

    def test_a_festival_already_under_way_is_on_now_with_nothing_to_set_aside(self):
        # REGRESSION (seen 20 Nov): a festival whose spending had begun still
        # read as upcoming ("starts within a week", a negative week count).
        entries = [paid(date(2026, 7, 1) + timedelta(days=offset), 10000) for offset in range(130)]
        entries.append(paid(date(2026, 11, 1), 900000, 'Jeweller'))
        result = self.plan_for(entries, today=date(2027, 10, 20))  # Diwali 29 Oct 2027, its window began earlier
        self.assertTrue(result['ongoing'])
        self.assertIsNone(result['suggestion'])
        self.assertIn('is on now', result['why_none'])
        before = self.plan_for(entries, today=date(2027, 8, 1))
        self.assertFalse(before['ongoing'])
        self.assertGreater(before['suggestion']['weeks'], 0)

    def test_nothing_is_estimated_without_history(self):
        result = self.plan_for([paid(date(2026, 11, 10), 50000)], today=date(2026, 11, 20), first_mail=date(2026, 11, 1))
        self.assertIsNone(result['suggestion'])
        self.assertIn('Nothing is estimated', result['why_none'])

    def test_without_a_usual_the_whole_window_is_used_and_said(self):
        entries = [paid(date(2026, 10, 25), 300000)]
        result = self.plan_for(entries, today=date(2026, 11, 20), first_mail=date(2026, 10, 15))
        self.assertEqual(result['suggestion']['basis'], 'whole window')
        self.assertEqual(result['suggestion']['amount_minor'], 300000)

    def test_no_more_than_usual_means_nothing_to_set_aside(self):
        entries = [paid(date(2026, 6, 1) + timedelta(days=offset), 10000) for offset in range(170)]
        result = self.plan_for(entries, today=date(2026, 11, 20))
        self.assertIsNone(result['suggestion'])
        self.assertIn('no more than usual', result['why_none'])


def mail(email_id, sender, subject, body, created='2026-01-01T09:00:00.000000Z'):
    return {'email_id': email_id, 'sender': sender, 'subject': subject, 'body': body, 'created_at': created}


class TripTests(unittest.TestCase):
    def test_bookings_dates_copies_and_cancellations(self):
        rows = [mail('t1', 'IRCTC <ticketadmin@irctc.co.in>', 'Booking Confirmed', 'PNR No. 1234567890 Date of Journey: 12-Dec-2026'),
                mail('t2', 'IRCTC <ticketadmin@irctc.co.in>', 'E-Ticket', 'PNR No. 1234567890 Date of Journey: 12-Dec-2026'),
                mail('f1', 'IndiGo <noreply@goindigo.in>', 'Your itinerary', 'Booking ID AB12CD Departure: Fri, 15 Jan 2027'),
                mail('h1', 'Booking.com <noreply@booking.com>', 'Reservation confirmed', 'Check-in: 3 March 2027 Check-out: 5 March 2027'),
                mail('x1', 'MakeMyTrip <noreply@makemytrip.com>', 'Booking confirmed', 'Travel date: 20/02/2027'),
                mail('x2', 'MakeMyTrip <noreply@makemytrip.com>', 'Booking cancelled', 'Your booking has been cancelled. Travel date: 20/02/2027'),
                mail('ad', 'IndiGo <offers@goindigo.in>', 'Fly at Rs 999', 'Sale ends soon. Departure from any city.'),
                mail('no', 'Friend <a@example.test>', 'Booking confirmed', 'Date of Journey: 12-Dec-2026')]
        trips = find_trips(rows, lambda stamp: date.fromisoformat(stamp[:10]))
        self.assertEqual([(trip['provider'], trip['day'].isoformat(), len(trip['emails'])) for trip in trips],
                         [('irctc', '2026-12-12', 2), ('goindigo', '2027-01-15', 1), ('booking', '2027-03-03', 1)])

    def test_upcoming_trip_set_aside_from_past_trips_not_counting_the_booking(self):
        past = {'provider': 'irctc', 'day': date(2026, 9, 1), 'emails': ['booking'], 'subject': 'x', 'booked_on': date(2026, 8, 1)}
        coming = {'provider': 'irctc', 'day': date(2026, 12, 25), 'emails': ['soon'], 'subject': 'Trip', 'booked_on': date(2026, 11, 1)}
        booking = {**paid(date(2026, 9, 1), 250000, 'IRCTC'), 'email_id': 'booking'}
        entries = [booking, paid(date(2026, 9, 2), 120000), paid(date(2026, 9, 7), 30000), paid(date(2026, 9, 8), 99999)]
        result = trip_plan(context(entries, today=date(2026, 11, 20)), [past, coming])
        self.assertEqual(result['past'][0]['total_minor'], 150000)  # day 1..7 from departure, without the booking
        tip = result['upcoming'][0]['suggestion']
        self.assertEqual((tip['amount_minor'], tip['weeks']), (150000, 5))
        self.assertEqual(tip['weekly_minor'] * tip['weeks'], tip['covers_minor'])
        alone = trip_plan(context([], today=date(2026, 11, 20)), [coming])
        self.assertIsNone(alone['upcoming'][0]['suggestion'])
        self.assertIn('No past trip', alone['upcoming'][0]['why_none'])


def installment(day, amount, folio='1'):
    return Installment('m', 'Alpha', 'Alpha Fund', folio, day, amount, 'distributor', '', reference=f'{day}{amount}{folio}')


class UpcomingTests(unittest.TestCase):
    def test_renewals_notices_and_expected_sip_add_up(self):
        subs = [{'status': 'active', 'currency': 'INR', 'renews_on': '2026-12-05', 'merchant': 'Netflix', 'amount_minor': 64900, 'email_id': 'n'},
                {'status': 'ended', 'currency': 'INR', 'renews_on': '2026-12-01', 'merchant': 'Old', 'amount_minor': 100, 'email_id': 'o'},
                {'status': 'active', 'currency': 'INR', 'renews_on': '2027-02-01', 'merchant': 'Later', 'amount_minor': 100, 'email_id': 'l'}]
        months = [installment(date(2026, 9, 16), 300000), installment(date(2026, 10, 16), 300000)]
        result = upcoming_plan(context([], today=date(2026, 11, 20)), subs, months, [])
        self.assertEqual([item['name'] for item in result['items']], ['Netflix', 'SIP debit (expected)'])
        self.assertEqual(result['items'][1]['day'], '2026-12-16')
        self.assertEqual(result['total_minor'], 64900 + 300000)
        notice = [{'debit_on': date(2026, 12, 15), 'amount_minor': 300000, 'email_id': 'notice'}]
        exact = upcoming_plan(context([], today=date(2026, 11, 20)), [], months, notice)
        self.assertEqual([(item['name'], item['certainty']) for item in exact['items']], [('SIP debit', 'from the debit notice')])
        changed = [installment(date(2026, 9, 16), 300000), installment(date(2026, 10, 16), 250000)]
        self.assertEqual(upcoming_plan(context([], today=date(2026, 11, 20)), [], changed, [])['items'], [])  # not the same: no guess

    def test_calendar_months(self):
        self.assertEqual(next_month_day(date(2027, 1, 31)), date(2027, 2, 28))
        self.assertEqual(next_month_day(date(2026, 12, 16)), date(2027, 1, 16))


class PlanApiTests(ApiBase):
    def test_route(self):
        self.seed('m-1')
        self.scan(extract=None)
        client = self.client_for(self.settings)
        result = client.get('/ledger/plan').json()
        self.assertEqual(result['festival_dates_checked_on'], '2026-11-21')
        self.assertEqual(result['festival_dates_missing'], [])  # every festival has its next date
        self.assertTrue(result['festivals'])
        self.assertEqual(result['upcoming']['total_minor'], sum(item['amount_minor'] for item in result['upcoming']['items']))


if __name__ == '__main__':
    unittest.main()
