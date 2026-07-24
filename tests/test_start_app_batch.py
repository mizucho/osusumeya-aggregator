from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
BATCH_PATH = ROOT / "start_app.bat"


def test_start_app_batch_contains_required_startup_steps():
    text = BATCH_PATH.read_text(encoding="utf-8")
    required_fragments = (
        'cd /d "%~dp0"',
        'set "VENV_PYTHON=%~dp0.venv\\Scripts\\python.exe"',
        '-m venv "%~dp0.venv"',
        'python -m venv "%~dp0.venv"',
        '"%VENV_PYTHON%" -m pip install -r "%~dp0requirements.txt"',
        '"%VENV_PYTHON%" -m streamlit run "%~dp0app.py"',
    )
    for fragment in required_fragments:
        assert fragment in text


def test_every_error_path_reaches_pause():
    text = BATCH_PATH.read_text(encoding="utf-8")
    assert text.count("goto :failed") == 6
    failed_block = text.split(":failed", 1)[1].split(":end", 1)[0]
    assert "pause" in failed_block
    assert "exit /b 1" in failed_block


def test_batch_file_avoids_utf8_console_mojibake():
    text = BATCH_PATH.read_text(encoding="utf-8")
    assert text.isascii()
