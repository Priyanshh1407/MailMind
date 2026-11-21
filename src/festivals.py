"""Festival dates and the spending window around each one.

The dates are looked up, not calculated: most of these festivals follow the
Hindu lunisolar calendar, whose day depends on regional rules (which tithi
holds at sunrise, at midday or at dusk), so a local calculation is easily a
day out. 2026-2027 were checked on 20 Nov 2026 and 2028-2030 on 21 Nov 2026
against several published calendars (central-government holiday lists, Drik
Panchang and other New Delhi panchangs, timeanddate.com) and kept only where
they agree. Where they did not agree on the day, the New Delhi panchang day
is used and the year is listed in `unsure`, so the page says the date can
move by a day (Raksha Bandhan 2029: 24 Aug in New Delhi panchangs, 23 Aug
in general calendars). The first day of Durga
Puja differed between sources, so it is not used; Navratri to Dussehra is
tracked instead. At the owner's request (20 Nov 2026) the calendar does not
include Eid or other Muslim festivals. A festival whose date depends on a
moon sighting would set `moon`, which the page then shows.

Each festival has a window: the days around it when festival spending
happens (Diwali shopping starts weeks before; Holi is a few days). The
windows are shown to the user exactly, and two festivals never share a
day, so no payment is counted for two festivals.

To add a year, add its dates here; nothing else changes. The plan names any
festival whose next date is missing (never a silent gap), and
tests/test_festivals.py fails once the table covers less than a year ahead
of the real date, so the table is topped up before anyone notices.
"""
from dataclasses import dataclass
from datetime import date, timedelta

CHECKED_ON = '2026-11-21'


@dataclass(frozen=True)
class Festival:
    key: str
    name: str
    dates: dict           # year -> the festival day
    before: int           # window days before the festival day
    after: int            # window days after it
    starts: dict = None   # year -> a window start that is a date of its own (Navratri)
    moon: bool = False    # the date depends on the moon sighting
    unsure: frozenset = frozenset()  # years whose day the calendars disagree on by a day

    def window(self, year):
        day = self.dates.get(year)
        if day is None:
            return None
        start = (self.starts or {}).get(year) or day - timedelta(days=self.before)
        return start, day + timedelta(days=self.after)


def _fixed(month, day, years=range(2025, 2031)):
    return {year: date(year, month, day) for year in years}


FESTIVALS = (
    Festival('pongal', 'Makar Sankranti / Pongal', {2026: date(2026, 1, 14), 2027: date(2027, 1, 15),
             2028: date(2028, 1, 15), 2029: date(2029, 1, 14), 2030: date(2030, 1, 14)}, 5, 1),
    Festival('holi', 'Holi', {2026: date(2026, 3, 4), 2027: date(2027, 3, 23), 2028: date(2028, 3, 11),
             2029: date(2029, 3, 1), 2030: date(2030, 3, 20)}, 6, 1),
    Festival('onam', 'Onam', {2026: date(2026, 8, 26), 2027: date(2027, 9, 12), 2028: date(2028, 9, 1),
             2029: date(2029, 8, 22), 2030: date(2030, 9, 9)}, 9, 1),
    Festival('raksha_bandhan', 'Raksha Bandhan', {2026: date(2026, 8, 28), 2027: date(2027, 8, 17),
             2028: date(2028, 8, 5), 2029: date(2029, 8, 24), 2030: date(2030, 8, 13)}, 6, 0,
             unsure=frozenset({2029})),
    Festival('ganesh_chaturthi', 'Ganesh Chaturthi', {2026: date(2026, 9, 14), 2027: date(2027, 9, 4),
             2028: date(2028, 8, 23), 2029: date(2029, 9, 11), 2030: date(2030, 9, 1)}, 6, 2),
    Festival('navratri_dussehra', 'Navratri and Dussehra', {2026: date(2026, 10, 20), 2027: date(2027, 10, 9),
             2028: date(2028, 9, 27), 2029: date(2029, 10, 16), 2030: date(2030, 10, 6)}, 9, 1,
             starts={2026: date(2026, 10, 11), 2027: date(2027, 9, 30), 2028: date(2028, 9, 19),
                     2029: date(2029, 10, 8), 2030: date(2030, 9, 28)}),
    Festival('diwali', 'Diwali', {2026: date(2026, 11, 8), 2027: date(2027, 10, 29), 2028: date(2028, 10, 17),
             2029: date(2029, 11, 5), 2030: date(2030, 10, 26)}, 20, 2),
    Festival('christmas_new_year', 'Christmas and New Year', _fixed(12, 25), 14, 7),
)


def occurrences(first, last):
    """Every festival day between two dates, each with its window, sorted.
    A window is cut short where an earlier festival's window ends, so no day
    belongs to two festivals."""
    found = []
    for festival in FESTIVALS:
        for year in range(first.year - 1, last.year + 2):
            window = festival.window(year)
            if window and first <= festival.dates[year] <= last:
                found.append((festival, festival.dates[year], window))
    found.sort(key=lambda item: item[2][0])
    result, previous_end = [], None
    for festival, day, (start, end) in found:
        if previous_end is not None and start <= previous_end:
            start = previous_end + timedelta(days=1)
        if start > end:
            continue
        result.append({'key': festival.key, 'name': festival.name, 'day': day, 'start': start, 'end': end,
                       'moon': festival.moon or day.year in festival.unsure})
        previous_end = max(previous_end or end, end)
    return result


def previous(key, before_day):
    """The same festival's most recent day before `before_day`, or None."""
    festival = next(item for item in FESTIVALS if item.key == key)
    days = sorted(day for day in festival.dates.values() if day < before_day)
    return days[-1] if days else None


def missing(first, last):
    """Festivals with no known day between two dates, each with the last year
    the table has. The plan shows these, so a gap in the table is never silent."""
    return [{'name': festival.name, 'known_until': max(festival.dates)} for festival in FESTIVALS
            if not any(first <= day <= last for day in festival.dates.values())]


def covered_until():
    """The last day the table vouches for: every festival's latest known day,
    whichever comes first. Past it, some festival has no date at all."""
    return min(max(festival.dates.values()) for festival in FESTIVALS)
