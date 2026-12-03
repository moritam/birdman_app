"""指名対決 (ゴースト飛行の ?rival= 指名と対決カード) のテスト。"""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.judge import FakeJudge
from app.main import create_app
from test_api import make_png, post


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))


@pytest.fixture
def two_flights(client):
    a = post(client, name="甲", image=make_png((200, 30, 30))).json()
    b = post(client, name="乙", image=make_png((30, 30, 200))).json()
    return a, b


def test_versus_card_is_a_1200x630_png(client, two_flights):
    a, b = two_flights
    res = client.get(f"/api/flights/{a['id']}/versus-card.png", params={"opponent": b["id"]})
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(res.content)).size == (1200, 630)


def test_versus_card_unknown_flight_is_404(client, two_flights):
    _, b = two_flights
    res = client.get("/api/flights/9999/versus-card.png", params={"opponent": b["id"]})
    assert res.status_code == 404


def test_versus_card_unknown_opponent_is_404(client, two_flights):
    a, _ = two_flights
    res = client.get(f"/api/flights/{a['id']}/versus-card.png", params={"opponent": 9999})
    assert res.status_code == 404
    assert "対決相手" in res.json()["detail"]["error"]


def test_versus_card_against_itself_is_400(client, two_flights):
    a, _ = two_flights
    res = client.get(f"/api/flights/{a['id']}/versus-card.png", params={"opponent": a["id"]})
    assert res.status_code == 400


def test_versus_card_survives_missing_images(client, two_flights, tmp_path):
    a, b = two_flights
    for f in (tmp_path / "uploads").iterdir():
        f.unlink()  # 画像が消えていても文字だけで出せる
    res = client.get(f"/api/flights/{a['id']}/versus-card.png", params={"opponent": b["id"]})
    assert res.status_code == 200
    assert Image.open(io.BytesIO(res.content)).size == (1200, 630)


@pytest.fixture
def spa_client(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><html><head><title>鳥人間グランプリ</title></head><body></body></html>", encoding="utf-8")
    return TestClient(create_app(data_dir=tmp_path / "data", judge=FakeJudge(), rate_limit=0,
                                 dist_dir=dist, public_url="https://birdman.example"))


def test_versus_page_preview_uses_versus_card(spa_client):
    a = post(spa_client, name="甲", image=make_png((200, 30, 30))).json()
    b = post(spa_client, name="乙", image=make_png((30, 30, 200))).json()
    html = spa_client.get(f"/flights/{a['id']}", params={"rival": b["id"]}).text
    assert (f'<meta property="og:image" content="https://birdman.example/api/flights/{a["id"]}'
            f'/versus-card.png?opponent={b["id"]}" />') in html


def test_versus_page_preview_falls_back_for_unknown_or_self_rival(spa_client):
    a = post(spa_client, name="甲").json()
    for rival in ("9999", str(a["id"]), "abc"):
        html = spa_client.get(f"/flights/{a['id']}", params={"rival": rival}).text
        assert f'/api/flights/{a["id"]}/card.png' in html
        assert "versus-card" not in html
