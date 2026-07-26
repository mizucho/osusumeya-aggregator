from __future__ import annotations

from dataclasses import replace
from datetime import date

from .aggregator import aggregate_orders
from .config import AppConfig
from .models import AggregationResult, ParseResult
from .parser import parse_infomart_text


def parse_holidays(text: str) -> frozenset[date]:
    values: set[date] = set()
    for number, line in enumerate(text.splitlines(), 1):
        value = line.strip()
        if not value:
            continue
        try:
            values.add(date.fromisoformat(value.replace("/", "-")))
        except ValueError as exc:
            raise ValueError(f"休市日の{number}行目が不正です: {value}") from exc
    return frozenset(values)


def run_aggregation(
    text: str,
    config: AppConfig,
    holiday_text: str | None = None,
    basis_date: date | None = None,
) -> tuple[ParseResult, AggregationResult]:
    effective_config = (
        replace(config, holidays=parse_holidays(holiday_text))
        if holiday_text is not None
        else config
    )
    parsed = parse_infomart_text(text)
    aggregated = aggregate_orders(
        parsed.orders,
        effective_config,
        basis_date=basis_date,
    )
    aggregated.warnings = parsed.warnings + aggregated.warnings
    return parsed, aggregated
