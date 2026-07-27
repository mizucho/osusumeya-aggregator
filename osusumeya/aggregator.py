from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_CEILING
from typing import Iterable

from .calendar import actual_delivery_date, calculate_work_date
from .config import AppConfig
from .models import (
    AggregatedItem,
    AggregationResult,
    NormalizedOrder,
    ParsedOrder,
    ProductTotal,
)
from .normalizer import normalize_order


BONITO = "藁焼き鰹たたき2.5上PS"
TUNA = "冷凍鮪ネギトロ"
IKURA = "冷凍いくら醤油漬け（紅鮭子）"
RED_SHRIMP_3L = "赤海老開き3L"
RED_SHRIMP_PC_KG = Decimal("0.23")


def ceil_step(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_CEILING) * step


def _merge_original_date(orders: Iterable[NormalizedOrder]) -> list[NormalizedOrder]:
    grouped: dict[tuple[str, date, str, str], Decimal] = defaultdict(Decimal)
    registered: dict[tuple[str, date, str, str], bool] = {}
    codes: dict[tuple[str, date, str, str], str] = {}
    for order in orders:
        key = (order.store, order.original_date, order.product, order.unit)
        grouped[key] += order.quantity
        registered[key] = order.is_registered
        codes[key] = order.product_code
    return [
        NormalizedOrder(store, original_date, codes[key], product, quantity, unit, registered[key])
        for key, quantity in grouped.items()
        for store, original_date, product, unit in [key]
    ]


def _lot_supplement(deficit: Decimal) -> tuple[Decimal, Decimal]:
    if deficit <= 0:
        return Decimal("0"), Decimal("0")
    bonito = (deficit // Decimal("3")) * Decimal("3")
    tuna = ceil_step(deficit - bonito, Decimal("0.5"))
    return bonito, tuna


def red_shrimp_shipping(order_kg: Decimal) -> tuple[Decimal, int]:
    pieces = int(
        (order_kg / RED_SHRIMP_PC_KG).to_integral_value(rounding=ROUND_CEILING)
    )
    return RED_SHRIMP_PC_KG * pieces, pieces


def aggregate_orders(
    parsed: Iterable[ParsedOrder],
    config: AppConfig,
    basis_date: date | None = None,
) -> AggregationResult:
    normalized = [normalize_order(order, config) for order in parsed]
    warnings = [
        f"未登録商品: {order.product_code} {order.product}（元の名称・単位を使用）"
        for order in normalized
        if not order.is_registered
    ]
    original_merged = _merge_original_date(normalized)
    regrouped: dict[tuple[str, date, str, str], AggregatedItem] = {}
    for order in original_merged:
        actual = actual_delivery_date(
            order.store, order.original_date, config.yellow_stores, config.holidays
        )
        work = calculate_work_date(
            order.store,
            actual,
            config.pink_stores,
            config.holidays,
            basis_date,
        )
        key = (order.store, work, order.product, order.unit)
        item = regrouped.get(key)
        if item is None:
            regrouped[key] = AggregatedItem(
                order.store,
                {order.original_date},
                actual,
                order.product,
                order.unit,
                order.quantity,
                work_date=work,
                actual_dates={actual},
            )
        else:
            item.original_dates.add(order.original_date)
            item.actual_dates.add(actual)
            item.actual_date = min(item.actual_dates)
            item.original_quantity += order.quantity

    items = list(regrouped.values())
    for item in items:
        if item.product == RED_SHRIMP_3L and item.unit.lower() == "kg":
            item.shipping_quantity, item.shipping_pieces = red_shrimp_shipping(
                item.original_quantity
            )
        step = Decimal("3") if item.product == BONITO else (
            Decimal("0.25") if item.product == IKURA else None
        )
        if step is not None:
            rounded = ceil_step(item.original_quantity, step)
            item.spec_adjustment = rounded - item.original_quantity

    by_store_date: dict[tuple[str, date], list[AggregatedItem]] = defaultdict(list)
    for item in items:
        by_store_date[(item.store, item.effective_work_date)].append(item)
    for (store, work), group in by_store_date.items():
        if store not in config.minimum_lot_stores:
            continue
        kg_total = sum(
            (
                item.original_quantity
                if item.product == RED_SHRIMP_3L
                else item.adjusted_quantity
                for item in group
                if item.unit.lower() == "kg"
            ),
            Decimal("0"),
        )
        bonito_add, tuna_add = _lot_supplement(Decimal("10") - kg_total)
        for product, addition in ((BONITO, bonito_add), (TUNA, tuna_add)):
            if addition <= 0:
                continue
            target = next((item for item in group if item.product == product), None)
            if target is None:
                delivery_dates = {
                    delivery
                    for item in group
                    for delivery in item.delivery_dates
                }
                target = AggregatedItem(
                    store,
                    set(),
                    min(delivery_dates),
                    product,
                    "kg",
                    Decimal("0"),
                    work_date=work,
                    actual_dates=delivery_dates,
                )
                items.append(target)
                group.append(target)
            target.lot_addition += addition

    items.sort(
        key=lambda x: (
            x.effective_work_date,
            x.store,
            x.actual_date,
            x.product,
        )
    )
    return AggregationResult(items, list(dict.fromkeys(warnings)))


def totals_by_date_product(items: Iterable[AggregatedItem]) -> dict[tuple[date, str, str], Decimal]:
    totals: dict[tuple[date, str, str], Decimal] = defaultdict(Decimal)
    for item in items:
        totals[(item.effective_work_date, item.product, item.unit)] += item.final_quantity
    return dict(totals)


def grand_totals(items: Iterable[AggregatedItem]) -> dict[tuple[str, str], Decimal]:
    totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for item in items:
        totals[(item.product, item.unit)] += item.final_quantity
    return dict(totals)


def detailed_totals_by_date_product(
    items: Iterable[AggregatedItem],
) -> dict[tuple[date, str, str], ProductTotal]:
    totals: dict[tuple[date, str, str], ProductTotal] = {}
    for item in items:
        key = (item.effective_work_date, item.product, item.unit)
        total = totals.setdefault(key, ProductTotal())
        total.order_quantity += item.original_quantity
        total.shipping_quantity += item.final_quantity
        total.pieces += item.shipping_pieces or 0
    return totals


def detailed_grand_totals(
    items: Iterable[AggregatedItem],
) -> dict[tuple[str, str], ProductTotal]:
    totals: dict[tuple[str, str], ProductTotal] = {}
    for item in items:
        key = (item.product, item.unit)
        total = totals.setdefault(key, ProductTotal())
        total.order_quantity += item.original_quantity
        total.shipping_quantity += item.final_quantity
        total.pieces += item.shipping_pieces or 0
    return totals
