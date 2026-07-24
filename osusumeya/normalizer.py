from __future__ import annotations

import re
import unicodedata

from .config import AppConfig
from .models import NormalizedOrder, ParsedOrder


COMPANY_SUFFIX_RE = re.compile(r"\s*[（(]\s*\(?(?:株|株式会社)\)?おすすめ屋.*$")


def normalize_width(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def normalize_store_name(raw: str, config: AppConfig) -> str:
    value = normalize_width(raw).strip()
    value = COMPANY_SUFFIX_RE.sub("", value).strip()
    if value in config.store_aliases:
        return config.store_aliases[value]
    if value.startswith(("Kurosawa ", "URBAN ", "MALT ")):
        return value
    if "ビアガーデン" in value:
        return value
    return value if value.startswith("おすすめ屋 ") else f"おすすめ屋 {value}"


def normalize_order(order: ParsedOrder, config: AppConfig) -> NormalizedOrder:
    code = normalize_width(order.product_code).upper()
    raw_name = normalize_width(order.product_name_raw)
    rule = config.products.get(code)
    if rule is None:
        for key, candidate in config.product_name_rules.items():
            if normalize_width(key) in raw_name:
                rule = candidate
                break
    registered = rule is not None
    return NormalizedOrder(
        store=normalize_store_name(order.store_raw, config),
        original_date=order.delivery_date,
        product_code=code,
        product=rule.name if rule else raw_name,
        quantity=order.quantity,
        unit=rule.unit if rule else normalize_width(order.unit_raw),
        is_registered=registered,
    )

