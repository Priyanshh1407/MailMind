"""Tickets, rides and bookings are money records, from any platform, and
their category comes from what they are for: a metro ticket is public
transport whether ixigo, Rapido, Paytm or the metro itself sold it.
Every email here is synthetic."""
from datetime import datetime, timezone
import unittest

from src.database import connection
from src.intelligence_schema import migration_25
from src.ledger import extract_by_rules, is_transaction
from src.ledger_store import load_book
from src.spending_categories import categorise
from tests.test_ledger import A, LedgerBase

WHEN = datetime(2026, 11, 26, 8, 0, tzinfo=timezone.utc)

# In the shape of a booking app's metro ticket email.
SENDER = '"ixigo.com" <notifications@ixigo.com>'
SUBJECT = 'Your Station A-Station B metro booking is successful'
TICKET = """BOOKING SUCCESSFUL

Hi Test User,

Your Station A - Station B booking is
successful.

Booking ID: TESTMETRO000000000001

Valid Until: The end of metro service today

Fare Details

Ticket Fare

Rs. 30

No. of Passengers

1

Total Fare

Rs. 30

Thank You,
"""

# (sender, subject, body, amount in paise, category)
COUNTED = (
    # Metro, local train and city bus, from booking, cab, payments and operator apps.
    (SENDER, SUBJECT, TICKET, 3000, 'public_transport'),
    ('Rapido <noreply@rapido.bike>', 'Your metro ticket is booked',
     'Metro QR ticket\nFrom: Station A To: Station B\nFare: Rs 40\nShow the QR code at the gate.', 4000, 'public_transport'),
    ('Paytm <no-reply@paytm.com>', 'Metro ticket booked successfully',
     'Your Metro QR ticket has been generated.\nTicket Amount: ₹ 30\nOrder ID: TEST-0001', 3000, 'public_transport'),
    ('PhonePe <noreply@phonepe.com>', 'Payment successful',
     'You paid ₹50 to Metro Rail Corporation for a metro journey ticket.', 5000, 'public_transport'),
    ('Uber Receipts <noreply@uber.com>', 'Your metro ticket',
     'Thanks for riding the metro. Ticket booked.\nTotal ₹ 60.00', 6000, 'public_transport'),
    ('Mumbai Metro One <tickets@metro.example>', 'Trip pass recharge successful',
     'Your trip pass recharge is successful.\nAmount paid: Rs. 750\nTrips added: 45', 75000, 'public_transport'),
    ('Delhi Metro Rail Corporation <noreply@dmrc.example>', 'Smart card recharge',
     'Your metro card recharge of Rs 200 is successful. Amount paid: Rs 200.', 20000, 'public_transport'),
    ('Transit App <noreply@transit.example>', 'Local train ticket booked',
     'Your local train ticket is booked.\nTotal Fare: Rs 15\nClass: Second', 1500, 'public_transport'),
    ('redBus <noreply@redbus.example>', 'City bus ticket confirmed',
     'Your city bus ticket is confirmed.\nTotal Fare: Rs 25', 2500, 'public_transport'),
    # Cabs, autos and bike taxis.
    ('Uber Receipts <noreply@uber.com>', 'Your Tuesday evening trip with Uber',
     'Thanks for riding, Test.\nTotal ₹ 245.50\nTrip fare ₹ 230.00', 24550, 'cabs'),
    ('Ola <noreply@olacabs.com>', 'Your ride receipt',
     'Ride completed.\nTotal Fare: ₹ 189\nPaid by UPI', 18900, 'cabs'),
    ('Rapido <noreply@rapido.bike>', 'Your Rapido Bike ride invoice',
     'Ride fare: Rs 64\nTotal: Rs 64', 6400, 'cabs'),
    ('Namma Yatri <noreply@nammayatri.example>', 'Auto ride receipt',
     'Your auto ride is completed. Total fare: Rs 92', 9200, 'cabs'),
    ('MakeMyTrip <noreply@makemytrip.example>', 'Your cab booking is confirmed',
     'Airport cab booking confirmed.\nTotal Amount: Rs 1,150', 115000, 'cabs'),
    # Trains, flights, hotels and long-distance buses.
    ('IRCTC <ticketadmin@irctc.co.in>', 'Booking Confirmation on IRCTC',
     'Your e-ticket is booked.\nPNR: 0000000000\nTrain: Test Express\nTotal Fare: Rs 845.00', 84500, 'travel'),
    ('ConfirmTkt <noreply@confirmtkt.example>', 'Train ticket booked',
     'Your train ticket is booked. 2 passengers. Total Fare: Rs 1,290', 129000, 'travel'),
    ('IndiGo <noreply@goindigo.in>', 'Your booking is confirmed',
     'Flight 6E 000, Mumbai to Delhi.\nPNR ABC123\nTotal Fare: Rs 5,400', 540000, 'travel'),
    ('Air India <noreply@airindia.example>', 'E-ticket and itinerary',
     'Your flight ticket is confirmed.\nAmount paid: Rs 7,215', 721500, 'travel'),
    ('Goibibo <noreply@goibibo.example>', 'Hotel booking confirmed',
     'Your hotel booking is confirmed. Check-in date: 12 Dec. 2 nights.\nTotal Amount: Rs 4,800', 480000, 'travel'),
    ('Booking Platform <noreply@stays.example>', 'Your reservation is confirmed',
     'Reservation confirmed for Test Resort. 3 guests, 1 night.\nTotal paid: Rs 6,250', 625000, 'travel'),
    ('OYO <noreply@oyorooms.example>', 'Booking confirmed',
     'Your OYO stay is booked. Check-in 14 Dec.\nBooking amount: Rs 1,299', 129900, 'travel'),
    ('redBus <noreply@redbus.example>', 'Bus ticket confirmed',
     'Your bus ticket is confirmed. Volvo AC Sleeper, Mumbai to Pune.\nTotal Fare: Rs 650', 65000, 'travel'),
    # Not trips: the merchant decides, as before.
    ('BookMyShow <tickets@bookmyshow.example>', 'Your booking is confirmed',
     'Your e-ticket for Test Movie is booked. 2 tickets.\nTotal Amount: Rs 520', 52000, 'entertainment'),
    ('Swiggy <noreply@swiggy.in>', 'Your Swiggy order', 'Order total: Rs 265', 26500, 'food_delivery'),
    ('Metro Shoes <orders@metroshoes.example>', 'Your Metro Shoes order is confirmed',
     'Order confirmed. Order total: Rs 1,999', 199900, 'uncategorised'),
)

NOT_MONEY = (
    ('IndiGo <offers@goindigo.in>', 'Flights from Rs 1,499', 'Fares starting at Rs 1,499. Book now and use code FLY.'),
    ('Uber <promo@uber.com>', '50% off your next ride', 'Get up to 50% off on your next 3 rides. Use code RIDE50.'),
    ('Metro <info@metro.example>', 'Metro fares from Rs 10', 'Fares starting at Rs 10. Book now.'),
    ('Restaurant <hello@cafe.example>', 'Your booking is confirmed', 'Table for 2 on Saturday. No payment is needed.'),
    ('IRCTC <ticketadmin@irctc.co.in>', 'PNR status', 'PNR 0000000000: CNF, Coach B2, Berth 41.'),
)


def book_entry(sender, subject, body):
    entry = extract_by_rules(sender, subject, body, WHEN, A)
    return entry, {**entry, 'merchant_display': entry['merchant'], 'subject': subject, 'body': body}


class EveryPlatformTests(unittest.TestCase):
    def test_every_ticket_ride_and_booking_is_read_with_its_amount_and_category(self):
        for sender, subject, body, amount, category in COUNTED:
            with self.subTest(sender=sender, subject=subject):
                self.assertTrue(is_transaction(subject, body))
                entry, row = book_entry(sender, subject, body)
                self.assertEqual(entry['amount_minor'], amount)
                self.assertEqual(categorise(row)[0], category)

    def test_offers_and_notices_without_a_payment_are_not_money(self):
        for sender, subject, body in NOT_MONEY:
            with self.subTest(subject=subject):
                self.assertFalse(is_transaction(subject, body))

    def test_shops_and_payments_that_only_mention_travel_words_keep_their_category(self):
        for merchant, subject, body, category in (
                ('Metro Cash and Carry', 'Your Metro Cash and Carry invoice', 'Invoice total: Rs 3,400', 'groceries'),
                ('Netflix', 'Your Netflix membership', 'Your subscription renews. Amount: Rs 649', 'entertainment'),
                ('Amazon', 'Your Amazon order', 'Auto-pay set up. Order total: Rs 799', 'shopping')):
            with self.subTest(merchant=merchant):
                self.assertEqual(categorise({'merchant': merchant, 'subject': subject, 'body': body,
                                             'kind': 'purchase'})[0], category)

    def test_a_seller_that_is_clearly_something_else_keeps_its_category(self):
        course = {'merchant': 'Udemy', 'kind': 'purchase', 'subject': 'Your receipt',
                  'body': 'Course: Booking hotels and flights for travel agents\nTotal paid: Rs 499'}
        self.assertEqual(categorise(course)[0], 'education')
        # A shop that also sells trips: the trip decides.
        flight = {'merchant': 'Amazon', 'kind': 'purchase', 'subject': 'Your flight booking is confirmed',
                  'body': 'Mumbai to Goa. PNR XY12Z3. Total Fare: Rs 3,900'}
        self.assertEqual(categorise(flight)[0], 'travel')

    def test_your_own_choice_still_wins(self):
        _entry, row = book_entry(SENDER, SUBJECT, TICKET)
        self.assertEqual(categorise(row, {'ixigo': 'travel'})[0], 'travel')


class TicketScanTests(LedgerBase):
    def test_the_scan_counts_a_ticket_in_public_transport(self):
        self.seed('ticket', body=TICKET, sender=SENDER, subject=SUBJECT, created_at='2026-11-26T08:00:00.000000Z')
        self.scan(None)
        with connection(self.settings.db_path) as conn:
            book = {entry['email_id']: entry for entry in load_book(conn, A).entries}
        self.assertEqual((book['ticket']['amount_minor'], book['ticket']['category'], book['ticket']['status']),
                         (3000, 'public_transport', 'counted'))

    def test_migration_25_reads_again_only_tickets_turned_away_before(self):
        self.seed('ticket', body=TICKET, sender=SENDER, subject=SUBJECT)
        self.seed('newsletter', body='Our news this week. No prices here.', subject='Newsletter')
        with connection(self.settings.db_path) as conn:
            for email_id in ('ticket', 'newsletter'):
                conn.execute("""INSERT INTO ledger_scans(account_id,email_id,status,extraction_version,updated_at)
                                VALUES (?,?,'not_transaction','ledger-v2','x')""", (A, email_id))
            migration_25(conn)
            self.assertEqual([row[0] for row in conn.execute('SELECT email_id FROM ledger_scans')], ['newsletter'])


if __name__ == '__main__':
    unittest.main()
