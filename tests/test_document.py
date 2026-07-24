from datetime import date
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn

from osusumeya.aggregator import BONITO, TUNA, aggregate_orders
from osusumeya.document import build_docx
from osusumeya.models import AggregatedItem
from osusumeya.parser import parse_infomart_text


def all_table_paragraphs(document):
    for table in document.tables:
        seen = set()
        for row in table.rows:
            for cell in row.cells:
                if id(cell._tc) in seen:
                    continue
                seen.add(id(cell._tc))
                yield from cell.paragraphs


def find_table(document, text):
    return next(
        table
        for table in document.tables
        if text
        in "\n".join(cell.text for row in table.rows for cell in row.cells)
    )


def border(table, edge):
    borders = table._tbl.tblPr.find(qn("w:tblBorders"))
    return borders.find(qn(f"w:{edge}"))


def test_docx_generation_uses_tables_for_all_sections(sample_text, config):
    result = aggregate_orders(parse_infomart_text(sample_text).orders, config)
    content = build_docx(result.items, date(2026, 7, 24), config)
    assert content.startswith(b"PK")
    document = Document(BytesIO(content))
    table_text = "\n".join(paragraph.text for paragraph in all_table_paragraphs(document))
    assert "おすすめ屋 ピッキングリスト" in table_text
    assert "作業分 商品別合計" in table_text
    assert "全体商品別総合計" in table_text
    assert "最低ロット補完 +" in table_text
    assert len(document.tables) >= 5


def test_delivery_date_has_18pt_bold_heading_and_thick_table_rules(config):
    item = AggregatedItem(
        "おすすめ屋 上野店",
        {date(2026, 7, 24)},
        date(2026, 7, 24),
        BONITO,
        "kg",
        Decimal("3"),
    )
    document = Document(BytesIO(build_docx([item], date(2026, 7, 24), config)))
    table = find_table(document, "2026/07/24（金）作業分")
    run = table.cell(0, 0).paragraphs[0].runs[0]
    assert run.bold
    assert run.font.size.pt == 18
    assert border(table, "top").get(qn("w:val")) == "single"
    assert border(table, "top").get(qn("w:sz")) == "20"
    assert border(table, "bottom").get(qn("w:sz")) == "20"


def test_store_table_has_frame_highlight_checkbox_and_required_typography(config):
    items = [
        AggregatedItem(
            "おすすめ屋 上野店",
            {date(2026, 7, 22)},
            date(2026, 7, 21),
            BONITO,
            "kg",
            Decimal("2.5"),
            Decimal("0.5"),
            Decimal("3"),
        ),
    ]
    document = Document(BytesIO(build_docx(items, date(2026, 7, 24), config)))
    table = find_table(document, "おすすめ屋 上野店")
    store_run = table.cell(0, 0).paragraphs[0].runs[0]
    shading = table.cell(0, 0)._tc.tcPr.find(qn("w:shd"))
    assert store_run.bold
    assert store_run.font.size.pt == 16
    assert shading.get(qn("w:fill")) == "FFF2A8"
    assert border(table, "left").get(qn("w:sz")) == "12"
    assert border(table, "bottom").get(qn("w:sz")) == "12"

    product_row = table.rows[2]
    assert product_row.cells[0].text == "☐"
    product_run = product_row.cells[1].paragraphs[0].runs[0]
    order_run = product_row.cells[2].paragraphs[0].runs[0]
    quantity_run = product_row.cells[3].paragraphs[0].runs[0]
    remark_run = product_row.cells[4].paragraphs[0].runs[0]
    assert product_run.font.size.pt == 11
    assert product_run.font.color.rgb == (0, 128, 0)
    assert order_run.text == "2.5kg"
    assert quantity_run.text == "6kg"
    assert quantity_run.font.size.pt == 11
    assert product_row.cells[3].paragraphs[0].alignment == WD_PARAGRAPH_ALIGNMENT.RIGHT
    assert remark_run.text == "2.5kg→3kg / 最低ロット補完 +3kg"
    assert remark_run.font.size.pt == 9
    assert remark_run.font.color.rgb == (96, 96, 96)


def test_pink_store_and_tuna_are_colored(config):
    item = AggregatedItem(
        "おすすめ屋 千葉店",
        {date(2026, 7, 24)},
        date(2026, 7, 24),
        TUNA,
        "kg",
        Decimal("4"),
    )
    document = Document(BytesIO(build_docx([item], date(2026, 7, 24), config)))
    table = find_table(document, "おすすめ屋 千葉店")
    shading = table.cell(0, 0)._tc.tcPr.find(qn("w:shd"))
    product_run = table.rows[2].cells[1].paragraphs[0].runs[0]
    assert shading.get(qn("w:fill")) == "F8C8DC"
    assert product_run.font.color.rgb == (0, 70, 180)


def test_store_and_totals_tables_do_not_split(config):
    item = AggregatedItem(
        "おすすめ屋 上野店",
        {date(2026, 7, 24)},
        date(2026, 7, 24),
        BONITO,
        "kg",
        Decimal("3"),
    )
    document = Document(BytesIO(build_docx([item], date(2026, 7, 24), config)))
    for marker in (
        "おすすめ屋 上野店",
        "【7/24作業分 商品別合計】",
        "全体商品別総合計",
    ):
        table = find_table(document, marker)
        for row in table.rows:
            assert row._tr.trPr.find(qn("w:cantSplit")) is not None
        for row in table.rows[:-1]:
            assert (
                row.cells[0].paragraphs[0]._p.pPr.find(qn("w:keepNext"))
                is not None
            )


def test_grand_total_uses_double_table_rules_and_no_paragraph_borders(config):
    item = AggregatedItem(
        "おすすめ屋 上野店",
        {date(2026, 7, 24)},
        date(2026, 7, 24),
        BONITO,
        "kg",
        Decimal("3"),
    )
    content = build_docx([item], date(2026, 7, 24), config)
    document = Document(BytesIO(content))
    table = find_table(document, "全体商品別総合計")
    assert border(table, "top").get(qn("w:val")) == "double"
    assert border(table, "bottom").get(qn("w:val")) == "double"
    with ZipFile(BytesIO(content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
    assert "<w:pBdr>" not in document_xml


def test_docx_a4_fixed_table_geometry_and_page_fields(config):
    item = AggregatedItem(
        "おすすめ屋 上野店",
        {date(2026, 7, 24)},
        date(2026, 7, 24),
        BONITO,
        "kg",
        Decimal("3"),
    )
    content = build_docx([item], date(2026, 7, 24), config)
    document = Document(BytesIO(content))
    section = document.sections[0]
    assert abs(section.page_width.cm - 21) < 0.01
    assert abs(section.page_height.cm - 29.7) < 0.01
    for table in document.tables:
        assert table.autofit is False
        assert table._tbl.tblPr.find(qn("w:tblLayout")).get(qn("w:type")) == "fixed"
        assert table._tbl.tblPr.find(qn("w:tblW")).get(qn("w:type")) == "dxa"

    with ZipFile(BytesIO(content)) as archive:
        footer_xml = archive.read("word/footer1.xml").decode("utf-8")
        settings_xml = archive.read("word/settings.xml").decode("utf-8")
    assert 'w:jc w:val="right"' in footer_xml
    assert ">PAGE<" in footer_xml
    assert ">NUMPAGES<" in footer_xml
    assert 'w:updateFields w:val="true"' in settings_xml
