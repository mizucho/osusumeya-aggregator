from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Iterable

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_COLOR_INDEX, WD_PARAGRAPH_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .aggregator import (
    BONITO,
    RED_SHRIMP_3L,
    TUNA,
    detailed_grand_totals,
    detailed_totals_by_date_product,
)
from .config import AppConfig
from .models import AggregatedItem, ProductTotal


FONT_NAME = "Yu Gothic"
PAGE_WIDTH_DXA = 11906
CONTENT_WIDTH_DXA = 10318
TABLE_INDENT_DXA = 0
CELL_MARGIN_VERTICAL_DXA = 70
CELL_MARGIN_HORIZONTAL_DXA = 120
PRODUCT_COLUMNS_DXA = (600, 4200, 1200, 1300, 3018)
TOTAL_COLUMNS_DXA = (650, 4768, 4900)
INK = RGBColor(0, 0, 0)
MUTED = RGBColor(96, 96, 96)
GREEN = RGBColor(0, 128, 0)
BLUE = RGBColor(0, 70, 180)
HEADER_FILL = "E9EEF3"
YELLOW_FILL = "FFF2A8"
PINK_FILL = "F8C8DC"


def format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _set_japanese_font(run, name: str = FONT_NAME) -> None:
    run.font.name = name
    fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
    fonts.set(qn("w:ascii"), name)
    fonts.set(qn("w:hAnsi"), name)
    fonts.set(qn("w:eastAsia"), name)


def _format_run(
    run,
    *,
    size: float,
    bold: bool = False,
    color: RGBColor = INK,
) -> None:
    _set_japanese_font(run)
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = color


def _set_paragraph(
    paragraph,
    *,
    alignment: WD_PARAGRAPH_ALIGNMENT = WD_PARAGRAPH_ALIGNMENT.LEFT,
    before: float = 0,
    after: float = 0,
    keep_next: bool = False,
) -> None:
    paragraph.alignment = alignment
    paragraph.paragraph_format.space_before = Pt(before)
    paragraph.paragraph_format.space_after = Pt(after)
    paragraph.paragraph_format.line_spacing = 1
    properties = paragraph._p.get_or_add_pPr()
    properties.append(OxmlElement("w:keepLines"))
    if keep_next:
        properties.append(OxmlElement("w:keepNext"))


def _field(paragraph, instruction: str) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    text = OxmlElement("w:instrText")
    text.set(qn("xml:space"), "preserve")
    text.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    display = OxmlElement("w:t")
    display.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, text, separate, display, end])
    _format_run(run, size=9, color=MUTED)


def _add_page_number(section) -> None:
    paragraph = section.footer.paragraphs[0]
    _set_paragraph(paragraph, alignment=WD_PARAGRAPH_ALIGNMENT.RIGHT)
    _field(paragraph, "PAGE")
    separator = paragraph.add_run(" / ")
    _format_run(separator, size=9, color=MUTED)
    _field(paragraph, "NUMPAGES")


def _enable_field_updates(document: Document) -> None:
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    document.settings._element.append(update_fields)


def _set_cell_margins(cell) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = properties.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        properties.append(margins)
    for edge, value in (
        ("top", CELL_MARGIN_VERTICAL_DXA),
        ("bottom", CELL_MARGIN_VERTICAL_DXA),
        ("start", CELL_MARGIN_HORIZONTAL_DXA),
        ("end", CELL_MARGIN_HORIZONTAL_DXA),
    ):
        element = margins.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            margins.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _set_cell_width(cell, width: int) -> None:
    properties = cell._tc.get_or_add_tcPr()
    tc_width = properties.first_child_found_in("w:tcW")
    if tc_width is None:
        tc_width = OxmlElement("w:tcW")
        properties.append(tc_width)
    tc_width.set(qn("w:w"), str(width))
    tc_width.set(qn("w:type"), "dxa")


def _set_table_geometry(table, widths: tuple[int, ...]) -> None:
    table.autofit = False
    properties = table._tbl.tblPr
    table_width = properties.first_child_found_in("w:tblW")
    table_width.set(qn("w:w"), str(sum(widths)))
    table_width.set(qn("w:type"), "dxa")

    indent = properties.first_child_found_in("w:tblInd")
    if indent is None:
        indent = OxmlElement("w:tblInd")
        properties.append(indent)
    indent.set(qn("w:w"), str(TABLE_INDENT_DXA))
    indent.set(qn("w:type"), "dxa")

    layout = properties.first_child_found_in("w:tblLayout")
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        properties.append(layout)
    layout.set(qn("w:type"), "fixed")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        column = OxmlElement("w:gridCol")
        column.set(qn("w:w"), str(width))
        grid.append(column)

    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            _set_cell_width(cell, width)
            _set_cell_margins(cell)


def _set_table_borders(
    table,
    *,
    top: tuple[str, int] = ("single", 8),
    bottom: tuple[str, int] = ("single", 8),
    left: tuple[str, int] = ("single", 8),
    right: tuple[str, int] = ("single", 8),
    inside_h: tuple[str, int] = ("single", 4),
    inside_v: tuple[str, int] = ("single", 4),
) -> None:
    properties = table._tbl.tblPr
    borders = properties.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        properties.append(borders)
    for edge, (style, size) in (
        ("top", top),
        ("bottom", bottom),
        ("left", left),
        ("right", right),
        ("insideH", inside_h),
        ("insideV", inside_v),
    ):
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        element.set(qn("w:val"), style)
        element.set(qn("w:sz"), str(size))
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")


def _shade_cell(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.first_child_found_in("w:shd")
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)
    shading.set(qn("w:val"), "clear")


def _keep_table_together(table, *, keep_after: bool = False) -> None:
    for row_index, row in enumerate(table.rows):
        row_properties = row._tr.get_or_add_trPr()
        row_properties.append(OxmlElement("w:cantSplit"))
        paragraph = row.cells[0].paragraphs[0]
        properties = paragraph._p.get_or_add_pPr()
        if properties.find(qn("w:keepLines")) is None:
            properties.append(OxmlElement("w:keepLines"))
        if row_index < len(table.rows) - 1 or keep_after:
            if properties.find(qn("w:keepNext")) is None:
                properties.append(OxmlElement("w:keepNext"))


def _cell_text(
    cell,
    text: str,
    *,
    size: float,
    bold: bool = False,
    color: RGBColor = INK,
    alignment: WD_PARAGRAPH_ALIGNMENT = WD_PARAGRAPH_ALIGNMENT.LEFT,
) -> None:
    paragraph = cell.paragraphs[0]
    paragraph.clear()
    _set_paragraph(paragraph, alignment=alignment)
    run = paragraph.add_run(text)
    _format_run(run, size=size, bold=bold, color=color)


def _weekday_label(value: date) -> str:
    return "月火水木金土日"[value.weekday()]


def _product_color(product: str) -> RGBColor:
    if product == BONITO:
        return GREEN
    if product == TUNA:
        return BLUE
    return INK


def _remarks(item: AggregatedItem) -> str:
    values: list[str] = []
    if item.shipping_pieces is not None:
        values.append(f"{item.shipping_pieces}PC")
    if item.spec_adjustment:
        values.append(
            f"{format_decimal(item.original_quantity)}{item.unit}→"
            f"{format_decimal(item.adjusted_quantity)}{item.unit}"
        )
    if item.lot_addition:
        values.append(
            f"最低ロット補完 +{format_decimal(item.lot_addition)}{item.unit}"
        )
    return " / ".join(values)


def _add_spacer(document: Document, points: float, *, keep_next: bool = False) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.line_spacing = Pt(points)
    if keep_next:
        paragraph._p.get_or_add_pPr().append(OxmlElement("w:keepNext"))
    run = paragraph.add_run("")
    _format_run(run, size=1)


def _add_document_title(document: Document, basis_date: date) -> None:
    table = document.add_table(rows=1, cols=2)
    _set_table_geometry(table, (7000, CONTENT_WIDTH_DXA - 7000))
    _set_table_borders(
        table,
        top=("nil", 0),
        bottom=("single", 12),
        left=("nil", 0),
        right=("nil", 0),
        inside_h=("nil", 0),
        inside_v=("nil", 0),
    )
    _cell_text(table.cell(0, 0), "おすすめ屋 ピッキングリスト", size=16, bold=True)
    _cell_text(
        table.cell(0, 1),
        f"集計基準日 {basis_date:%Y/%m/%d}",
        size=9,
        color=MUTED,
        alignment=WD_PARAGRAPH_ALIGNMENT.RIGHT,
    )
    _keep_table_together(table, keep_after=True)
    _add_spacer(document, 5, keep_next=True)


def _add_work_heading(document: Document, work_date: date) -> None:
    table = document.add_table(rows=1, cols=1)
    _set_table_geometry(table, (CONTENT_WIDTH_DXA,))
    _set_table_borders(
        table,
        top=("single", 20),
        bottom=("single", 20),
        left=("nil", 0),
        right=("nil", 0),
        inside_h=("nil", 0),
        inside_v=("nil", 0),
    )
    _cell_text(
        table.cell(0, 0),
        f"■ {work_date:%Y/%m/%d}（{_weekday_label(work_date)}）作業分",
        size=18,
        bold=True,
    )
    _keep_table_together(table, keep_after=True)
    _add_spacer(document, 5, keep_next=True)


def _store_date_note(
    group: Iterable[AggregatedItem],
    work_date: date,
    *,
    is_pink: bool,
) -> str:
    group_items = list(group)
    actuals = sorted(
        {
            actual
            for item in group_items
            for actual in item.delivery_dates
        }
    )
    originals = sorted(
        {
            original
            for item in group_items
            for original in item.original_dates
        }
    )
    actual_text = "・".join(f"{value.month}/{value.day}" for value in actuals)
    delivery = f"納品日 {actual_text}"
    if is_pink:
        delivery += f"（{work_date.month}/{work_date.day}発送）"
    if originals and set(originals) != set(actuals):
        original_text = "・".join(
            f"{value.month}/{value.day}" for value in originals
        )
        delivery += f"（元 {original_text}→{actual_text}）"
    return delivery


def _add_store_table(
    document: Document,
    store: str,
    work_date: date,
    group: list[AggregatedItem],
    config: AppConfig,
) -> None:
    table = document.add_table(rows=2 + len(group), cols=5)
    _set_table_geometry(table, PRODUCT_COLUMNS_DXA)
    _set_table_borders(
        table,
        top=("single", 12),
        bottom=("single", 12),
        left=("single", 12),
        right=("single", 12),
        inside_h=("single", 5),
        inside_v=("single", 4),
    )

    store_cell = table.cell(0, 0).merge(table.cell(0, 3))
    note_cell = table.cell(0, 4)
    _set_cell_width(store_cell, sum(PRODUCT_COLUMNS_DXA[:4]))
    _cell_text(store_cell, f"■■ {store}", size=16, bold=True)
    if store in config.yellow_stores:
        _shade_cell(store_cell, YELLOW_FILL)
    elif store in config.pink_stores:
        _shade_cell(store_cell, PINK_FILL)
    _cell_text(
        note_cell,
        _store_date_note(
            group,
            work_date,
            is_pink=store in config.pink_stores,
        ),
        size=9,
        color=MUTED,
        alignment=WD_PARAGRAPH_ALIGNMENT.RIGHT,
    )
    if store in config.yellow_stores:
        _shade_cell(note_cell, YELLOW_FILL)
    elif store in config.pink_stores:
        _shade_cell(note_cell, PINK_FILL)

    headers = ("", "商品名", "注文数量", "発送数量", "備考")
    alignments = (
        WD_PARAGRAPH_ALIGNMENT.CENTER,
        WD_PARAGRAPH_ALIGNMENT.LEFT,
        WD_PARAGRAPH_ALIGNMENT.RIGHT,
        WD_PARAGRAPH_ALIGNMENT.RIGHT,
        WD_PARAGRAPH_ALIGNMENT.LEFT,
    )
    for cell, label, alignment in zip(table.rows[1].cells, headers, alignments):
        _shade_cell(cell, HEADER_FILL)
        _cell_text(cell, label, size=9, bold=True, color=MUTED, alignment=alignment)

    for row, item in zip(table.rows[2:], group):
        _cell_text(
            row.cells[0],
            "☐",
            size=14,
            alignment=WD_PARAGRAPH_ALIGNMENT.CENTER,
        )
        _cell_text(
            row.cells[1],
            item.product,
            size=11,
            bold=item.product in (BONITO, TUNA),
            color=_product_color(item.product),
        )
        _cell_text(
            row.cells[2],
            f"{format_decimal(item.original_quantity)}{item.unit}",
            size=10,
            alignment=WD_PARAGRAPH_ALIGNMENT.RIGHT,
        )
        _cell_text(
            row.cells[3],
            f"{format_decimal(item.final_quantity)}{item.unit}",
            size=11,
            bold=True,
            color=_product_color(item.product),
            alignment=WD_PARAGRAPH_ALIGNMENT.RIGHT,
        )
        _cell_text(row.cells[4], _remarks(item), size=9, color=MUTED)

    _keep_table_together(table)
    _add_spacer(document, 5)


def _add_totals_box(
    document: Document,
    title: str,
    totals: list[tuple[str, str, ProductTotal]],
    *,
    double_border: bool = False,
) -> None:
    table = document.add_table(rows=1 + len(totals), cols=3)
    _set_table_geometry(table, TOTAL_COLUMNS_DXA)
    border_style = "double" if double_border else "single"
    border_size = 12 if double_border else 18
    _set_table_borders(
        table,
        top=(border_style, border_size),
        bottom=(border_style, border_size),
        left=("single", 10),
        right=("single", 10),
        inside_h=("single", 4),
        inside_v=("nil", 0),
    )
    title_cell = table.cell(0, 0).merge(table.cell(0, 2))
    _set_cell_width(title_cell, CONTENT_WIDTH_DXA)
    _shade_cell(title_cell, HEADER_FILL)
    _cell_text(title_cell, title, size=14 if double_border else 13, bold=True)
    for row, (product, unit, total) in zip(table.rows[1:], totals):
        _cell_text(
            row.cells[0],
            "☐" if double_border else "",
            size=11,
            alignment=WD_PARAGRAPH_ALIGNMENT.CENTER,
        )
        _cell_text(row.cells[1], product, size=11, color=_product_color(product))
        quantity_text = (
            f"注文 {format_decimal(total.order_quantity)}{unit}　"
            f"発送 {format_decimal(total.shipping_quantity)}{unit}"
            f"（{total.pieces}PC）"
            if product == RED_SHRIMP_3L
            else f"{format_decimal(total.shipping_quantity)}{unit}"
        )
        _cell_text(
            row.cells[2],
            quantity_text,
            size=11,
            bold=True,
            color=_product_color(product),
            alignment=WD_PARAGRAPH_ALIGNMENT.RIGHT,
        )
    _keep_table_together(table)
    _add_spacer(document, 8 if not double_border else 0)


def build_docx(items: list[AggregatedItem], basis_date: date, config: AppConfig) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.3)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)
    section.footer_distance = Cm(0.65)
    _add_page_number(section)
    _enable_field_updates(document)

    normal = document.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = Pt(10)
    fonts = normal._element.get_or_add_rPr().get_or_add_rFonts()
    fonts.set(qn("w:ascii"), FONT_NAME)
    fonts.set(qn("w:hAnsi"), FONT_NAME)
    fonts.set(qn("w:eastAsia"), FONT_NAME)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1

    _add_document_title(document, basis_date)

    grouped: dict[date, dict[str, list[AggregatedItem]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for item in items:
        grouped[item.effective_work_date][item.store].append(item)
    date_totals = detailed_totals_by_date_product(items)

    for work_date in sorted(grouped):
        _add_work_heading(document, work_date)
        for store in sorted(grouped[work_date]):
            _add_store_table(
                document,
                store,
                work_date,
                grouped[work_date][store],
                config,
            )
        totals = sorted(
            (
                (product, unit, total)
                for (total_work_date, product, unit), total in date_totals.items()
                if total_work_date == work_date
            ),
            key=lambda value: value[0],
        )
        _add_totals_box(
            document,
            f"【{work_date.month}/{work_date.day}作業分 商品別合計】",
            totals,
        )

    totals = sorted(
        (
            (product, unit, total)
            for (product, unit), total in detailed_grand_totals(items).items()
        ),
        key=lambda value: value[0],
    )
    _add_totals_box(
        document,
        "全体商品別総合計",
        totals,
        double_border=True,
    )

    output = BytesIO()
    document.save(output)
    return output.getvalue()
