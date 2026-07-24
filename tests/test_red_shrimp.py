from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from docx import Document

from app import preview_rows
from osusumeya.aggregator import (
    BONITO,
    RED_SHRIMP_3L,
    TUNA,
    aggregate_orders,
    detailed_grand_totals,
    detailed_totals_by_date_product,
)
from osusumeya.config import ProductRule
from osusumeya.document import build_docx
from osusumeya.models import ParsedOrder
from osusumeya.normalizer import normalize_order


def shrimp_order(
    quantity: str,
    *,
    store: str = "対象外店",
    code: str = "ZZ3L",
    name: str = "冷凍 赤海老開き3L 20尾",
) -> ParsedOrder:
    return ParsedOrder(
        store_raw=store,
        delivery_date=date(2026, 7, 24),
        product_code=code,
        product_name_raw=name,
        quantity=Decimal(quantity),
        unit_raw="kg",
        source_line="",
    )


def shrimp_item(result, store: str | None = None):
    return next(
        item
        for item in result.items
        if item.product == RED_SHRIMP_3L and (store is None or item.store == store)
    )


@pytest.mark.parametrize(
    ("order_kg", "shipping_kg", "pieces"),
    [
        ("1", "1.15", 5),
        ("2", "2.07", 9),
        ("0.5", "0.69", 3),
        ("2.3", "2.30", 10),
    ],
)
def test_red_shrimp_rounds_up_to_minimum_pc_count(
    config, order_kg, shipping_kg, pieces
):
    item = shrimp_item(aggregate_orders([shrimp_order(order_kg)], config))
    assert item.original_quantity == Decimal(order_kg)
    assert item.shipping_quantity == Decimal(shipping_kg)
    assert item.final_quantity == Decimal(shipping_kg)
    assert item.shipping_pieces == pieces


def test_red_shrimp_same_store_combines_order_before_rounding(config):
    result = aggregate_orders([shrimp_order("1"), shrimp_order("1")], config)
    items = [item for item in result.items if item.product == RED_SHRIMP_3L]
    assert len(items) == 1
    assert items[0].original_quantity == Decimal("2")
    assert items[0].shipping_quantity == Decimal("2.07")
    assert items[0].shipping_pieces == 9


def test_red_shrimp_different_stores_round_separately(config):
    result = aggregate_orders(
        [
            shrimp_order("1", store="店舗A"),
            shrimp_order("1", store="店舗B"),
        ],
        config,
    )
    items = [item for item in result.items if item.product == RED_SHRIMP_3L]
    assert len(items) == 2
    assert [item.shipping_pieces for item in items] == [5, 5]
    assert sum(item.final_quantity for item in items) == Decimal("2.30")


def test_product_totals_sum_store_rounded_shipping_and_pc_counts(config):
    result = aggregate_orders(
        [
            shrimp_order("1", store="店舗A"),
            shrimp_order("1", store="店舗B"),
        ],
        config,
    )
    daily = detailed_totals_by_date_product(result.items)[
        (date(2026, 7, 24), RED_SHRIMP_3L, "kg")
    ]
    overall = detailed_grand_totals(result.items)[(RED_SHRIMP_3L, "kg")]
    for total in (daily, overall):
        assert total.order_quantity == Decimal("2")
        assert total.shipping_quantity == Decimal("2.30")
        assert total.pieces == 10


def test_minimum_lot_uses_red_shrimp_order_kg_not_shipping_kg(config):
    result = aggregate_orders(
        [shrimp_order("1", store="上野店（(株)おすすめ屋）")],
        config,
    )
    additions = {item.product: item.lot_addition for item in result.items}
    assert additions[BONITO] == Decimal("9")
    assert additions.get(TUNA, Decimal("0")) == Decimal("0")


def test_product_code_rule_has_priority_and_name_contains_is_fallback(config):
    config_with_code = replace(
        config,
        products={
            **config.products,
            "RS3L": ProductRule(RED_SHRIMP_3L, "kg"),
        },
    )
    by_code = normalize_order(
        shrimp_order("1", code="RS3L", name="コード優先の別表示名"),
        config_with_code,
    )
    by_name = normalize_order(shrimp_order("1"), config)
    assert by_code.product == RED_SHRIMP_3L
    assert by_name.product == RED_SHRIMP_3L


def test_preview_and_docx_show_order_shipping_and_pc(config):
    item = shrimp_item(aggregate_orders([shrimp_order("2")], config))
    row = preview_rows([item])[0]
    assert row["商品"] == RED_SHRIMP_3L
    assert row["注文数量"] == "2kg"
    assert row["発送数量"] == "2.07kg"
    assert row["備考"] == "9PC"

    content = build_docx([item], date(2026, 7, 24), config)
    document = Document(BytesIO(content))
    text = "\n".join(
        cell.text
        for table in document.tables
        for table_row in table.rows
        for cell in table_row.cells
    )
    assert "赤海老開き3L" in text
    assert "2kg" in text
    assert "2.07kg" in text
    assert "9PC" in text
    assert "注文 2kg" in text
    assert "発送 2.07kg（9PC）" in text

