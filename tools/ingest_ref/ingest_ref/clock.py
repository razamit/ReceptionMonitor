"""Time in the model. `now` is whole seconds since the Unix epoch (UTC). Every "day" is
the calendar date in Israel (Asia/Jerusalem); every week is the ISO week of that date.
Israel offsets are whole hours, so Israel midnight is always a UTC hour boundary."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

ISRAEL = ZoneInfo("Asia/Jerusalem")
DAY_S = 86400
HOUR_S = 3600


def to_local(now: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(now, tz=dt.timezone.utc).astimezone(ISRAEL)


def from_local(year, month, day, hour=0, minute=0, second=0) -> int:
    return int(dt.datetime(year, month, day, hour, minute, second, tzinfo=ISRAEL).timestamp())


def local_date(now: int) -> dt.date:
    return to_local(now).date()


def date_str(now: int) -> str:
    return local_date(now).isoformat()


def next_local_midnight(now: int) -> int:
    d = local_date(now) + dt.timedelta(days=1)
    return from_local(d.year, d.month, d.day)


def hour_start(now: int) -> int:
    return now - now % HOUR_S


def ceil_hour(t: int) -> int:
    """The first whole UTC hour at or after t. Stored expiry times are on the hour (W05
    constraints rides_open_until_on_hour and ride_stubs_expires_at_on_hour)."""
    return -(-t // HOUR_S) * HOUR_S


def week_label(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def week_monday(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.isoweekday() - 1)


def batch_month(d: dt.date) -> dt.date:
    """Month that a received ISO week belongs to: the month of its Thursday, so every
    upload of one week falls in the same month (needed for the shuffle property)."""
    thu = week_monday(d) + dt.timedelta(days=3)
    return dt.date(thu.year, thu.month, 1)


def month_label(first: dt.date) -> str:
    return f"{first.year}-M{first.month:02d}"


def next_month(first: dt.date) -> dt.date:
    return dt.date(first.year + (first.month == 12), first.month % 12 + 1, 1)


def parse_started_hour(text: str):
    """(epoch, ok) for a started_hour string that already matches the schema pattern.
    ok is False for an impossible date or an offset other than Israel's at that moment."""
    try:
        t = dt.datetime.fromisoformat(text)
    except ValueError:
        return None, False
    epoch = int(t.timestamp())
    ok = t.utcoffset() == to_local(epoch).utcoffset()
    return epoch, ok


def started_hour_text(epoch: int) -> str:
    """started_hour of a moment: the Israel hour that contains it, with its offset."""
    loc = to_local(epoch).replace(minute=0, second=0, microsecond=0)
    return loc.isoformat()


def day_part(local_hour: int) -> str:
    if 5 <= local_hour <= 9:
        return "05-10"
    if 10 <= local_hour <= 14:
        return "10-15"
    if 15 <= local_hour <= 19:
        return "15-20"
    return "20-05"


def day_type(d: dt.date) -> str:
    wd = d.isoweekday()  # Monday 1 .. Sunday 7
    return "friday" if wd == 5 else ("saturday" if wd == 6 else "weekday")
