"""Festival dates and the spending window around each one.

The dates were checked on 20 Nov 2026 against several published calendars
(central-government holiday lists, Drik Panchang-based calendars,
timeanddate.com) and kept only where they agree. The first day of Durga
Puja differed between sources, so it is not used; Navratri to Dussehra is
tracked instead. At the owner's request (20 Nov 2026) the calendar does not
include Eid or other Muslim festivals. A festival whose date depends on a
moon sighting would set `moon`, which the page then shows.

Each festival has a window: the days around it when festival spending
happens (Diwali shopping starts weeks before; Holi is a few days). The
windows are shown to the user exactly, and two festivals never share a
day, so no payment is counted for two festivals.

To add a year, add its dates here; nothing else changes.
"""
from dataclasses import dataclass
from datetime import date, timedelta

CHECKED_ON = '2026-11-20'


@dataclass(frozen=True)
class Festival:
    key: str
    name: str
    dates: dict           # year -> the festival day
    before: int           # window days before the festival day
    after: int            # window days after it
    starts: dict = None   # year -> a window start that is a date of its own (Navratri)
    moon: bool = False    # the date depends on the moon sighting

    def window(self, year):
        day = self.dates.get(year)
        if day is None:
            return None
        start = (self.starts or {}).get(year) or day - timedelta(days=self.before)
        return start, day + timedelta(days=self.after)


def _fixed(month, day, years=range(2025, 2031)):
    return {year: date(year, month, day) for year in years}


FESTIVALS = (
    Festival('pongal', 'Makar Sankranti / Pongal', {2026: date(2026, 1, 14), 2027: date(2027, 1, 15)}, 5, 1),
    Festival('holi', 'Holi', {2026: date(2026, 3, 4), 2027: date(2027, 3, 23)}, 6, 1),
    Festival('onam', 'Onam', {2026: date(2026, 8, 26), 2027: date(2027, 9, 12)}, 9, 1),
    Festival('raksha_bandhan', 'Raksha Bandhan', {2026: date(2026, 8, 28), 2027: date(2027, 8, 17)}, 6, 0),
    Festival('ganesh_chaturthi', 'Ganesh Chaturthi', {2026: date(2026, 9, 14), 2027: date(2027, 9, 4)}, 6, 2),
    Festival('navratri_dussehra', 'Navratri and Dussehra', {2026: date(2026, 10, 20), 2027: date(2027, 10, 9)}, 9, 1,
             starts={2026: date(2026, 10, 11), 2027: date(2027, 9, 30)}),
    Festival('diwali', 'Diwali', {2026: date(2026, 11, 8), 2027: date(2027, 10, 29)}, 20, 2),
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
                       'moon': festival.moon})
        previous_end = max(previous_end or end, end)
    return result


def previous(key, before_day):
    """The same festival's most recent day before `before_day`, or None."""
    festival = next(item for item in FESTIVALS if item.key == key)
    days = sorted(day for day in festival.dates.values() if day < before_day)
    return days[-1] if days else None
