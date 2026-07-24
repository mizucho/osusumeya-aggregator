from datetime import date
from decimal import Decimal
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import RESPONSIVE_CSS, mobile_cards_html, preview_rows
from osusumeya.models import AggregatedItem


ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PATH = ROOT / "tests" / "fixtures" / "infomart_sample.txt"


def sample_item() -> AggregatedItem:
    return AggregatedItem(
        store="おすすめ屋 上野店",
        original_dates={date(2026, 7, 24)},
        actual_date=date(2026, 7, 24),
        work_date=date(2026, 7, 24),
        product="藁焼き鰹たたき2.5上PS",
        unit="kg",
        original_quantity=Decimal("2.5"),
        spec_adjustment=Decimal("0.5"),
        lot_addition=Decimal("3"),
    )


def test_preview_rows_show_quantity_breakdown():
    row = preview_rows([sample_item()])[0]
    assert row["注文数量"] == "2.5kg"
    assert row["発送数量"] == "6kg"
    assert row["備考"] == "2.5kg→3kg / 最低ロット補完 +3kg"


def test_mobile_cards_show_store_product_quantities_and_notes():
    html = mobile_cards_html([sample_item()])
    assert "おすすめ屋 上野店" in html
    assert "藁焼き鰹たたき2.5上PS" in html
    assert "注文 2.5kg" in html
    assert "発送 6kg" in html
    assert "最低ロット補完 +3kg" in html
    assert 'class="store-card"' in html


def test_responsive_css_covers_mobile_layout_requirements():
    assert "@media (max-width: 768px)" in RESPONSIVE_CSS
    assert "min-height: 350px" in RESPONSIVE_CSS
    assert "min-height: 48px" in RESPONSIVE_CSS
    assert "overflow-x: hidden" in RESPONSIVE_CSS
    assert ".st-key-desktop_results" in RESPONSIVE_CSS


def test_streamlit_initial_screen_has_required_inputs():
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert not app.exception
    assert app.title[0].value == (
        "水長水産向け おすすめ屋 インフォマート集計アプリ"
    )
    assert app.date_input[0].label == "集計基準日"
    assert app.text_area[0].label == (
        "インフォマートの一覧画面からコピーした文章"
    )
    assert app.button[0].label == "集計実行"


def test_streamlit_runs_sample_and_shows_preview_and_download():
    sample_text = SAMPLE_PATH.read_text(encoding="utf-8")
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.text_area[0].input(sample_text)
    app.button[0].click().run(timeout=10)

    assert not app.exception
    assert "伝票 20件、明細 34件" in app.success[0].value
    assert len(app.dataframe) == 1
    assert len(app.dataframe[0].value) > 0
    download_buttons = app.get("download_button")
    assert len(download_buttons) == 1
    assert download_buttons[0].label == "集計帳票（DOCX）をダウンロード"

    app.run()
    assert app.text_area[0].value == sample_text


def test_streamlit_empty_input_shows_error_without_preview():
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    app.button[0].click().run()
    assert app.error[0].value == (
        "インフォマートの文章を貼り付けてください。"
    )
    assert len(app.dataframe) == 0
