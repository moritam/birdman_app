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


class CountingJudge(FakeJudge):
    def __init__(self, **overrides):
        self.calls = 0
        self.overrides = overrides

    def evaluate(self, image, media_type):
        self.calls += 1
        return super().evaluate(image, media_type) | self.overrides


def test_same_image_reuses_evaluation_and_flies_the_same(tmp_path):
    judge = CountingJudge()
    client = TestClient(create_app(data_dir=tmp_path, judge=judge, rate_limit=0))
    a = post(client, name="一人目").json()
    b = post(client, name="二人目").json()
    assert judge.calls == 1  # 2 回目は審査員 (API) を呼ばない
    assert (a["distance_m"], a["wind_ms"]) == (b["distance_m"], b["wind_ms"])
    assert a["evaluation"] == b["evaluation"]
    c = post(client, image=make_png((1, 2, 3))).json()
    assert judge.calls == 2 and c["evaluation"]["design_name"]


def test_inappropriate_image_is_rejected_and_not_saved(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=CountingJudge(is_appropriate=False), rate_limit=0))
    res = post(client)
    assert res.status_code == 422
    assert "載せられない" in res.json()["detail"]["errors"]["image"]
    assert client.get("/api/flights").json() == []
    assert list((tmp_path / "uploads").iterdir()) == []


@pytest.mark.parametrize("name", ["わるいことば", "ワルイコトバ", "わる い ことば", "ｗａｒｕｉ", "WARUI太郎"])
def test_ng_words_in_pilot_name(tmp_path, name):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0,
                                   ng_words=["わるいことば", "ワルイコトバ", "warui"]))
    res = post(client, name=name)
    assert res.status_code == 422
    assert "使えません" in res.json()["detail"]["errors"]["pilot_name"]
    assert post(client, name="よいパイロット").status_code == 201


def test_admin_delete(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, admin_token="s3cret"))
    flight = post(client).json()
    url = f"/api/flights/{flight['id']}"
    assert client.delete(url).status_code == 401
    assert client.delete(url, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.delete(url, headers={"Authorization": "Bearer s3cret"}).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(flight["image_url"]).status_code == 404
    assert client.delete(url, headers={"Authorization": "Bearer s3cret"}).status_code == 404


def test_admin_delete_is_disabled_without_token(client):
    flight = post(client).json()
    res = client.delete(f"/api/flights/{flight['id']}", headers={"Authorization": "Bearer "})
    assert res.status_code == 404
    assert client.get(f"/api/flights/{flight['id']}").status_code == 200


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


@pytest.fixture
def spa_client(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><html><head><title>鳥人間グランプリ</title></head><body></body></html>", encoding="utf-8")
    return TestClient(create_app(data_dir=tmp_path / "data", judge=FakeJudge(), rate_limit=0,
                                 dist_dir=dist, public_url="https://birdman.example"))


def test_flight_page_has_share_preview(spa_client):
    flight = post(spa_client, name='<i>"太郎"&</i>').json()
    html = spa_client.get(f"/flights/{flight['id']}").text
    assert f'<meta property="og:title" content="{flight["design_name"]} が' in html
    assert f'<meta property="og:image" content="https://birdman.example/api/flights/{flight["id"]}/card.png" />' in html
    assert '<meta property="og:image:width" content="1200" />' in html
    assert f'<meta property="og:url" content="https://birdman.example/flights/{flight["id"]}" />' in html
    assert 'summary_large_image' in html
    assert '<i>"太郎"&</i>' not in html and "&lt;i&gt;&quot;太郎&quot;&amp;&lt;/i&gt;" in html
    assert html.count("<title>") == 1


def test_other_pages_have_site_preview(spa_client):
    for path in ["/", "/ranking", "/flights/9999"]:
        html = spa_client.get(path).text
        assert '<meta property="og:title" content="鳥人間グランプリ" />' in html
        assert "og:image" not in html


def test_switching_judge_model_does_not_reuse_other_models_result(tmp_path):
    first = CountingJudge()
    first.version = "v:claude-opus-5-5"
    post(TestClient(create_app(data_dir=tmp_path, judge=first, rate_limit=0)))

    second = CountingJudge()
    second.version = "v:claude-haiku-5-5"
    post(TestClient(create_app(data_dir=tmp_path, judge=second, rate_limit=0)), name="二人目")
    assert second.calls == 1  # 別モデルなので審査し直す


def test_share_card_is_a_1200x630_png(client):
    flight = post(client).json()
    res = client.get(f"/api/flights/{flight['id']}/card.png")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert "max-age" in res.headers["cache-control"]
    assert Image.open(io.BytesIO(res.content)).size == (1200, 630)


def test_share_card_survives_long_names_and_missing_image(tmp_path):
    app_client = TestClient(create_app(data_dir=tmp_path, judge=LongNameJudge(),
                                       rate_limit=0))
    flight = post(app_client, name="長" * 20).json()
    for f in (tmp_path / "uploads").iterdir():
        f.unlink()  # 画像が消えていても文字だけで出せる
    res = app_client.get(f"/api/flights/{flight['id']}/card.png")
    assert res.status_code == 200
    assert Image.open(io.BytesIO(res.content)).size == (1200, 630)


def test_share_card_404(client):
    assert client.get("/api/flights/9999/card.png").status_code == 404


class LongNameJudge(FakeJudge):
    def evaluate(self, image, media_type):
        return super().evaluate(image, media_type) | {"design_name": "とても長い機体名" * 4 + "🐦"}

