from __future__ import annotations

from datetime import date, timedelta
from typing import Collection


def previous_open_day(value: date, holidays: Collection[date]) -> date:
    candidate = value - timedelta(days=1)
    while candidate in holidays:
        candidate -= timedelta(days=1)
    return candidate


def actual_delivery_date(
    store: str, original_date: date, yellow_stores: Collection[str], holidays: Collection[date]
) -> date:
    if store in yellow_stores and original_date in holidays:
        return previous_open_day(original_date, holidays)
    return original_date


def calculate_work_date(
    store: str, actual_date: date, pink_stores: Collection[str]
) -> date:
    if store in pink_stores:
        return actual_date - timedelta(days=1)
    return actual_date
