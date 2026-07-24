from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .models import ParseResult, ParsedInvoice, ParsedOrder


DATE_RE = re.compile(
    r"^(?P<year>20\d{2})/(?P<month>\d{1,2})/(?P<day>\d{1,2})(?:\([^)]+\))?$"
)
PRODUCT_CODE_RE = re.compile(r"^[A-Za-z]{1,5}\d[\w-]*$")
UNIT_RE = re.compile(r"^(?:kg|C/S|CS|PC|枚|本|箱)$", re.IGNORECASE)


def _parse_date(value: str) -> date | None:
    match = DATE_RE.match(value.strip())
    if not match:
        return None
    try:
        return date(int(match["year"]), int(match["month"]), int(match["day"]))
    except ValueError:
        return None


def _columns(line: str) -> list[str]:
    return [column.strip() for column in line.split("\t") if column.strip()]


def _invoice_blocks(text: str) -> list[tuple[int, list[str]]]:
    blocks: list[tuple[int, list[str]]] = []
    current: list[str] | None = None
    start_line = 0
    for number, raw_line in enumerate(text.splitlines(), 1):
        if raw_line.strip() == "発注":
            if current is not None:
                blocks.append((start_line, current))
            current = []
            start_line = number
        elif current is not None:
            current.append(raw_line)
    if current is not None:
        blocks.append((start_line, current))
    return blocks


def _parse_block(start_line: int, lines: list[str], result: ParseResult) -> None:
    invoice_number: str | None = None
    store: str | None = None
    delivery_date: date | None = None

    # 発注直後の行: 伝票No. / 伝票日付 / 店舗 / 操作表示
    header_index = -1
    for index, line in enumerate(lines):
        columns = _columns(line)
        if len(columns) >= 3 and columns[0].isdigit() and _parse_date(columns[1]):
            invoice_number = columns[0]
            store = columns[2]
            header_index = index
            break
    if invoice_number is None or store is None:
        _parse_simple_block(start_line, lines, result)
        return

    # ヘッダー以後、最初の日付だけの列が納品日。ヘッダー内の伝票日付は除外する。
    for line in lines[header_index + 1 :]:
        columns = _columns(line)
        if columns:
            parsed_date = _parse_date(columns[0])
            if parsed_date is not None:
                delivery_date = parsed_date
                break
    if delivery_date is None:
        result.unread_lines.append(f"伝票{invoice_number}: 納品日を読めません")
        return

    items: list[ParsedOrder] = []
    for offset, line in enumerate(lines, start_line + 1):
        columns = _columns(line)
        if not columns or not PRODUCT_CODE_RE.match(columns[0]):
            continue
        if len(columns) < 4 or not UNIT_RE.match(columns[-1]):
            result.unread_lines.append(f"{offset}行目（商品明細形式不正）: {line.strip()}")
            continue
        try:
            quantity = Decimal(columns[-2].replace(",", ""))
        except InvalidOperation:
            result.unread_lines.append(f"{offset}行目（数量不正）: {line.strip()}")
            continue
        product_name = re.sub(r"\s+軽減$", "", columns[1]).strip()
        items.append(
            ParsedOrder(
                store_raw=store,
                delivery_date=delivery_date,
                product_code=columns[0],
                product_name_raw=product_name,
                quantity=quantity,
                unit_raw=columns[-1],
                source_line=line.strip(),
                invoice_number=invoice_number,
            )
        )
    if not items:
        result.warnings.append(f"伝票{invoice_number}: 商品明細がありません")
    result.orders.extend(items)
    result.invoices.append(
        ParsedInvoice(invoice_number, store, delivery_date, tuple(items))
    )


def _parse_simple_block(start_line: int, lines: list[str], result: ParseResult) -> None:
    """テスト入力や手入力で使われる、タブ列と伝票番号がない簡略形式。"""
    meaningful = [(index, line.strip()) for index, line in enumerate(lines) if line.strip()]
    store_entry = next(
        ((index, line) for index, line in meaningful if "おすすめ屋" in line), None
    )
    if store_entry is None:
        # 画面上部の件数タブなど、伝票ではない「発注」見出し。
        return
    store_index, store = store_entry
    delivery_date = next(
        (
            parsed
            for index, line in meaningful
            if index > store_index
            for parsed in [_parse_date(line)]
            if parsed is not None
        ),
        None,
    )
    if delivery_date is None:
        return
    invoice_number = f"番号なし-{start_line}"
    items: list[ParsedOrder] = []
    simple_item_re = re.compile(
        r"^(?P<code>[A-Za-z]{1,5}\d[\w-]*)\s+(?P<name>.+?)\s+"
        r"(?P<qty>[+-]?\d+(?:\.\d+)?)\s+(?P<unit>kg|C/S|CS|PC|枚|本|箱)$",
        re.IGNORECASE,
    )
    for offset, line in enumerate(lines, start_line + 1):
        match = simple_item_re.match(line.strip())
        if not match:
            continue
        item = ParsedOrder(
            store_raw=store,
            delivery_date=delivery_date,
            product_code=match["code"],
            product_name_raw=match["name"],
            quantity=Decimal(match["qty"]),
            unit_raw=match["unit"],
            source_line=line.strip(),
            invoice_number=invoice_number,
        )
        items.append(item)
    result.orders.extend(items)
    result.invoices.append(
        ParsedInvoice(invoice_number, store, delivery_date, tuple(items))
    )


def parse_infomart_text(text: str) -> ParseResult:
    result = ParseResult()
    for start_line, lines in _invoice_blocks(text):
        _parse_block(start_line, lines, result)
    if not result.invoices:
        result.warnings.append("伝票を読み取れませんでした。貼り付け内容を確認してください。")
    return result
