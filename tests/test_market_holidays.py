import json
import re
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "market_holidays_2026.json"
README_PATH = ROOT / "README.md"


def load_market_holidays():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_market_holiday_config_has_all_months_and_confirmed_status():
    data = load_market_holidays()
    assert data["year"] == 2026
    assert data["status"] == "confirmed"
    assert list(data["months"]) == [f"{month:02d}" for month in range(1, 13)]
    assert "全114日を確認済み" in data["source_note"]


def test_market_holiday_dates_are_valid_sorted_unique_and_in_correct_month():
    data = load_market_holidays()
    all_values = []
    for month_key, values in data["months"].items():
        assert values == sorted(values)
        for value in values:
            parsed = date.fromisoformat(value)
            assert parsed.year == data["year"]
            assert parsed.month == int(month_key)
        all_values.extend(values)
    assert len(all_values) == len(set(all_values))
    assert len(all_values) == 114


def test_market_holiday_monthly_counts_match_source_calendar():
    data = load_market_holidays()
    expected_counts = {
        "01": 12,
        "02": 9,
        "03": 10,
        "04": 9,
        "05": 10,
        "06": 8,
        "07": 10,
        "08": 11,
        "09": 10,
        "10": 8,
        "11": 9,
        "12": 8,
    }
    assert {
        month: len(values) for month, values in data["months"].items()
    } == expected_counts


def test_readme_review_table_matches_config_exactly():
    data = load_market_holidays()
    readme = README_PATH.read_text(encoding="utf-8")
    table = readme.split("<!-- MARKET_HOLIDAYS_2026_START -->", 1)[1].split(
        "<!-- MARKET_HOLIDAYS_2026_END -->", 1
    )[0]
    table_dates = re.findall(r"2026-\d{2}-\d{2}", table)
    config_dates = [
        value for values in data["months"].values() for value in values
    ]
    assert table_dates == config_dates
    assert table.count("| 確認済み |") == 12
