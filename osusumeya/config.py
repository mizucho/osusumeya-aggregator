from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any


CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@dataclass(frozen=True)
class ProductRule:
    name: str
    unit: str


@dataclass(frozen=True)
class AppConfig:
    products: dict[str, ProductRule]
    product_name_rules: dict[str, ProductRule]
    store_aliases: dict[str, str]
    yellow_stores: frozenset[str]
    pink_stores: frozenset[str]
    minimum_lot_stores: frozenset[str]
    holidays: frozenset[date]


def _read_json(name: str) -> Any:
    with (CONFIG_DIR / name).open(encoding="utf-8") as file:
        return json.load(file)


def load_config() -> AppConfig:
    products_data = _read_json("products.json")
    stores = _read_json("stores.json")
    calendar = _read_json("market_holidays_2026.json")
    holiday_values = [
        value
        for month_values in calendar["months"].values()
        for value in month_values
    ]
    return AppConfig(
        products={
            code.upper(): ProductRule(value["name"], value["unit"])
            for code, value in products_data["codes"].items()
        },
        product_name_rules={
            name: ProductRule(value["name"], value["unit"])
            for name, value in products_data["names"].items()
        },
        store_aliases=stores.get("aliases", {}),
        yellow_stores=frozenset(stores["yellow"]),
        pink_stores=frozenset(stores["pink"]),
        minimum_lot_stores=frozenset(stores["minimum_lot"]),
        holidays=frozenset(date.fromisoformat(value) for value in holiday_values),
    )
