from decimal import Decimal

from osusumeya.normalizer import normalize_store_name
from osusumeya.parser import parse_infomart_text


def test_duplicate_and_multiple_dates_are_parsed(sample_text):
    result = parse_infomart_text(sample_text)
    assert len(result.orders) == 6
    assert result.orders[0].quantity == Decimal("0.5")
    assert {order.delivery_date.day for order in result.orders} == {22, 24}


def test_store_width_normalization(config):
    raw = "Ｋｕｒｏｓａｗａ　横浜駅店（(株)おすすめ屋　肉業態）"
    assert normalize_store_name(raw, config) == "Kurosawa 横浜駅店"
    assert normalize_store_name("名駅４丁目店", config) == "おすすめ屋 名駅4丁目店"

