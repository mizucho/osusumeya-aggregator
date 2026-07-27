from __future__ import annotations

from collections import defaultdict
from datetime import date
from html import escape

import streamlit as st

from osusumeya.config import AppConfig, load_config
from osusumeya.document import build_docx, format_decimal
from osusumeya.models import AggregatedItem
from osusumeya.service import run_aggregation


RESULT_KEYS = ("parsed", "result", "basis_date")

RESPONSIVE_CSS = """
<style>
html, body,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
    max-width: 100%;
    overflow-x: hidden !important;
}
[data-testid="stMainBlockContainer"] {
    width: 100%;
    max-width: 1180px;
    padding-top: 1.5rem;
    padding-bottom: 4rem;
}
.stTextArea textarea,
.stDateInput input {
    width: 100% !important;
    min-width: 0 !important;
    font-size: 16px !important;
    line-height: 1.55;
}
.stButton > button,
[data-testid="stDownloadButton"] > button {
    width: 100%;
    min-height: 48px;
    font-size: 16px;
    font-weight: 700;
    white-space: normal;
}
[data-testid="stDownloadButton"] > button {
    min-height: 54px;
    border: 2px solid #087f5b;
    background: #e6fcf5;
    color: #064e3b;
}
.mobile-preview {
    display: none;
}
.store-card {
    width: 100%;
    margin: 0 0 1rem;
    padding: 1rem;
    border: 2px solid #cbd5e1;
    border-radius: 12px;
    background: #ffffff;
    box-sizing: border-box;
    overflow: hidden;
}
.store-card__work-date {
    margin-bottom: .65rem;
    color: #475569;
    font-size: .95rem;
    font-weight: 700;
}
.store-card__name {
    margin: 0;
    color: #111827;
    font-size: 1.15rem;
    font-weight: 800;
    overflow-wrap: anywhere;
}
.store-card__delivery {
    margin: .3rem 0 .8rem;
    color: #475569;
    font-size: .95rem;
    overflow-wrap: anywhere;
}
.product-card-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(8rem, auto);
    gap: .35rem .8rem;
    padding: .75rem 0;
    border-top: 1px solid #e2e8f0;
}
.product-card-row__name {
    min-width: 0;
    color: #111827;
    font-size: 1rem;
    font-weight: 700;
    overflow-wrap: anywhere;
}
.product-card-row__quantity {
    color: #111827;
    font-size: 1rem;
    font-weight: 700;
    text-align: right;
    overflow-wrap: anywhere;
}
.product-card-row__note {
    grid-column: 1 / -1;
    color: #64748b;
    font-size: .92rem;
    line-height: 1.45;
    overflow-wrap: anywhere;
}
@media (max-width: 768px) {
    [data-testid="stMainBlockContainer"] {
        padding: 1rem .75rem 4rem;
    }
    h1 {
        font-size: 1.65rem !important;
        line-height: 1.25 !important;
    }
    h2, h3 {
        line-height: 1.3 !important;
    }
    .stTextArea textarea {
        min-height: 350px !important;
    }
    .st-key-desktop_results {
        display: none !important;
    }
    .mobile-preview {
        display: block;
        width: 100%;
    }
    .store-card {
        padding: .85rem;
    }
    .product-card-row {
        grid-template-columns: 1fr;
        gap: .25rem;
    }
    .product-card-row__quantity {
        text-align: left;
    }
}
</style>
"""


def item_notes(item: AggregatedItem) -> list[str]:
    notes: list[str] = []
    if item.shipping_pieces is not None:
        notes.append(f"{item.shipping_pieces}PC")
    if item.spec_adjustment:
        notes.append(
            f"{format_decimal(item.original_quantity)}{item.unit}"
            f"→{format_decimal(item.adjusted_quantity)}{item.unit}"
        )
    if item.lot_addition:
        notes.append(
            f"最低ロット補完 +{format_decimal(item.lot_addition)}{item.unit}"
        )
    return notes


def preview_rows(items: list[AggregatedItem]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for item in items:
        rows.append(
            {
                "店舗": item.store,
                "元納品日": "、".join(
                    value.strftime("%Y/%m/%d") for value in sorted(item.original_dates)
                ),
                "実納品日": "、".join(
                    value.strftime("%Y/%m/%d")
                    for value in sorted(item.delivery_dates)
                ),
                "作業日": item.effective_work_date.strftime("%Y/%m/%d"),
                "商品": item.product,
                "注文数量": (
                    f"{format_decimal(item.original_quantity)}{item.unit}"
                ),
                "発送数量": f"{format_decimal(item.final_quantity)}{item.unit}",
                "備考": " / ".join(item_notes(item)),
            }
        )
    return rows


def mobile_cards_html(items: list[AggregatedItem]) -> str:
    grouped: dict[tuple[date, str], list[AggregatedItem]] = defaultdict(list)
    for item in items:
        grouped[(item.effective_work_date, item.store)].append(item)

    cards: list[str] = ['<div class="mobile-preview">']
    for (work_date, store), group_items in sorted(grouped.items()):
        actual_dates = sorted(
            {
                actual
                for item in group_items
                for actual in item.delivery_dates
            }
        )
        delivery = "納品日：" + "・".join(
            f"{value:%Y/%m/%d}" for value in actual_dates
        )
        if any(work_date != actual for actual in actual_dates):
            delivery += f"（{work_date:%Y/%m/%d}発送）"
        cards.extend(
            [
                '<section class="store-card">',
                (
                    '<div class="store-card__work-date">'
                    f"{work_date:%Y/%m/%d} 作業分</div>"
                ),
                f'<h3 class="store-card__name">{escape(store)}</h3>',
                f'<div class="store-card__delivery">{escape(delivery)}</div>',
            ]
        )
        for item in group_items:
            notes = " / ".join(item_notes(item))
            cards.extend(
                [
                    '<div class="product-card-row">',
                    (
                        '<div class="product-card-row__name">'
                        f"{escape(item.product)}</div>"
                    ),
                    (
                        '<div class="product-card-row__quantity">'
                        f"注文 {format_decimal(item.original_quantity)}{escape(item.unit)}"
                        f" ／ 発送 {format_decimal(item.final_quantity)}"
                        f"{escape(item.unit)}</div>"
                    ),
                    (
                        '<div class="product-card-row__note">'
                        f"{escape(notes)}</div>"
                        if notes
                        else ""
                    ),
                    "</div>",
                ]
            )
        cards.append("</section>")
    cards.append("</div>")
    return "".join(cards)


def clear_previous_result() -> None:
    for key in RESULT_KEYS:
        st.session_state.pop(key, None)


def render_result(config: AppConfig, status_placeholder: object) -> None:
    result = st.session_state["result"]
    parsed = st.session_state["parsed"]
    basis_date = st.session_state["basis_date"]

    alert_parts: list[str] = []
    if parsed.unread_lines:
        alert_parts.append(f"読み取れなかった行 {len(parsed.unread_lines)}件")
    if result.warnings:
        alert_parts.append(f"警告 {len(result.warnings)}件")
    if alert_parts:
        status_placeholder.warning(
            "、".join(alert_parts) + "があります。画面下部で確認してください。"
        )

    st.subheader("解析結果プレビュー")
    st.success(
        f"伝票 {len(parsed.invoices)}件、明細 {len(parsed.orders)}件、"
        f"集計後 {len(result.items)}行を処理しました。"
    )

    if result.items:
        docx = build_docx(result.items, basis_date, config)
        st.markdown("### DOCXをダウンロード")
        st.download_button(
            "集計帳票（DOCX）をダウンロード",
            data=docx,
            file_name=f"{basis_date:%Y%m%d}_おすすめ屋集計.docx",
            mime=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
            use_container_width=True,
        )

        with st.container(key="desktop_results"):
            st.dataframe(
                preview_rows(result.items),
                use_container_width=True,
                hide_index=True,
            )
        st.markdown(mobile_cards_html(result.items), unsafe_allow_html=True)
    else:
        st.info("DOCXを作成できる集計結果がありません。")

    if parsed.unread_lines:
        with st.expander(
            f"読み取れなかった行（{len(parsed.unread_lines)}件）",
            expanded=True,
        ):
            st.code("\n".join(parsed.unread_lines))

    if result.warnings:
        with st.expander(f"警告（{len(result.warnings)}件）", expanded=True):
            for warning in result.warnings:
                st.warning(warning)


def main() -> None:
    st.set_page_config(
        page_title="おすすめ屋 インフォマート集計",
        page_icon="📦",
        layout="wide",
    )
    st.markdown(RESPONSIVE_CSS, unsafe_allow_html=True)
    st.title("水長水産向け おすすめ屋 インフォマート集計アプリ")
    st.caption(
        "インフォマートの一覧テキストから明細を抽出し、"
        "作業日・店舗・商品別に集計します。"
    )
    status_placeholder = st.empty()

    try:
        config = load_config()
    except Exception as exc:
        status_placeholder.error(f"設定ファイルを読み込めません: {exc}")
        st.stop()

    basis_date = st.date_input(
        "集計基準日",
        value=date.today(),
        format="YYYY/MM/DD",
        key="basis_date_input",
    )
    source_text = st.text_area(
        "インフォマートの一覧画面からコピーした文章",
        height=360,
        placeholder="「発注」を含む一覧テキストを貼り付けてください。",
        key="source_text",
    )

    with st.expander("休市日を編集", expanded=False):
        st.caption(
            "1行に1日、YYYY-MM-DD形式で入力してください。"
            "変更は今回の集計だけに適用されます。"
        )
        holiday_text = st.text_area(
            "休市日",
            value="\n".join(value.isoformat() for value in sorted(config.holidays)),
            height=220,
            label_visibility="collapsed",
            key="holiday_text",
        )

    if st.button("集計実行", type="primary", use_container_width=True):
        clear_previous_result()
        if not source_text.strip():
            status_placeholder.error(
                "インフォマートの文章を貼り付けてください。"
            )
        else:
            try:
                parsed, result = run_aggregation(
                    source_text,
                    config,
                    holiday_text,
                    basis_date=basis_date,
                )
                st.session_state["parsed"] = parsed
                st.session_state["result"] = result
                st.session_state["basis_date"] = basis_date
            except ValueError as exc:
                status_placeholder.error(str(exc))
            except Exception as exc:  # pragma: no cover - defensive UI path
                status_placeholder.error(f"集計中にエラーが発生しました: {exc}")

    if "result" in st.session_state:
        render_result(config, status_placeholder)


if __name__ == "__main__":
    main()
