"""Plan ahead: what is coming, and what to set aside for it, from your own
history. Nothing here is estimated without saying how.

Festivals. For each festival in the next twelve months, the same festival's
window last year is looked up. If your saved mail covers that whole window,
MailMind adds up the counted payments in it (each listed), and compares
them with your usual spending: the daily average of the 90 days before,
leaving out days of other festivals. The extra over usual is what the
festival cost you; spread over the weeks left, it is what to set aside each
week. Without a usual to compare with, the whole window total is used, and
the suggestion says so. If your mail does not reach back to last year's
festival, nothing is suggested.

Trips. Flight, train, bus and hotel booking emails (from a travel site, or
any booking counted under Travel, whoever sold it) are read for the journey
or check-in date (cancelled bookings are skipped). For an upcoming trip, the
suggestion is the average of what you spent in the seven days from
departure on your past trips, if there are any, set aside by the week.

The next 30 days. Active subscriptions that renew, at their last charged
price, and SIP debits: a debit notice's date when one is known, otherwise
the next monthly date when your last months were confirmed at the same
amount (marked "expected").

All amounts are whole paise; a weekly amount is rounded up, so the weeks
always cover the total.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.utils import parseaddr
from fractions import Fraction
import re

from .festivals import CHECKED_ON, missing, occurrences, previous

BASELINE_DAYS = 90
MIN_BASELINE_DAYS = 30
TRIP_DAYS = 7
HORIZON_DAYS = 365
UPCOMING_DAYS = 30

TRAVEL_DOMAINS = ('irctc.co.in', 'makemytrip.com', 'goibibo.com', 'cleartrip.com', 'yatra.com', 'ixigo.com',
                  'easemytrip.com', 'goindigo.in', 'airindia.com', 'airindia.in', 'akasaair.com', 'spicejet.com',
                  'airvistara.com', 'oyorooms.com', 'oyo.com', 'airbnb.com', 'airbnb.co.in', 'booking.com', 'agoda.com',
                  'redbus.in', 'abhibus.com', 'confirmtkt.com', 'trainman.in', 'zingbus.com', 'intrcity.com')
_BOOKED = re.compile(r'(?i)\b(?:booking (?:is |has been )?confirmed|booking confirmation|e-?ticket|your (?:trip|booking|'
                     r'itinerary)|pnr(?: no\.?| number)?|booking id|reservation (?:is |has been )?confirmed|ticket (?:is |has been )?'
                     r'(?:confirmed|booked))\b')
_CANCELLED = re.compile(r'(?i)\b(?:booking (?:is |has been )?cancel+ed|cancel+ation (?:confirmed|successful)|'
                        r'ticket (?:is |has been )?cancel+ed|refund (?:has been )?initiated)\b')
_MONTH = r'(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*'
_DATE = (r'(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s*)?(?:\d{1,2}[\s\-/.]' + _MONTH + r'[\s\-/.,]*\d{4}|'
         + _MONTH + r'\s+\d{1,2},?\s*\d{4}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4}|\d{4}-\d{2}-\d{2})')
_WHEN = re.compile(r'(?i)\b(?:date of journey|journey date|departure(?: date)?|departs?(?: on)?|travel date|'
                   r'check-?in(?: date)?|boarding date|flight date|date of travel)\s*[:\-]?\s*(?:on\s*)?(' + _DATE + ')')


def _parse_date(text):
    text = re.sub(r'(?i)^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s*', '', text.strip())
    text = re.sub(r'(?i)\bsept\b', 'sep', re.sub(r'[\s\-/.,]+', ' ', text)).strip()
    for pattern in ('%d %b %Y', '%d %B %Y', '%b %d %Y', '%B %d %Y', '%d %m %Y', '%Y %m %d'):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _ceil_div(amount, parts):
    return -(-amount // parts)


def _money_rows(entries, start, end, local_day):
    return [entry for entry in entries if entry['status'] == 'counted' and entry['reason'] == 'spent'
            and entry['currency'] == 'INR' and start <= local_day(entry['occurred_at']) <= end]


@dataclass
class Context:
    entries: list          # the Money book's rows
    local_day: object      # occurred_at -> local date
    first_mail: date       # the oldest saved email's local date
    today: date


def _baseline(context, window_start, festival_days):
    """Usual spending per day: the 90 days before the window, leaving out
    days inside any festival window. None if fewer than 30 such days are
    covered by the saved mail."""
    start = max(window_start - timedelta(days=BASELINE_DAYS), context.first_mail)
    days = [start + timedelta(days=offset) for offset in range((window_start - start).days)]
    days = [day for day in days if day not in festival_days]
    if len(days) < MIN_BASELINE_DAYS:
        return None
    allowed = set(days)
    total = sum(entry['amount_minor'] for entry in _money_rows(context.entries, start, window_start - timedelta(days=1),
                                                              context.local_day)
                if context.local_day(entry['occurred_at']) in allowed)
    return {'from': start, 'to': window_start - timedelta(days=1), 'days': len(days), 'total_minor': total,
            'per_day': Fraction(total, len(days))}


def festival_plan(context):
    upcoming = occurrences(context.today, context.today + timedelta(days=HORIZON_DAYS))
    history = occurrences(context.today - timedelta(days=HORIZON_DAYS + 60), context.today + timedelta(days=HORIZON_DAYS))
    festival_days = {item['start'] + timedelta(days=offset) for item in history
                     for offset in range((item['end'] - item['start']).days + 1)}
    plans = []
    for item in upcoming:
        last_day = previous(item['key'], item['day'])
        last = next((other for other in history if other['key'] == item['key'] and other['day'] == last_day), None)
        plan = {'key': item['key'], 'name': item['name'], 'day': item['day'].isoformat(),
                'window': {'from': item['start'].isoformat(), 'to': item['end'].isoformat()}, 'moon': item['moon'],
                'days_away': (item['day'] - context.today).days, 'last': None, 'suggestion': None, 'why_none': None,
                'ongoing': item['start'] <= context.today}
        if plan['ongoing']:
            # Festival spending has already begun: it is happening now, and
            # there are no weeks left to set money aside (REGRESSION: this
            # read as "starts within a week" with a negative week count).
            plan['why_none'] = (f"{item['name']} is on now: festival spending usually began on "
                                f"{item['start'].isoformat()}, so there is nothing left to set aside week by week.")
            plans.append(plan)
            continue
        if last is None:
            plan['why_none'] = 'MailMind has no date for last year\'s ' + item['name'] + '.'
            plans.append(plan)
            continue
        window_days = (last['end'] - last['start']).days + 1
        plan['last'] = {'day': last['day'].isoformat(), 'from': last['start'].isoformat(), 'to': last['end'].isoformat(),
                        'days': window_days}
        if context.first_mail > last['start']:
            plan['why_none'] = (f'Your saved mail starts on {context.first_mail.isoformat()}, after last year\'s '
                                f'{item["name"]} window began ({last["start"].isoformat()}), so there is nothing to base a '
                                'suggestion on. Nothing is estimated.')
            plans.append(plan)
            continue
        rows = _money_rows(context.entries, last['start'], last['end'], context.local_day)
        total = sum(entry['amount_minor'] for entry in rows)
        categories = {}
        for entry in rows:
            categories[entry['category_label']] = categories.get(entry['category_label'], 0) + entry['amount_minor']
        plan['last'].update({'total_minor': total, 'count': len(rows),
                             'payments': [{'entry_id': entry['entry_id'], 'email_id': entry['email_id'],
                                           'merchant': entry['merchant_display'], 'category': entry['category_label'],
                                           'occurred_at': entry['occurred_at'], 'amount_minor': entry['amount_minor']}
                                          for entry in rows][:50],
                             'by_category': [{'category': name, 'amount_minor': amount}
                                             for name, amount in sorted(categories.items(), key=lambda pair: -pair[1])]})
        baseline = _baseline(context, last['start'], festival_days - {last['start'] + timedelta(days=offset)
                                                                      for offset in range(window_days)})
        if baseline is not None:
            usual = int(baseline['per_day'] * window_days + Fraction(1, 2))
            amount, basis = max(0, total - usual), 'extra over usual'
            plan['last']['usual'] = {'from': baseline['from'].isoformat(), 'to': baseline['to'].isoformat(),
                                     'days': baseline['days'], 'total_minor': baseline['total_minor'],
                                     'per_day_minor': int(baseline['per_day'] + Fraction(1, 2)),
                                     'for_window_minor': usual}
        else:
            amount, basis = total, 'whole window'
        weeks = (item['start'] - context.today).days // 7
        if amount == 0:
            plan['why_none'] = ('Last year you spent no more than usual around ' + item['name'] + ', so nothing extra '
                                'needs setting aside.') if total else 'No counted payments in last year\'s window.'
        elif weeks < 1:
            plan['why_none'] = item['name'] + ' starts within a week: too close to set money aside week by week.'
            plan['suggestion'] = {'amount_minor': amount, 'basis': basis, 'weeks': 0, 'weekly_minor': amount,
                                  'covers_minor': amount}
        else:
            weekly = _ceil_div(amount, weeks)
            plan['suggestion'] = {'amount_minor': amount, 'basis': basis, 'weeks': weeks, 'weekly_minor': weekly,
                                  'covers_minor': weekly * weeks}
        plans.append(plan)
    return plans


def _domain(sender):
    return (parseaddr(sender or '')[1].rpartition('@')[2] or '').casefold()


def find_trips(rows, local_day):
    """Bookings with a journey or check-in date, one per provider and day
    (a booking sends several emails). Cancelled bookings are dropped."""
    trips, cancelled = {}, set()
    for row in rows:
        domain = _domain(row['sender'])
        site = next((item for item in TRAVEL_DOMAINS if domain == item or domain.endswith('.' + item)), None)
        if site is None and not row.get('provider'):
            continue
        text = re.sub(r'\s+', ' ', f"{row['subject'] or ''} {(row['body'] or '')[:20000]}")
        when = _WHEN.search(text)
        day = _parse_date(when.group(1)) if when else None
        if day is None:
            continue
        # 'irctc' for irctc.co.in (not 'co'); a booking from any other platform
        # is named by its seller ("IndiGo", "OYO").
        provider = site.split('.')[0] if site else row['provider']
        key = (provider, day)
        if _CANCELLED.search(text):
            cancelled.add(key)
            continue
        if not _BOOKED.search(text):
            continue
        trips.setdefault(key, {'provider': provider, 'day': day, 'emails': [], 'subject': (row['subject'] or '')[:120],
                               'booked_on': local_day(row['created_at'])})
        trips[key]['emails'].append(row['email_id'])
    return sorted((trip for key, trip in trips.items() if key not in cancelled), key=lambda trip: trip['day'])


def trip_plan(context, trips):
    past = [trip for trip in trips if trip['day'] < context.today and trip['day'] >= context.first_mail
            and trip['day'] + timedelta(days=TRIP_DAYS - 1) < context.today]
    measured = []
    for trip in past:
        booking = set(trip['emails'])
        rows = [entry for entry in _money_rows(context.entries, trip['day'], trip['day'] + timedelta(days=TRIP_DAYS - 1),
                                               context.local_day) if entry['email_id'] not in booking]
        measured.append({'provider': trip['provider'], 'day': trip['day'].isoformat(), 'count': len(rows),
                         'total_minor': sum(entry['amount_minor'] for entry in rows), 'email_id': trip['emails'][0]})
    average = int(Fraction(sum(item['total_minor'] for item in measured), len(measured)) + Fraction(1, 2)) if measured else None
    paid = {}
    for entry in context.entries:
        if entry['status'] == 'counted' and entry['reason'] == 'spent':
            paid[entry['email_id']] = paid.get(entry['email_id'], 0) + entry['amount_minor']
    upcoming = []
    for trip in trips:
        if not context.today <= trip['day'] <= context.today + timedelta(days=HORIZON_DAYS):
            continue
        weeks = (trip['day'] - context.today).days // 7
        suggestion = None
        if average:
            weekly = _ceil_div(average, weeks) if weeks >= 1 else average
            suggestion = {'amount_minor': average, 'weeks': weeks, 'weekly_minor': weekly,
                          'covers_minor': weekly * max(weeks, 1)}
        upcoming.append({'provider': trip['provider'], 'day': trip['day'].isoformat(),
                         'days_away': (trip['day'] - context.today).days, 'subject': trip['subject'],
                         'email_id': trip['emails'][0], 'emails': len(trip['emails']),
                         'booking_paid_minor': sum(paid.get(email_id, 0) for email_id in trip['emails']) or None,
                         'suggestion': suggestion,
                         'why_none': None if average else 'No past trip in your saved mail to compare with, so no amount '
                                                          'is suggested.'})
    return {'upcoming': upcoming, 'past': measured, 'average_minor': average, 'trip_days': TRIP_DAYS}


def next_month_day(day):
    month = day.month % 12 + 1
    year = day.year + (day.month == 12)
    last = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)).day
    return date(year, month, min(day.day, last))


def upcoming_plan(context, subscriptions, installments, schedules, card_bills=()):
    end = context.today + timedelta(days=UPCOMING_DAYS)
    items = []
    for item in subscriptions:
        renews = date.fromisoformat(item['renews_on'])
        if item['status'] == 'active' and item['currency'] == 'INR' and context.today <= renews <= end:
            items.append({'kind': 'renewal', 'name': item['merchant'], 'day': renews.isoformat(),
                          'amount_minor': item['amount_minor'], 'certainty': 'at its last charged price',
                          'email_id': item['email_id']})
    known = [item for item in schedules if item['debit_on'] and context.today <= item['debit_on'] <= end]
    for item in known:
        items.append({'kind': 'sip', 'name': 'SIP debit', 'day': item['debit_on'].isoformat(),
                      'amount_minor': item['amount_minor'], 'certainty': 'from the debit notice',
                      'email_id': item['email_id']})
    if not known:
        months = {}
        for item in installments:
            if item.source == 'distributor' and item.amount_minor is not None:
                key = item.trade_date.strftime('%Y-%m')
                total, day = months.get(key, (0, item.trade_date))
                months[key] = (total + item.amount_minor, max(day, item.trade_date))
        recent = [months[key] for key in sorted(months)][-2:]
        if len(recent) == 2 and recent[0][0] == recent[1][0]:
            expected = next_month_day(recent[1][1])
            while expected < context.today:
                expected = next_month_day(expected)
            if expected <= end:
                items.append({'kind': 'sip', 'name': 'SIP debit (expected)', 'day': expected.isoformat(),
                              'amount_minor': recent[1][0],
                              'certainty': 'expected: your last two months were each this amount on about this day',
                              'email_id': None})
    for bill in card_bills:
        if bill['status'] == 'due' and bill['currency'] == 'INR' and context.today.isoformat() <= bill['due_on'] <= end.isoformat():
            items.append({'kind': 'card_bill', 'name': f"Credit-card bill ({bill['issuer']})", 'day': bill['due_on'],
                          'amount_minor': bill['total_minor'], 'certainty': 'the total due on the statement',
                          'email_id': bill['email_id']})
    items.sort(key=lambda item: item['day'])
    return {'items': items, 'total_minor': sum(item['amount_minor'] for item in items), 'days': UPCOMING_DAYS}


def plan(context, subscriptions, installments, schedules, trips, card_bills=()):
    from .plan_reminders import DISCLAIMER
    return {'today': context.today.isoformat(), 'first_mail': context.first_mail.isoformat(), 'disclaimer': DISCLAIMER,
            'festival_dates_checked_on': CHECKED_ON, 'festivals': festival_plan(context),
            # Festivals whose next date is not in the table yet: named, never dropped silently.
            'festival_dates_missing': missing(context.today, context.today + timedelta(days=HORIZON_DAYS)),
            'trips': trip_plan(context, trips),
            'upcoming': upcoming_plan(context, subscriptions, installments, schedules, card_bills),
            'card_bills': list(card_bills)}
