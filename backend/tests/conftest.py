import os

import pytest

import app.main  # noqa: F401  (ここで .env が読み込まれるので、その後に消す)


@pytest.fixture(autouse=True)
def without_local_settings(monkeypatch):
    """手元の .env の設定 (BIRDMAN_*) でテスト結果が変わらないようにする。"""
    for name in [n for n in os.environ if n.startswith("BIRDMAN_")]:
        monkeypatch.delenv(name)
