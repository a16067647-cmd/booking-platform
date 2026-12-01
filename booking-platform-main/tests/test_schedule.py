from datetime import date, time
from core.schedule import parse_working_hours


def test_unselected_weekday_is_closed_not_defaulted():
    hours = {"mon": {"start": "09:00", "end": "18:00"}}
    assert parse_working_hours(hours, date(2026, 11, 30)) == (time(9), time(18))
    # 2026-12-06 is Sunday and was not selected.
    assert parse_working_hours(hours, date(2026, 12, 6)) is None


def test_invalid_or_non_quarter_hour_schedule_is_closed():
    assert parse_working_hours({"mon": {"start": "18:00", "end": "09:00"}}, date(2026, 12, 7)) is None
    assert parse_working_hours({"mon": {"start": "09:10", "end": "18:00"}}, date(2026, 12, 7)) is None
    assert parse_working_hours({}, date(2026, 12, 7)) is None
