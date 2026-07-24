from datetime import date
from decimal import Decimal

import pytest

from osusumeya.aggregator import BONITO, IKURA, TUNA, aggregate_orders
from osusumeya.models import ParsedOrder
from osusumeya.parser import parse_infomart_text


def order(store, product_code, product, quantity, unit="kg", day=24):
    return ParsedOrder(
        store, date(2026, 7, day), product_code, product, Decimal(quantity), unit, ""
    )


def find(result, product):
    return next(item for item in result.items if item.product == product)


def test_duplicate_aggregation_and_dates(sample_text, config):
    result = aggregate_orders(parse_infomart_text(sample_text).orders, config)
    tuna_22 = next(
        item for item in result.items if item.product == TUNA and 22 in {d.day for d in item.original_dates}
    )
    assert tuna_22.original_quantity == Decimal("1.0")
    assert tuna_22.actual_date == date(2026, 7, 21)
    assert {item.actual_date.day for item in result.items} >= {21, 22, 24}


def test_bonito_rounds_to_three(config):
    result = aggregate_orders([order("テスト店", "OS046", "鰹", "3.1")], config)
    item = find(result, BONITO)
    assert item.adjusted_quantity == Decimal("6")
    assert item.spec_adjustment == Decimal("2.9")


def test_ikura_rounds_to_quarter(config):
    result = aggregate_orders([order("テスト店", "OS834", "いくら", "0.26")], config)
    assert find(result, IKURA).adjusted_quantity == Decimal("0.50")


def test_yellow_market_holiday_moves_and_pink_stays(config):
    result = aggregate_orders(
        [
            order("上野店（(株)おすすめ屋）", "NK904", "牡蠣", "1", "C/S", 22),
            order("千葉店（(株)おすすめ屋）", "NK904", "牡蠣", "1", "C/S", 22),
        ],
        config,
    )
    dates = {item.store: item.actual_date for item in result.items if item.product == "広島産カキフライ"}
    assert dates["おすすめ屋 上野店"] == date(2026, 7, 21)
    assert dates["おすすめ屋 千葉店"] == date(2026, 7, 22)


def test_only_kg_counts_for_minimum_lot(config):
    result = aggregate_orders(
        [
            order("上野店（(株)おすすめ屋）", "NK099", "鮭", "9"),
            order("上野店（(株)おすすめ屋）", "NK904", "牡蠣", "100", "C/S"),
        ],
        config,
    )
    assert find(result, TUNA).lot_addition == Decimal("1.0")


@pytest.mark.parametrize(
    ("existing", "bonito_add", "tuna_add"),
    [
        ("0.5", "9", "0.5"),
        ("4", "6", "0"),
        ("3", "6", "1"),
    ],
)
def test_minimum_lot_examples(config, existing, bonito_add, tuna_add):
    result = aggregate_orders(
        [order("上野店（(株)おすすめ屋）", "OS0047", "ネギトロ", existing)], config
    )
    assert find(result, BONITO).lot_addition == Decimal(bonito_add)
    tuna = find(result, TUNA)
    assert tuna.lot_addition == Decimal(tuna_add)
    assert sum(
        (item.final_quantity for item in result.items if item.unit == "kg"), Decimal("0")
    ) == Decimal("10")


def test_unknown_product_kept_with_original_unit(config):
    result = aggregate_orders([order("テスト店", "ZZ999", "謎の商品", "2", "PC")], config)
    assert result.items[0].product == "謎の商品"
    assert result.items[0].unit == "PC"
    assert "未登録商品" in result.warnings[0]
