"""おすすめ屋 インフォマート集計アプリ."""

from .aggregator import aggregate_orders
from .config import load_config
from .parser import parse_infomart_text

__all__ = ["aggregate_orders", "load_config", "parse_infomart_text"]

