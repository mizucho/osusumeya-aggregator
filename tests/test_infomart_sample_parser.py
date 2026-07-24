from datetime import date
from decimal import Decimal
from pathlib import Path

from osusumeya.parser import parse_infomart_text


SAMPLE_PATH = Path(__file__).parent / "fixtures" / "infomart_sample.txt"

EXPECTED = [
    ("161495", "池袋店（(株)おすすめ屋）", 24, [("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "0.5", "kg")]),
    ("161632", "池袋店（(株)おすすめ屋）", 25, [("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "4", "kg")]),
    ("161429", "上野店（(株)おすすめ屋）", 24, [("OS046", "藁焼き鰹たたき　2.5上PS", "8", "kg"), ("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "2", "kg")]),
    ("161615", "梅田店（(株)おすすめ屋）", 25, [("OS046", "藁焼き鰹たたき　2.5上PS", "4", "kg")]),
    ("161581", "神田店（(株)おすすめ屋）", 25, [("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "4", "kg"), ("OS263", "ビンチョウ鮪ロイン（宮城・静岡・太平洋）", "4", "kg"), ("OS046", "藁焼き鰹たたき　2.5上PS", "9", "kg"), ("NK099", "冷凍サーモントリムE", "10", "kg")]),
    ("50736", "Ｋｕｒｏｓａｗａ　横浜駅店（(株)おすすめ屋　肉業態）", 24, [("OS836", "冷凍あん肝ロール", "1", "kg"), ("NK904", "広島県産　カキフライ 35g×20粒×8PC", "1", "C/S")]),
    ("161623", "栄店（(株)おすすめ屋）", 25, [("OS001", "【冷凍】長寿貝小切れ", "3", "kg")]),
    ("161491", "新宿歌舞伎町店（(株)おすすめ屋）", 24, [("OS046", "藁焼き鰹たたき　2.5上PS", "4", "kg"), ("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "3", "kg")]),
    ("161627", "新宿歌舞伎町店（(株)おすすめ屋）", 25, [("OS046", "藁焼き鰹たたき　2.5上PS", "5", "kg"), ("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "3", "kg")]),
    ("161440", "新宿西口店（(株)おすすめ屋）", 24, [("OS263", "ビンチョウ鮪ロイン（宮城・静岡・太平洋）", "1", "kg"), ("NK099", "冷凍サーモントリムE", "7", "kg")]),
    ("161499", "立川店（(株)おすすめ屋）", 24, [("OS046", "藁焼き鰹たたき　2.5上PS", "2", "kg")]),
    ("161635", "立川店（(株)おすすめ屋）", 25, [("OS046", "藁焼き鰹たたき　2.5上PS", "4", "kg")]),
    ("161637", "千葉店（(株)おすすめ屋）", 25, [("OS046", "藁焼き鰹たたき　2.5上PS", "5", "kg")]),
    ("50726", "難波ビアガーデン　心斎橋店（(株)おすすめ屋　肉業態）", 25, [("NK176", "伊勢海老ハーフカット　150/200", "3", "C/S"), ("NK069", "【冷凍】アルゼンチン赤海老（アカエビ） SIZE L2 2.0ｋ", "10", "kg"), ("NK090", "【冷凍】マツイカつぼ抜き40尾", "1", "C/S")]),
    ("50728", "難波ビアガーデン　心斎橋店（(株)おすすめ屋　肉業態）", 25, [("NK004", "【冷凍】片貝帆立L 10枚入", "3", "PC")]),
    ("161497", "船橋店（(株)おすすめ屋）", 24, [("NK099", "冷凍サーモントリムE", "8", "kg"), ("OS046", "藁焼き鰹たたき　2.5上PS", "3", "kg"), ("OS263", "ビンチョウ鮪ロイン（宮城・静岡・太平洋）", "2", "kg")]),
    ("161489", "町田店（(株)おすすめ屋）", 24, [("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "0.5", "kg")]),
    ("161625", "町田店（(株)おすすめ屋）", 25, [("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "3.5", "kg")]),
    ("161621", "名駅４丁目店（(株)おすすめ屋）", 25, [("OS834", "冷凍いくら醤油漬け　紅鮭子", "0.25", "kg"), ("NK099", "冷凍サーモントリムE", "3", "kg"), ("OS046", "藁焼き鰹たたき　2.5上PS", "1", "kg")]),
    ("161493", "横浜店（(株)おすすめ屋）", 24, [("OS0047", "冷凍・鮪：ネギトロ：（黄肌鮪・鉢鮪・備長鮪）・500g入", "2", "kg")]),
]


def test_all_twenty_invoices_and_every_item_are_extracted():
    result = parse_infomart_text(SAMPLE_PATH.read_text(encoding="utf-8"))

    assert result.unread_lines == []
    assert result.warnings == []
    assert len(result.invoices) == 20
    assert len(result.orders) == 34

    actual = [
        (
            invoice.invoice_number,
            invoice.store_raw,
            invoice.delivery_date,
            [
                (
                    item.product_code,
                    item.product_name_raw,
                    item.quantity,
                    item.unit_raw,
                )
                for item in invoice.items
            ],
        )
        for invoice in result.invoices
    ]
    expected = [
        (
            number,
            store,
            date(2026, 7, delivery_day),
            [(code, name, Decimal(quantity), unit) for code, name, quantity, unit in items],
        )
        for number, store, delivery_day, items in EXPECTED
    ]
    assert actual == expected


def test_flat_items_retain_their_invoice_number():
    result = parse_infomart_text(SAMPLE_PATH.read_text(encoding="utf-8"))
    assert {item.invoice_number for item in result.orders} == {
        row[0] for row in EXPECTED
    }
    assert all(
        item.invoice_number == invoice.invoice_number
        and item.store_raw == invoice.store_raw
        and item.delivery_date == invoice.delivery_date
        for invoice in result.invoices
        for item in invoice.items
    )

