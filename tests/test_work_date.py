from datetime import date
from decimal import Decimal
from io import BytesIO

from docx import Document

from osusumeya.aggregator import (
    BONITO,
    aggregate_orders,
    totals_by_date_product,
)
from osusumeya.document import build_docx
from osusumeya.models import ParsedOrder


def order(
    store: str,
    delivery_date: date,
    *,
    code: str = "NK904",
    name: str = "カキフライ",
    quantity: str = "1",
    unit: str = "C/S",
) -> ParsedOrder:
    return ParsedOrder(
        store_raw=store,
        delivery_date=delivery_date,
        product_code=code,
        product_name_raw=name,
        quantity=Decimal(quantity),
        unit_raw=unit,
        source_line="",
    )


def document_text(content: bytes) -> str:
    document = Document(BytesIO(content))
    return "\n".join(
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    )


def oyster_item(result):
    return next(item for item in result.items if item.product == "広島産カキフライ")


def test_yellow_store_work_date_equals_actual_delivery_date(config):
    item = oyster_item(aggregate_orders(
        [order("上野店（(株)おすすめ屋）", date(2026, 7, 24))], config
    ))
    assert item.actual_date == date(2026, 7, 24)
    assert item.effective_work_date == date(2026, 7, 24)


def test_pink_store_work_date_is_day_before_actual_delivery_date(config):
    item = oyster_item(aggregate_orders(
        [order("梅田店（(株)おすすめ屋）", date(2026, 7, 25))], config
    ))
    assert item.actual_date == date(2026, 7, 25)
    assert item.effective_work_date == date(2026, 7, 24)


def test_yellow_and_pink_stores_share_same_work_date_product_total(config):
    result = aggregate_orders(
        [
            order("上野店（(株)おすすめ屋）", date(2026, 7, 24)),
            order("梅田店（(株)おすすめ屋）", date(2026, 7, 25)),
        ],
        config,
    )
    totals = totals_by_date_product(result.items)
    assert totals[
        (date(2026, 7, 24), "広島産カキフライ", "C/S")
    ] == Decimal("2")
    assert {
        item.effective_work_date for item in result.items
    } == {date(2026, 7, 24)}


def test_pink_store_keeps_delivery_date_unchanged(config):
    item = oyster_item(aggregate_orders(
        [order("千葉店（(株)おすすめ屋）", date(2026, 7, 25))], config
    ))
    assert item.actual_date == date(2026, 7, 25)
    assert item.original_dates == {date(2026, 7, 25)}


def test_yellow_holiday_shifted_actual_date_becomes_work_date(config):
    item = oyster_item(aggregate_orders(
        [order("上野店（(株)おすすめ屋）", date(2026, 7, 22))], config
    ))
    assert item.original_dates == {date(2026, 7, 22)}
    assert item.actual_date == date(2026, 7, 21)
    assert item.effective_work_date == date(2026, 7, 21)


def test_minimum_lot_is_per_store_delivery_date_not_combined_work_date(config):
    result = aggregate_orders(
        [
            order(
                "上野店（(株)おすすめ屋）",
                date(2026, 7, 24),
                code="NK099",
                name="サーモン",
                quantity="4",
                unit="kg",
            ),
            order(
                "梅田店（(株)おすすめ屋）",
                date(2026, 7, 25),
                code="NK099",
                name="サーモン",
                quantity="4",
                unit="kg",
            ),
        ],
        config,
    )
    assert {item.effective_work_date for item in result.items} == {
        date(2026, 7, 24)
    }
    for store in ("おすすめ屋 上野店", "おすすめ屋 梅田店"):
        group = [item for item in result.items if item.store == store]
        assert sum(
            item.final_quantity for item in group if item.unit == "kg"
        ) == Decimal("10")
        bonito = next(item for item in group if item.product == BONITO)
        assert bonito.lot_addition == Decimal("6")


def test_docx_uses_work_heading_and_shows_actual_delivery_dates(config):
    result = aggregate_orders(
        [
            order("上野店（(株)おすすめ屋）", date(2026, 7, 24)),
            order("梅田店（(株)おすすめ屋）", date(2026, 7, 25)),
        ],
        config,
    )
    text = document_text(build_docx(result.items, date(2026, 7, 24), config))
    assert "2026/07/24（金）作業分" in text
    assert "2026/07/25（土）納品分" not in text
    assert "納品日 7/24" in text
    assert "納品日 7/25（7/24発送）" in text
    assert "【7/24作業分 商品別合計】" in text
