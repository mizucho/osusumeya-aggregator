from dataclasses import replace
from datetime import date
from decimal import Decimal

from osusumeya.aggregator import aggregate_orders, totals_by_date_product
from osusumeya.calendar import calculate_work_date
from osusumeya.models import ParsedOrder


BASIS_DATE = date(2026, 7, 25)


def order(store: str, delivery_date: date, quantity: str = "1") -> ParsedOrder:
    return ParsedOrder(
        store_raw=store,
        delivery_date=delivery_date,
        product_code="NK904",
        product_name_raw="広島産カキフライ",
        quantity=Decimal(quantity),
        unit_raw="C/S",
        source_line="",
    )


def item_for_delivery(result, delivery_date: date):
    return next(item for item in result.items if item.actual_date == delivery_date)


def test_pink_same_day_delivery_is_clamped_to_basis_date(config):
    store = sorted(config.pink_stores)[0]
    item = item_for_delivery(
        aggregate_orders(
            [order(store, date(2026, 7, 25))],
            config,
            basis_date=BASIS_DATE,
        ),
        date(2026, 7, 25),
    )
    assert item.effective_work_date == BASIS_DATE


def test_pink_monday_delivery_skips_sunday(config):
    store = sorted(config.pink_stores)[0]
    item = item_for_delivery(
        aggregate_orders(
            [order(store, date(2026, 7, 27))],
            config,
            basis_date=BASIS_DATE,
        ),
        date(2026, 7, 27),
    )
    assert item.effective_work_date == date(2026, 7, 25)


def test_pink_skips_sunday_and_consecutive_holidays(config):
    store = sorted(config.pink_stores)[0]
    holidays = frozenset(
        {
            date(2026, 8, 14),
            date(2026, 8, 15),
        }
    )
    assert calculate_work_date(
        store,
        date(2026, 8, 17),
        config.pink_stores,
        holidays,
    ) == date(2026, 8, 13)


def test_calculated_past_work_date_is_clamped_to_basis_date(config):
    store = sorted(config.pink_stores)[0]
    assert calculate_work_date(
        store,
        date(2026, 7, 25),
        config.pink_stores,
        config.holidays,
        BASIS_DATE,
    ) == BASIS_DATE


def test_work_date_clamp_does_not_change_delivery_date(config):
    store = sorted(config.pink_stores)[0]
    item = item_for_delivery(
        aggregate_orders(
            [order(store, date(2026, 7, 25))],
            config,
            basis_date=BASIS_DATE,
        ),
        date(2026, 7, 25),
    )
    assert item.actual_date == date(2026, 7, 25)
    assert item.original_dates == {date(2026, 7, 25)}
    assert item.effective_work_date == BASIS_DATE


def test_totals_combine_different_delivery_dates_on_final_work_date(config):
    store = sorted(config.pink_stores)[0]
    config_without_minimum_lot = replace(
        config,
        minimum_lot_stores=frozenset(),
    )
    result = aggregate_orders(
        [
            order(store, date(2026, 7, 25), "1"),
            order(store, date(2026, 7, 27), "2"),
        ],
        config_without_minimum_lot,
        basis_date=BASIS_DATE,
    )
    totals = totals_by_date_product(result.items)
    assert totals[
        (BASIS_DATE, "広島産カキフライ", "C/S")
    ] == Decimal("3")
    assert {
        item.actual_date for item in result.items
    } == {date(2026, 7, 25), date(2026, 7, 27)}
