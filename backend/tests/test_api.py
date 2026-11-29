import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.judge import FakeJudge, JudgeError
from app.main import create_app



def make_png(color=(200, 220, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, "PNG")
    return buf.getvalue()


PNG = make_png()


class FailingJudge:
    def evaluate(self, image, media_type):
        raise JudgeError("この画像は審査を断られました。")


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))


def post(client, name="テスト太郎", image=PNG, filename="plane.png"):
    return client.post("/api/flights", data={"pilot_name": name},
                       files={"image": (filename, image, "image/png")})


def test_create_flight_returns_result_with_rank(client):
    res = post(client)
    assert res.status_code == 201
    body = res.json()
    assert body["pilot_name"] == "テスト太郎"
    assert body["distance_m"] > 0
    assert body["rank"] == 1 and body["total"] == 1
    assert body["path"][0]["y"] == 10.0
    assert body["evaluation"]["judge_comment"]
    saved = Image.open(io.BytesIO(client.get(body["image_url"]).content))
    assert saved.format == "PNG" and saved.size == (64, 48)
    assert body["image_url"].endswith(".png")


def test_ranking_is_sorted_by_distance(client):
    for i in range(5):
        post(client, name=f"p{i}", image=make_png((i * 40, 100, 200)))
    ranking = client.get("/api/flights").json()
    distances = [f["distance_m"] for f in ranking]
    assert distances == sorted(distances, reverse=True)
    assert ranking[0]["rank"] == 1
    assert "path" not in ranking[0]  # 一覧には重い経路を含めない


def test_get_flight_and_404(client):
    flight_id = post(client).json()["id"]
    assert client.get(f"/api/flights/{flight_id}").status_code == 200
    assert client.get("/api/flights/9999").status_code == 404


@pytest.mark.parametrize("name,image,field", [
    ("", PNG, "pilot_name"),
    ("あ" * 21, PNG, "pilot_name"),
    ("ok", b"not an image", "image"),
    ("ok", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image"),  # 先頭だけ PNG の偽物
    ("ok", b"\x89PNG\r\n\x1a\n" + b"\x00" * (15 * 1024 * 1024), "image"),
])
def test_validation_errors(client, name, image, field):
    res = post(client, name=name, image=image)
    assert res.status_code == 422
    assert field in res.json()["detail"]["errors"]


def test_judge_error_returns_502_and_saves_nothing(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FailingJudge(), rate_limit=0))
    res = post(client)
    assert res.status_code == 502
    assert "断られました" in res.json()["detail"]["error"]
    assert client.get("/api/flights").json() == []


def test_rate_limit(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=2))
    assert post(client).status_code == 201
    assert post(client).status_code == 201
    assert post(client).status_code == 429


def test_large_phone_photo_is_accepted_and_shrunk(client):
    # スマホ写真くらいの、5MB を超える JPEG (ランダムな画素で圧縮を効きにくくする)
    import random
    side = 3000
    photo = Image.frombytes("RGB", (side, side), random.Random(1).randbytes(side * side * 3))
    buf = io.BytesIO()
    photo.save(buf, "JPEG", quality=95)
    assert len(buf.getvalue()) > 5 * 1024 * 1024

    res = post(client, image=buf.getvalue(), filename="photo.jpg")
    assert res.status_code == 201
    saved = client.get(res.json()["image_url"]).content
    assert len(saved) <= 3_750_000
    assert max(Image.open(io.BytesIO(saved)).size) == 2000
