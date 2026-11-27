"""Reminders from Plan ahead: in the app, and optionally on Telegram.

The worker works out what is coming (src/plan_ahead.py) and creates a
reminder once for each of:

- every festival: 8 weeks before its spending window starts, and again 2
  weeks before. With an amount to set aside, the reminder points to it;
  without one (no history yet), it says the festival is approaching, may
  bring extra expenses, and to check the budget and be ready;
- a subscription renewal: 3 days before;
- an SIP debit: 2 days before;
- a trip: 14 days before.

Each reminder is stored once (its key names the event and the step), so it
is never repeated. The app shows the ones still ahead until you dismiss
them. A Telegram reminder carries no amount and no merchant name, only the
event and where to look: Money amounts never leave this computer. Every
reminder says it is a projection from previous spending habits.
"""
from datetime import date, timedelta
import time

DISCLAIMER = ('Calculated from your previous spending habits in your saved mail. Your actual spending may differ; '
              'this is not financial advice.')
# Nearest step first: at two weeks the 2-week reminder is due, not the 8-week one again.
FESTIVAL_STEPS = ((14, '2w', 'about 2 weeks'), (56, '8w', 'about 8 weeks'))
RENEWAL_DAYS = 3
SIP_DAYS = 2
TRIP_DAYS = 14
CARD_BILL_STEPS = (5, 1, 0)  # days before a credit-card bill's due date
RUN_EVERY_SECONDS = 3600
MAX_TELEGRAM_ATTEMPTS = 3
_LAST_RUN = {}


def _days(day, today):
    return (date.fromisoformat(day) - today).days


def _nice(day):
    """'2027-10-10' -> '10 Oct 2027' (a date written with digits and dashes
    would be masked as an account number on its way to Telegram)."""
    value = date.fromisoformat(day)
    return f'{value.day} {value.strftime("%b %Y")}'


def _away(days):
    """How far off the festival day really is, in words."""
    if days <= 1:
        return 'tomorrow' if days == 1 else 'today'
    if days < 14:
        return f'in {days} days'
    return f'about {round(days / 7)} weeks away'


def due(plan, today):
    """The reminders due today from a plan: (key, title, body, kind, event_day)."""
    found = []
    for item in plan['festivals']:
        tip = item.get('suggestion')
        until = _days(item['window']['from'], today)
        for days, step, _words in FESTIVAL_STEPS:
            if 0 < until <= days:
                starts = _nice(item['window']['from'])
                if tip and tip.get('weeks'):
                    body = (f"Spending around {item['name']} usually starts on {starts}. Open Money, Plan ahead, to see "
                            'what to set aside each week.')
                else:
                    body = (f"{item['name']} is approaching (festival spending usually starts around {starts}). It may "
                            'bring some extra expenses this month, so check your budget and be ready.')
                # The step (2w/8w) only decides when to remind; the title says
                # how far the festival day really is (REGRESSION: on 20 Nov,
                # Christmas, 35 days away, was titled "about 8 weeks away").
                found.append((f"festival:{item['key']}:{item['day']}:{step}",
                              f"{item['name']} is {_away(_days(item['day'], today))}", body,
                              'festival', item['day']))
                break  # only the nearest step that is due
    for item in plan['upcoming']['items']:
        until = _days(item['day'], today)
        if item['kind'] == 'renewal' and 0 <= until <= RENEWAL_DAYS:
            found.append((f"renewal:{item['name']}:{item['day']}", 'A subscription renews soon',
                          f"A subscription renews on {_nice(item['day'])}. Open Money, Plan ahead, for the amount.",
                          'renewal', item['day']))
        if item['kind'] == 'sip' and 0 <= until <= SIP_DAYS:
            found.append((f"sip:{item['day']}", 'An SIP debit is coming',
                          f"An SIP debit is due on {_nice(item['day'])}{' (expected)' if 'expected' in item['name'] else ''}. "
                          'Keep the money in the account. Open Money, Plan ahead, for the amount.', 'sip', item['day']))
    for bill in plan.get('card_bills', []):
        if bill['status'] != 'due' or not bill['due_on']:
            continue  # paid, overdue (already past every step) or no readable date
        until = _days(bill['due_on'], today)
        step = next((days for days in CARD_BILL_STEPS if until <= days), None)
        if step is not None and until >= 0:
            # No card name and no amount: the same text goes to Telegram.
            title = 'A credit-card bill is due today' if until == 0 else (
                'A credit-card bill is due tomorrow' if until == 1 else f'A credit-card bill is due in {until} days')
            found.append((f"card_bill:{bill['email_id']}:{step}", title,
                          f"A credit-card bill is due on {_nice(bill['due_on'])}. Pay at least the minimum to avoid a late "
                          'fee. Open Money, Plan ahead, for the amount.', 'card_bill', bill['due_on']))
    for trip in plan['trips']['upcoming']:
        until = _days(trip['day'], today)
        if 0 <= until <= TRIP_DAYS:
            found.append((f"trip:{trip['provider']}:{trip['day']}", 'A trip is coming up',
                          f"You have a booking for {_nice(trip['day'])}. Open Money, Plan ahead, to see what to set aside.",
                          'trip', trip['day']))
    return found


def record(conn, account_id, reminders, stamp):
    """Store reminders not seen before; returns the new keys."""
    new = []
    for key, title, body, kind, day in reminders:
        cursor = conn.execute(
            """INSERT INTO plan_reminders(account_id,reminder_key,kind,title,body,event_day,created_at)
               VALUES (?,?,?,?,?,?,?) ON CONFLICT(account_id,reminder_key) DO NOTHING""",
            (account_id, key, kind, title, body, day, stamp))
        if cursor.rowcount:
            new.append(key)
    return new


def active(conn, account_id, today):
    """Reminders for events still ahead (or today) that you have not dismissed."""
    return [dict(row) for row in conn.execute(
        """SELECT reminder_key,kind,title,body,event_day,created_at FROM plan_reminders
           WHERE account_id=? AND dismissed_at IS NULL AND event_day>=? ORDER BY event_day,reminder_key LIMIT 20""",
        (account_id, today.isoformat()))]


def telegram_text(title, body):
    return f'{title}. {body} {DISCLAIMER}'


def run(manager, context, token, *, fence, plan_for, send, telegram, now=None, clock=time.monotonic, today=None):
    """One worker step, at most hourly per account: create due reminders, and
    send unsent ones to Telegram when that is switched on."""
    from .database import utc_timestamp
    if clock() - _LAST_RUN.get(context.account_id, float('-inf')) < RUN_EVERY_SECONDS:
        return {'created': 0, 'sent': 0}
    _LAST_RUN[context.account_id] = clock()
    with manager.guard(context) as conn:  # fence() writes the worker's heartbeat
        fence(manager, context, token, conn)
        plan = plan_for(conn, context.account_id, today)
    today = today or date.fromisoformat(plan['today'])
    with manager.guard(context) as conn:
        fence(manager, context, token, conn)
        created = record(conn, context.account_id, due(plan, today), utc_timestamp())
        pending = [dict(row) for row in conn.execute(
            """SELECT reminder_key,title,body FROM plan_reminders WHERE account_id=? AND telegram_state='pending'
               AND telegram_attempts<? AND event_day>=? ORDER BY event_day LIMIT 5""",
            (context.account_id, MAX_TELEGRAM_ATTEMPTS, today.isoformat()))] if telegram else []
    sent = 0
    for row in pending:
        delivery = send('MailMind', row['title'], telegram_text('Plan ahead', row['body']))
        state = getattr(delivery, 'status', None)
        if getattr(delivery, 'code', None) == 'notification_unconfigured':
            # REGRESSION: Telegram not set up yet answered "blocked", which was
            # final, so reminders made before setup were never sent. Keep them
            # pending, without using an attempt, until the bot is configured.
            break
        with manager.guard(context) as conn:
            fence(manager, context, token, conn)
            conn.execute(
                """UPDATE plan_reminders SET telegram_attempts=telegram_attempts+1,
                   telegram_state=CASE WHEN ?='sent' THEN 'sent' WHEN ?='blocked' THEN 'blocked' ELSE 'pending' END
                   WHERE account_id=? AND reminder_key=?""", (state, state, context.account_id, row['reminder_key']))
        sent += state == 'sent'
    return {'created': len(created), 'sent': sent}
