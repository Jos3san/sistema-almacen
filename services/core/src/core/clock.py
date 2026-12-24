"""The business's calendar: what "today" means in Lima, whatever the server's time zone."""

from datetime import UTC, date, datetime, time, timedelta, timezone

# Lima has no daylight saving time: UTC-5 all year. A fixed offset avoids
# depending on the time zone database of the operating system.
LIMA = timezone(timedelta(hours=-5), "America/Lima")


def today() -> date:
    """Today's date in Lima. After 7 p.m. it is already tomorrow in UTC."""
    return datetime.now(LIMA).date()


def day_start(day: date) -> datetime:
    """The moment a Lima day begins, to filter by the stored date and time."""
    return datetime.combine(day, time.min, LIMA).astimezone(UTC)
