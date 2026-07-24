from datetime import date
from decimal import Decimal

import pytest

from osusumeya.aggregator import (
    BONITO,
    IKURA,
    TUNA,
    aggregate_orders,
    grand_totals,
    totals_by_date_product,
)
from osusumeya.models import ParsedOrder
from osusumeya.normalizer import normalize_order, normalize_store_name


def make_order(
    store: str,
    code: str,
    name: str,
    quantity: str,
    unit: str = "kg",
    delivery_date: date = date(2026, 7, 24),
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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("上野店（(株)おすすめ屋）", "おすすめ屋 上野店"),
        (
            "Ｋｕｒｏｓａｗａ　横浜駅店（(株)おすすめ屋　肉業態）",
            "Kurosawa 横浜駅店",
        ),
        ("名駅４丁目店", "おすすめ屋 名駅4丁目店"),
        (
            "難波ビアガーデン　心斎橋店（(株)おすすめ屋　肉業態）",
            "難波ビアガーデン 心斎橋店",
        ),
    ],
)
def test_store_name_normalization_is_independent(config, raw, expected):
    assert normalize_store_name(raw, config) == expected


@pytest.mark.parametrize(
    ("code", "raw_name", "raw_unit", "expected_name", "expected_unit"),
    [
        ("OS046", "表示上の別名", "PC", BONITO, "kg"),
        ("OS0047", "表示上の別名", "PC", TUNA, "kg"),
        ("OS834", "表示上の別名", "PC", IKURA, "kg"),
        ("NK099", "表示上の別名", "PC", "冷凍サーモントリムE", "kg"),
        ("OS836", "表示上の別名", "PC", "冷凍あん肝ロール", "kg"),
        ("NK904", "表示上の別名", "PC", "広島産カキフライ", "C/S"),
        ("X001", "冷凍鱈白子", "PC", "冷凍鱈白子", "kg"),
        ("X002", "冷凍雲丹100g", "kg", "冷凍雲丹100g", "枚"),
        ("X003", "鮪切落し500g", "PC", "鮪切落し500g", "kg"),
        ("X004", "冷凍長寿貝ワサビ", "PC", "冷凍長寿貝ワサビ", "kg"),
    ],
)
def test_product_name_and_unit_normalization_is_independent(
    config, code, raw_name, raw_unit, expected_name, expected_unit
):
    normalized = normalize_order(
        make_order("テスト店", code, raw_name, "1", raw_unit), config
    )
    assert normalized.product == expected_name
    assert normalized.unit == expected_unit
    assert normalized.is_registered


def test_unknown_product_preserves_original_name_and_unit(config):
    normalized = normalize_order(
        make_order("テスト店", "ZZ999", "　未登録　商品　", "1", "PC"), config
    )
    assert normalized.product == "未登録 商品"
    assert normalized.unit == "PC"
    assert not normalized.is_registered


def test_yellow_store_holiday_moves_to_previous_open_day(config):
    result = aggregate_orders(
        [
            make_order(
                "上野店（(株)おすすめ屋）",
                "NK904",
                "牡蠣",
                "1",
                "C/S",
                date(2026, 7, 22),
            )
        ],
        config,
    )
    item = next(item for item in result.items if item.product == "広島産カキフライ")
    assert item.original_dates == {date(2026, 7, 22)}
    assert item.actual_date == date(2026, 7, 21)


def test_pink_store_holiday_keeps_original_delivery_date(config):
    result = aggregate_orders(
        [
            make_order(
                "千葉店（(株)おすすめ屋）",
                "NK904",
                "牡蠣",
                "1",
                "C/S",
                date(2026, 7, 22),
            )
        ],
        config,
    )
    assert result.items[0].actual_date == date(2026, 7, 22)


@pytest.mark.parametrize(
    ("quantity", "expected"),
    [("0.1", "3"), ("3", "3"), ("3.01", "6"), ("8", "9")],
)
def test_bonito_rounding_rule_is_independent(config, quantity, expected):
    item = aggregate_orders(
        [make_order("対象外店", "OS046", "鰹", quantity)], config
    ).items[0]
    assert item.adjusted_quantity == Decimal(expected)


@pytest.mark.parametrize(
    ("quantity", "expected"),
    [("0.01", "0.25"), ("0.25", "0.25"), ("0.26", "0.50"), ("1.01", "1.25")],
)
def test_ikura_rounding_rule_is_independent(config, quantity, expected):
    item = aggregate_orders(
        [make_order("対象外店", "OS834", "いくら", quantity)], config
    ).items[0]
    assert item.adjusted_quantity == Decimal(expected)


@pytest.mark.parametrize(
    ("current", "bonito_add", "tuna_add"),
    [
        ("0.5", "9", "0.5"),
        ("3", "6", "1"),
        ("4", "6", "0"),
        ("9.5", "0", "0.5"),
        ("10", "0", "0"),
        ("11", "0", "0"),
    ],
)
def test_ten_kg_minimum_lot_supplement_is_independent(
    config, current, bonito_add, tuna_add
):
    result = aggregate_orders(
        [
            make_order(
                "上野店（(株)おすすめ屋）",
                "ZZ001",
                "最低ロット判定用kg商品",
                current,
            )
        ],
        config,
    )
    additions = {item.product: item.lot_addition for item in result.items}
    assert additions.get(BONITO, Decimal("0")) == Decimal(bonito_add)
    assert additions.get(TUNA, Decimal("0")) == Decimal(tuna_add)


def test_non_kg_units_do_not_count_toward_ten_kg(config):
    result = aggregate_orders(
        [
            make_order("上野店（(株)おすすめ屋）", "NK099", "鮭", "1"),
            make_order("上野店（(株)おすすめ屋）", "NK904", "牡蠣", "50", "C/S"),
            make_order("上野店（(株)おすすめ屋）", "ZZPC", "PC商品", "50", "PC"),
        ],
        config,
    )
    kg_total = sum(
        (item.final_quantity for item in result.items if item.unit == "kg"),
        Decimal("0"),
    )
    assert kg_total == Decimal("10")
    assert next(item for item in result.items if item.unit == "C/S").final_quantity == 50
    assert next(item for item in result.items if item.unit == "PC").final_quantity == 50


def test_product_totals_use_final_quantities_after_all_adjustments(config):
    result = aggregate_orders(
        [
            make_order("上野店（(株)おすすめ屋）", "OS0047", "ネギトロ", "4"),
            make_order("千葉店（(株)おすすめ屋）", "OS0047", "ネギトロ", "3"),
            make_order(
                "対象外店",
                "OS0047",
                "ネギトロ",
                "2",
                delivery_date=date(2026, 7, 25),
            ),
        ],
        config,
    )
    by_date = totals_by_date_product(result.items)
    overall = grand_totals(result.items)
    assert by_date[(date(2026, 7, 23), BONITO, "kg")] == Decimal("6")
    assert by_date[(date(2026, 7, 23), TUNA, "kg")] == Decimal("4")
    assert by_date[(date(2026, 7, 24), BONITO, "kg")] == Decimal("6")
    assert by_date[(date(2026, 7, 24), TUNA, "kg")] == Decimal("4")
    assert by_date[(date(2026, 7, 25), TUNA, "kg")] == Decimal("2")
    assert overall[(BONITO, "kg")] == Decimal("12")
    assert overall[(TUNA, "kg")] == Decimal("10")
