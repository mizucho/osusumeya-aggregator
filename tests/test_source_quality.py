from pathlib import Path

from osusumeya.parser import parse_infomart_text


ROOT = Path(__file__).resolve().parent.parent
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".txt"}
MOJIBAKE_MARKERS = (
    "\u00e3\u0081",
    "\u00e3\u0192",
    "\u7e3a",
    "\u7e67",
    "\u8700",
    "\ufffd",
)


def project_text_files():
    for path in ROOT.rglob("*"):
        if (
            path.is_file()
            and path.suffix.lower() in TEXT_SUFFIXES
            and not any("venv" in part.lower() for part in path.parts)
            and "__pycache__" not in path.parts
            and ".pytest_cache" not in path.parts
            and "output" not in path.parts
        ):
            yield path


def test_project_text_files_are_utf8_without_known_mojibake():
    for path in project_text_files():
        text = path.read_text(encoding="utf-8")
        assert not any(marker in text for marker in MOJIBAKE_MARKERS), path


def test_invalid_calendar_date_does_not_crash_parser():
    text = "\n".join(
        [
            "発注",
            "\t12345\t2026/02/30(月)\t \t上野店（(株)おすすめ屋）\t伝票を変更する",
            "2026/02/30(月)\t2026/02/28(土) 10:00\t担当\t100",
            "OS046\t鰹 軽減\t規格\t1,000\t1\tkg",
        ]
    )
    result = parse_infomart_text(text)
    assert result.invoices == []
    assert result.orders == []
    assert result.warnings == ["伝票を読み取れませんでした。貼り付け内容を確認してください。"]
