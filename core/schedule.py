"""Pure working-hours validation shared by availability and booking creation."""
from datetime import date, time

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def parse_working_hours(working_hours: dict | None, target_date: date) -> tuple[time, time] | None:
    """Return valid opening/closing times; absent weekdays are non-working days."""
    if not isinstance(working_hours, dict):
        return None
    day = working_hours.get(WEEKDAYS[target_date.weekday()])
    if not isinstance(day, dict):
        return None
    try:
        opening = time.fromisoformat(day["start"])
        closing = time.fromisoformat(day["end"])
        if opening >= closing or opening.minute % 15 != 0 or opening.second or closing.second:
            return None
        return opening, closing
    except (ValueError, TypeError, KeyError):
        return None
