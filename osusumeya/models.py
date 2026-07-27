from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ParsedOrder:
    store_raw: str
    delivery_date: date
    product_code: str
    product_name_raw: str
    quantity: Decimal
    unit_raw: str
    source_line: str
    invoice_number: str = ""


@dataclass(frozen=True)
class ParsedInvoice:
    invoice_number: str
    store_raw: str
    delivery_date: date
    items: tuple[ParsedOrder, ...]


@dataclass(frozen=True)
class NormalizedOrder:
    store: str
    original_date: date
    product_code: str
    product: str
    quantity: Decimal
    unit: str
    is_registered: bool


@dataclass
class AggregatedItem:
    store: str
    original_dates: set[date]
    actual_date: date
    product: str
    unit: str
    original_quantity: Decimal
    spec_adjustment: Decimal = Decimal("0")
    lot_addition: Decimal = Decimal("0")
    shipping_quantity: Decimal | None = None
    shipping_pieces: int | None = None
    work_date: date | None = None
    actual_dates: set[date] = field(default_factory=set)

    @property
    def adjusted_quantity(self) -> Decimal:
        return self.original_quantity + self.spec_adjustment

    @property
    def final_quantity(self) -> Decimal:
        base = (
            self.shipping_quantity
            if self.shipping_quantity is not None
            else self.adjusted_quantity
        )
        return base + self.lot_addition

    @property
    def effective_work_date(self) -> date:
        return self.work_date or self.actual_date

    @property
    def delivery_dates(self) -> set[date]:
        return self.actual_dates or {self.actual_date}


@dataclass
class ProductTotal:
    order_quantity: Decimal = Decimal("0")
    shipping_quantity: Decimal = Decimal("0")
    pieces: int = 0


@dataclass
class ParseResult:
    orders: list[ParsedOrder] = field(default_factory=list)
    invoices: list[ParsedInvoice] = field(default_factory=list)
    unread_lines: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class AggregationResult:
    items: list[AggregatedItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
