"""Plan-ahead reminders: due at the right time, each once, shown until
dismissed, and sent to Telegram without any amount. Invented data."""
from datetime import date, datetime
import re
import unittest
from unittest.mock import Mock, patch

from src.config import Settings
from src.database import SCHEMA_VERSION, connection
from src.notifier import Delivery
from src.plan_reminders import DISCLAIMER, active, due, record, run, telegram_text
from src.work_queue import claim_cycle, fence
from tests.test_ledger import A, ApiBase

TIP = {'amount_minor': 900000, 'weeks': 6, 'weekly_minor': 150000, 'covers_minor': 900000}


def plan(today='2026-11-20', festival_start='2027-01-10', renewal='2026-11-22', sip='2026-11-21', trip='2026-12-01'):
    return {'today': today,
            'festivals': [{'key': 'pongal', 'name': 'Makar Sankranti / Pongal', 'day': '2027-01-15',
                           'window': {'from': festival_start, 'to': '2027-01-16'}, 'suggestion': TIP},
                          {'key': 'holi', 'name': 'Holi', 'day': '2027-03-23', 'window': {'from': '2027-03-17', 'to': '2027-03-24'},
                           'suggestion': None}],
            'upcoming': {'items': [{'kind': 'renewal', 'name': 'Netflix', 'day': renewal, 'amount_minor': 64900},
                                   {'kind': 'sip', 'name': 'SIP debit (expected)', 'day': sip, 'amount_minor': 600000}]},
            'trips': {'upcoming': [{'provider': 'irctc', 'day': trip}]}}


class DueTests(unittest.TestCase):
    def test_what_is_due_and_when(self):
        found = {key: (title, body) for key, title, body, _kind, _day in due(plan(), date(2026, 11, 20))}
        self.assertEqual(sorted(found), ['festival:pongal:2027-01-15:8w', 'renewal:Netflix:2026-11-22',
                                         'sip:2026-11-21', 'trip:irctc:2026-12-01'])
        self.assertIn('10 Jan 2027', found['festival:pongal:2027-01-15:8w'][1])  # a date in words, never 2027-01-10
        # Two weeks out, the second step replaces the first; no suggestion, no reminder.
        later = [key for key, *_rest in due(plan(today='2026-12-30'), date(2026, 12, 30))]
        self.assertIn('festival:pongal:2027-01-15:2w', later)
        # Requested 20 Nov: a festival without an amount is still reminded, as
        # "approaching, may bring extra expenses, check your budget and be ready".
        holi = due(plan(today='2027-01-25'), date(2027, 1, 25))
        approaching = next(body for key, _title, body, *_rest in holi if key.startswith('festival:holi'))
        self.assertIn('Holi is approaching', approaching)
        self.assertIn('extra expenses this month, so check your budget and be ready', approaching)
        # REGRESSION (seen 20 Nov): the title named the step ("about 8
        # weeks") for a festival 35 days away. It now says the real distance.
        titles = {key: title for key, title, *_rest in due(plan(), date(2026, 11, 20))}
        self.assertEqual(titles['festival:pongal:2027-01-15:8w'], 'Makar Sankranti / Pongal is about 8 weeks away')
        near = {key: title for key, title, *_rest in due(plan(today='2026-12-30'), date(2026, 12, 30))}
        self.assertEqual(near['festival:pongal:2027-01-15:2w'], 'Makar Sankranti / Pongal is about 2 weeks away')  # 16 days
        christmas = {'key': 'christmas_new_year', 'name': 'Christmas and New Year', 'day': '2026-12-25',
                     'window': {'from': '2026-12-15', 'to': '2027-01-01'}, 'suggestion': None}
        title = next(title for key, title, *_rest in due({**plan(), 'festivals': [christmas]}, date(2026, 11, 20))
                     if key.startswith('festival:christmas'))
        self.assertEqual(title, 'Christmas and New Year is about 5 weeks away')
        # Too early for any of them.
        self.assertEqual(due(plan(festival_start='2027-06-01', renewal='2026-12-20', sip='2026-12-20', trip='2027-02-01'),
                             date(2026, 11, 20)), [])

    def test_no_reminder_carries_an_amount(self):
        for _key, title, body, _kind, _day in due(plan(), date(2026, 11, 20)):
            text = telegram_text(title, body)
            self.assertNotIn('₹', text)
            self.assertNotIn('Rs', text)
            self.assertNotIn('Netflix', text)  # nor a merchant name
            for amount in ('9000', '9,000', '649', '6000', '6,000', '1500'):
                self.assertNotIn(amount, text)
            self.assertIn(DISCLAIMER, text)


class _FixedClock(datetime):
    """The route's clock on 20 Nov 2026, the day these invented events are
    planned around (REGRESSION: with the real clock this test broke on 23 Nov,
    when two of its events had passed)."""
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 11, 20, 12, 0, tzinfo=tz)


class StoreTests(ApiBase):
    def setUp(self):
        super().setUp()
        clock = patch('api.ledger.datetime', _FixedClock)
        clock.start()
        self.addCleanup(clock.stop)

    def test_each_reminder_once_dismiss_and_purge(self):
        client = self.client_for(self.settings)
        reminders = due(plan(), date(2026, 11, 20))
        with connection(self.settings.db_path) as conn:
            self.assertEqual(len(record(conn, A, reminders, 'x')), 4)
            self.assertEqual(record(conn, A, reminders, 'y'), [])  # never twice
        listed = client.get('/ledger/reminders').json()
        self.assertEqual(listed['disclaimer'], DISCLAIMER)
        keys = [item['reminder_key'] for item in listed['reminders']]
        self.assertEqual(len(keys), 4)
        dismissed = client.post('/ledger/reminders/' + keys[0] + '/dismiss')
        self.assertEqual(dismissed.status_code, 200)
        self.assertEqual(client.post('/ledger/reminders/' + keys[0] + '/dismiss').status_code, 404)
        self.assertNotIn(keys[0], [item['reminder_key'] for item in client.get('/ledger/reminders').json()['reminders']])
        with connection(self.settings.db_path) as conn:
            self.assertEqual(active(conn, A, date(2027, 6, 1)), [])  # events in the past are not shown
        manager = self.connected()
        token, _ = manager.open_session()
        browser, _ = manager.session(token)
        manager.purge(browser, Mock())
        with connection(self.settings.db_path) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM plan_reminders').fetchone()[0], 0)
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)


class RunTests(ApiBase):
    def step(self, send, telegram=True, clock=None):
        import src.plan_reminders as module
        module._LAST_RUN.clear()
        manager = self.connected()
        context = manager.worker_context()
        token, _job = claim_cycle(manager, context)
        return run(manager, context, token, fence=fence, plan_for=lambda conn, account, today: plan(), send=send,
                   telegram=telegram, clock=clock or (lambda: 0.0), today=date(2026, 11, 20))

    def test_telegram_sends_each_once_and_stops_when_blocked(self):
        sent = []
        send = lambda sender, subject, text: sent.append((subject, text)) or Delivery('sent', message_id='1')
        self.assertEqual(self.step(send), {'created': 4, 'sent': 4})
        self.assertTrue(all(DISCLAIMER in text and '₹' not in text for _subject, text in sent))
        self.assertEqual(self.step(send), {'created': 0, 'sent': 0})  # nothing twice
        with connection(self.settings.db_path) as conn:
            self.assertEqual({row[0] for row in conn.execute('SELECT telegram_state FROM plan_reminders')}, {'sent'})

    def test_telegram_not_set_up_keeps_reminders_for_later(self):
        # REGRESSION: "not configured" was treated as a final refusal.
        unconfigured = Mock(return_value=Delivery('blocked', 'notification_unconfigured'))
        self.assertEqual(self.step(unconfigured)['sent'], 0)
        with connection(self.settings.db_path) as conn:
            rows = conn.execute('SELECT telegram_state, telegram_attempts FROM plan_reminders').fetchall()
            self.assertTrue(rows and all(tuple(row) == ('pending', 0) for row in rows))
        ready = Mock(return_value=Delivery('sent', message_id='1'))
        self.assertEqual(self.step(ready)['sent'], len(rows))  # sent once Telegram is set up

    def test_off_by_default_and_hourly(self):
        send = Mock()
        self.assertEqual(self.step(send, telegram=False)['created'], 4)
        send.assert_not_called()
        import src.plan_reminders as module
        manager = self.connected()
        context = manager.worker_context()
        module._LAST_RUN[context.account_id] = 0.0
        token, _job = claim_cycle(manager, context)
        result = run(manager, context, token, fence=fence, plan_for=Mock(side_effect=AssertionError('too soon')),
                     send=send, telegram=True, clock=lambda: 10.0)
        self.assertEqual(result, {'created': 0, 'sent': 0})

    def test_settings(self):
        self.assertFalse(Settings().plan_reminders_telegram_enabled)
        with self.assertRaisesRegex(ValueError, 'need the Money tab'):
            Settings(plan_reminders_telegram_enabled=True)
        with self.assertRaisesRegex(ValueError, 'local-only'):
            Settings(ledger_enabled=True, local_only=True, plan_reminders_telegram_enabled=True)


if __name__ == '__main__':
    unittest.main()
