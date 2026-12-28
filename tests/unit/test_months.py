from datetime import date

from elec_fr.months import month_range, next_month


def test_next_month_crosses_the_year():
    assert next_month(date(2024, 12, 1)) == date(2025, 1, 1)
    assert next_month(date(2024, 11, 1)) == date(2024, 12, 1)


def test_month_range_includes_both_ends():
    assert month_range(date(2024, 11, 30), date(2025, 1, 1)) == [
        date(2024, 11, 1),
        date(2024, 12, 1),
        date(2025, 1, 1),
    ]
    assert month_range(date(2025, 2, 1), date(2025, 1, 31)) == []
