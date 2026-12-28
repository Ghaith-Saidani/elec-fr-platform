"""UTC calendar months, represented by their first day."""

from datetime import UTC, date, datetime


def first_day(day: date) -> date:
    return date(day.year, day.month, 1)


def next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


def month_range(start: date, end: date) -> list[date]:
    """Every month from the one containing `start` to the one containing `end`, included."""
    months = []
    month = first_day(start)
    while month <= end:
        months.append(month)
        month = next_month(month)
    return months


def utc_midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)
