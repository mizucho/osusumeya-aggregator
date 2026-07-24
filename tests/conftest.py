from pathlib import Path

import pytest

from osusumeya.config import load_config


@pytest.fixture
def config():
    return load_config()


@pytest.fixture
def sample_text():
    return (Path(__file__).parent / "fixtures" / "sample_infomart.txt").read_text(
        encoding="utf-8"
    )

