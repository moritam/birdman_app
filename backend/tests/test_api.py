import io
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.judge import FakeJudge, JudgeError
from app.main import create_app, judge_day



def make_png(color=(200, 220, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, "PNG")
    return buf.getvalue()


PNG = make_png()


class FailingJudge:
    def evaluate(self, image, media_type, locale="ja"):
        raise JudgeError("この画像は審査を断られました。")


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))


def post(client, name="テスト太郎", image=PNG, filename="plane.png", glyph=None):
    data = {"pilot_name": name} | ({"glyph": glyph} if glyph is not None else {})
    return client.post("/api/flights", data=data,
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

    def evaluate(self, image, media_type, locale="ja"):
        self.calls += 1
        return super().evaluate(image, media_type, locale) | self.overrides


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


def test_locale_en_gets_english_evaluation_and_its_own_cache(tmp_path):
    judge = CountingJudge()
    client = TestClient(create_app(data_dir=tmp_path, judge=judge, rate_limit=0))

    def post_locale(locale):
        data = {"pilot_name": "テスト太郎"} | ({"locale": locale} if locale is not None else {})
        return client.post("/api/flights", data=data,
                           files={"image": ("plane.png", PNG, "image/png")}).json()

    ja = post_locale(None)  # 未指定は日本語 (後方互換)
    assert ja["evaluation"]["locale"] == "ja"
    assert "デモ審査" in ja["evaluation"]["judge_comment"]

    en = post_locale("en")  # 同じ画像でも、言語が違えば審査し直す
    assert judge.calls == 2
    assert en["evaluation"]["locale"] == "en"
    assert "demo" in en["evaluation"]["judge_comment"].lower()

    again = post_locale("en")  # 同じ画像・同じ言語なら使い回す
    assert judge.calls == 2
    assert again["evaluation"] == en["evaluation"]

    fallback = post_locale("fr")  # 対応していない言語は日本語として扱う
    assert judge.calls == 2  # 日本語の審査結果が使い回される
    assert fallback["evaluation"]["locale"] == "ja"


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
    def evaluate(self, image, media_type, locale="ja"):
        return super().evaluate(image, media_type, locale) | {"design_name": "とても長い機体名" * 4 + "🐦"}


class TypedJudge(FakeJudge):
    """画像の色で機体の種類と採点を決める (ランキングの絞り込みのテスト用)。"""

    def evaluate(self, image, media_type, locale="ja"):
        ev = super().evaluate(image, media_type, locale)
        return ev | {"aircraft_type": "glider", "scores": {k: 8 for k in ev["scores"]} | {"propulsion": 0},
                     "predicted_failure": "none"}


def test_ranking_filters_by_period_type_and_pilot(tmp_path):
    import sqlite3
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))
    ids = [post(client, name=n, image=make_png((i * 50, 90, 160))).json()["id"]
           for i, n in enumerate(["古参", "新人", "新人", "常連"])]
    # 1 件目を 40 日前、2 件目を 10 日前の記録にする
    with sqlite3.connect(tmp_path / "birdman.sqlite") as db:
        db.execute("UPDATE flights SET created_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (ids[0],))
        db.execute("UPDATE flights SET created_at = datetime('now', '-10 days') || '+00:00' WHERE id = ?", (ids[1],))
        db.execute("UPDATE flights SET aircraft_type = 'glider'")
        db.execute("UPDATE flights SET aircraft_type = 'human_powered_prop' WHERE id = ?", (ids[3],))

    def got(**params):
        return client.get("/api/flights", params=params).json()

    assert {f["id"] for f in got()} == set(ids)
    assert {f["id"] for f in got(period="month")} == set(ids[1:])
    assert {f["id"] for f in got(period="week")} == set(ids[2:])
    assert [f["id"] for f in got(type="human_powered_prop")] == [ids[3]]
    assert ids[3] not in {f["id"] for f in got(type="glider")}

    for params in [{}, {"period": "week"}, {"type": "glider"}]:
        ranking = got(**params)
        # 絞り込んだ中で 1 位から付く
        assert ranking[0]["rank"] == 1

    # 自分の記録: 全体の中の順位のまま、そのパイロットの記録だけ
    overall = {f["id"]: f["rank"] for f in got()}
    mine = got(pilot=" 新人 ")
    assert {f["id"] for f in mine} == {ids[1], ids[2]}
    assert all(f["rank"] == overall[f["id"]] for f in mine)


def test_ranking_rejects_unknown_period_and_type(client):
    assert client.get("/api/flights", params={"period": "year"}).status_code == 422
    assert client.get("/api/flights", params={"type": "rocket"}).status_code == 422


def test_ranking_ties_share_a_rank(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=TypedJudge(), rate_limit=0))
    import sqlite3
    a = post(client, name="a", image=make_png((1, 1, 1))).json()["id"]
    b = post(client, name="b", image=make_png((2, 2, 2))).json()["id"]
    c = post(client, name="c", image=make_png((3, 3, 3))).json()["id"]
    with sqlite3.connect(tmp_path / "birdman.sqlite") as db:
        db.execute("UPDATE flights SET distance_m = 100 WHERE id IN (?, ?)", (a, b))
        db.execute("UPDATE flights SET distance_m = 50 WHERE id = ?", (c,))
    assert [(f["id"], f["rank"]) for f in client.get("/api/flights").json()] == [(a, 1), (b, 1), (c, 3)]


def test_glyph_is_saved_and_filters_the_ranking(client):
    plain = post(client, name="スライダー派").json()
    glyph = post(client, name="文字派", image=make_png((10, 20, 30)), glyph=" 風 ").json()
    assert plain["glyph"] is None
    assert glyph["glyph"] == "風"
    assert client.get(f"/api/flights/{glyph['id']}").json()["glyph"] == "風"

    ranking = client.get("/api/flights", params={"glyph": "true"}).json()
    assert [(f["id"], f["glyph"], f["rank"]) for f in ranking] == [(glyph["id"], "風", 1)]
    assert len(client.get("/api/flights").json()) == 2


@pytest.mark.parametrize("glyph", ["風雲", "A B"])
def test_glyph_must_be_one_character(client, glyph):
    res = post(client, glyph=glyph)
    assert res.status_code == 422
    assert "glyph" in res.json()["detail"]["errors"]


def test_ng_word_glyph_is_rejected(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, ng_words=["卍"]))
    assert "glyph" in post(client, glyph="卍").json()["detail"]["errors"]


@pytest.mark.parametrize("glyph", ["風", "👨‍👩‍👧"])  # 絵文字はフォントに無いので判子なしで出る
def test_share_card_with_glyph(client, glyph):
    flight = post(client, glyph=glyph).json()
    res = client.get(f"/api/flights/{flight['id']}/card.png")
    assert res.status_code == 200
    assert Image.open(io.BytesIO(res.content)).size == (1200, 630)


def test_rate_limit_uses_the_proxy_client_ip_header(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=1,
                                   client_ip_header="Fly-Client-IP"))

    def post_from(ip, color):
        return client.post("/api/flights", data={"pilot_name": "a"}, headers={"Fly-Client-IP": ip},
                           files={"image": ("p.png", make_png(color), "image/png")})

    assert post_from("203.0.113.1", (1, 2, 3)).status_code == 201
    assert post_from("203.0.113.1", (4, 5, 6)).status_code == 429  # 同じ人は制限される
    assert post_from("203.0.113.2", (7, 8, 9)).status_code == 201  # 別の人は制限されない


def test_daily_limit_stops_judging_but_not_reused_results(tmp_path):
    judge = CountingJudge()
    client = TestClient(create_app(data_dir=tmp_path, judge=judge, rate_limit=0, daily_limit=2))
    assert post(client, image=make_png((1, 1, 1))).status_code == 201
    assert post(client, image=make_png((2, 2, 2))).status_code == 201
    res = post(client, image=make_png((3, 3, 3)))
    assert res.status_code == 429
    assert "本日の審査の受付は終了" in res.json()["detail"]["error"]
    assert post(client, image=make_png((1, 1, 1))).status_code == 201  # 審査済みの画像は API を呼ばない
    assert judge.calls == 2


def test_daily_limit_survives_restart_and_resets_the_next_day(tmp_path, monkeypatch):
    def start():
        return TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, daily_limit=1))

    monkeypatch.setattr("app.main.judge_day", lambda: "2026-12-01")
    assert post(start(), image=make_png((1, 1, 1))).status_code == 201
    assert post(start(), image=make_png((2, 2, 2))).status_code == 429  # 再起動しても数え直さない
    monkeypatch.setattr("app.main.judge_day", lambda: "2026-12-02")
    assert post(start(), image=make_png((2, 2, 2))).status_code == 201


@pytest.mark.parametrize("judge,status", [(FailingJudge(), 502), (CountingJudge(is_appropriate=False), 422)])
def test_failed_or_rejected_judgement_counts_toward_the_daily_limit(tmp_path, judge, status):
    client = TestClient(create_app(data_dir=tmp_path, judge=judge, rate_limit=0, daily_limit=1))
    assert post(client).status_code == status
    assert post(client).status_code == 429


def test_daily_limit_zero_means_unlimited(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, daily_limit=0))
    assert all(post(client, image=make_png((i, 0, 0))).status_code == 201 for i in range(3))


def test_daily_limit_day_changes_at_midnight_in_japan(monkeypatch):
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr("app.main.datetime", FixedClock)
    assert judge_day() == "2026-12-02"  # UTC 15:00 = 日本時間の翌日 0:00


def test_unknown_pages_are_404_but_still_show_the_app(spa_client):
    flight = post(spa_client).json()
    for path in ["/", "/design", "/ranking", "/ranking/", f"/flights/{flight['id']}"]:
        res = spa_client.get(path)
        assert (res.status_code, res.headers["cache-control"]) == (200, "no-cache"), path
    for path in ["/nope", "/flights/9999", "/api/nope"]:
        res = spa_client.get(path)
        assert res.status_code == 404 and "<title>" in res.text, path


def test_static_files_are_cached(spa_client, tmp_path):
    (tmp_path / "dist" / "assets" / "app-abc123.js").write_text("1")
    assert "immutable" in spa_client.get("/assets/app-abc123.js").headers["cache-control"]
    assert spa_client.get("/assets/missing.js").status_code == 404
    image_url = post(spa_client).json()["image_url"]
    assert spa_client.get(image_url).headers["cache-control"] == "public, max-age=3600"
def _wing_png(scale=1) -> bytes:
    from PIL import ImageDraw
    img = Image.new("RGB", (200, 120), "white")
    d = ImageDraw.Draw(img)
    d.line([(10, 66), (100, 42), (190, 66)], fill="black", width=5)
    d.ellipse([80, 48, 120, 84], fill="black")
    if scale != 1:
        img = img.resize((200 * scale, 120 * scale), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _noise_png() -> bytes:
    import random
    rnd = random.Random(7)
    img = Image.new("L", (200, 120))
    img.putdata([rnd.randrange(256) for _ in range(200 * 120)])
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def test_near_duplicate_by_same_pilot_is_reported(client):
    first = post(client, image=_wing_png()).json()
    assert "similar_to" not in first
    res = post(client, image=_wing_png(2))
    assert res.status_code == 201  # 拒否はしない
    similar = res.json()["similar_to"]
    assert similar["flight_id"] == first["id"]
    assert similar["hamming"] <= 5


def test_unrelated_image_has_no_similar_to(client):
    post(client, image=_wing_png())
    res = post(client, image=_noise_png())
    assert res.status_code == 201
    assert "similar_to" not in res.json()


def test_similar_image_by_other_pilot_is_not_reported(client):
    post(client, name="太郎", image=_wing_png())
    res = post(client, name="花子", image=_wing_png(2))
    assert res.status_code == 201
    assert "similar_to" not in res.json()


# --- 運営用の計器盤 (GET /api/admin/stats) ---

def test_admin_stats_disabled_without_admin_token(client):
    assert client.get("/api/admin/stats").status_code == 404


def test_admin_stats_requires_the_right_token(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, admin_token="secret"))
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/stats", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/admin/stats", headers={"Authorization": "Bearer secret"}).status_code == 200


def test_admin_stats_counts_posts_judge_calls_and_cache_hits(tmp_path):
    from datetime import datetime, timezone
    judge = CountingJudge()
    client = TestClient(create_app(data_dir=tmp_path, judge=judge, rate_limit=0, admin_token="secret"))
    post(client, name="一人目")
    post(client, name="二人目")  # 同じ画像なので審査は使い回し
    body = client.get("/api/admin/stats", headers={"Authorization": "Bearer secret"}).json()
    assert body["totals"] == {"posts": 2, "judge_calls": 1, "cache_hits": 1, "cache_hit_rate": 0.5}
    today = datetime.now(timezone.utc).date().isoformat()
    assert {"date": today, "posts": 2, "judge_calls": 1, "cache_hits": 1} in body["days"]
    assert len(body["models"]) == 1 and body["models"][0]["judge_calls"] == 1
    assert body["models"][0]["model"]  # 審査の version 文字列


def test_admin_stats_days_is_clamped(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, admin_token="secret"))
    for days in (0, 100000):
        res = client.get(f"/api/admin/stats?days={days}", headers={"Authorization": "Bearer secret"})
        assert res.status_code == 200


# --- シーズン制と殿堂入り ---

def _month_ago(n: int) -> str:
    """n か月前の月の 15 日 (UTC) の created_at。"""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    index = now.year * 12 + now.month - 1 - n
    return f"{index // 12:04d}-{index % 12 + 1:02d}-15T12:00:00+00:00"


def _season_of(created_at: str) -> str:
    return created_at[:7]


@pytest.fixture
def season_setup(tmp_path):
    """先々月 3 件・先月 12 件・今月 2 件の記録を持つクライアントと、その id を返す。"""
    import sqlite3
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0, admin_token="secret"))
    ids = [post(client, name=f"P{i}", image=make_png((i * 10, 90, 160))).json()["id"] for i in range(17)]
    groups = {2: ids[:3], 1: ids[3:15], 0: ids[15:]}
    with sqlite3.connect(tmp_path / "birdman.sqlite") as db:
        for months, group in groups.items():
            for n, flight_id in enumerate(group):
                db.execute("UPDATE flights SET created_at = ?, distance_m = ? WHERE id = ?",
                           (_month_ago(months), 100.0 + n * 10 + months * 1000, flight_id))
    return client, groups


def test_hall_of_fame_closes_past_seasons_with_top_records(season_setup):
    client, groups = season_setup
    body = client.get("/api/hall-of-fame").json()
    assert [s["season"] for s in body] == [_season_of(_month_ago(1)), _season_of(_month_ago(2))]  # 今月は無い・新しい順
    last_month, two_months_ago = body
    assert len(last_month["entries"]) == 10  # 12 件のうち上位 10 件
    distances = [e["distance_m"] for e in last_month["entries"]]
    assert distances == sorted(distances, reverse=True)
    assert [e["rank"] for e in last_month["entries"]] == list(range(1, 11))
    assert last_month["entries"][0]["id"] == groups[1][-1]
    assert len(two_months_ago["entries"]) == 3


def test_hall_of_fame_is_idempotent(season_setup):
    client, _ = season_setup
    first = client.get("/api/hall-of-fame").json()
    assert client.get("/api/hall-of-fame").json() == first


def test_season_ranking_has_only_this_months_records(season_setup):
    client, groups = season_setup
    flights = client.get("/api/flights?period=season").json()
    assert sorted(f["id"] for f in flights) == sorted(groups[0])
    assert [f["rank"] for f in flights] == [1, 2]


def test_closing_seasons_keeps_all_time_ranking(season_setup):
    client, _ = season_setup
    client.get("/api/hall-of-fame")
    assert len(client.get("/api/flights?limit=100").json()) == 17


def test_admin_close_seasons(season_setup, tmp_path):
    client, _ = season_setup
    assert client.post("/api/admin/seasons/close").status_code == 401
    assert client.post("/api/admin/seasons/close", headers={"Authorization": "Bearer wrong"}).status_code == 401
    res = client.post("/api/admin/seasons/close", headers={"Authorization": "Bearer secret"})
    assert res.status_code == 200
    assert res.json() == {"closed": [_season_of(_month_ago(2)), _season_of(_month_ago(1))]}
    # 2 回目は締めるものが無い
    again = client.post("/api/admin/seasons/close", headers={"Authorization": "Bearer secret"})
    assert again.json() == {"closed": []}


def test_admin_close_seasons_is_disabled_without_token(client):
    assert client.post("/api/admin/seasons/close").status_code == 404


def test_pilot_profile_summarizes_one_pilots_flights(tmp_path):
    import sqlite3
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))
    ids = [post(client, name=n, image=make_png((i * 40, 90, 160))).json()["id"]
           for i, n in enumerate(["花子", "太郎", "花子", "花子"])]
    with sqlite3.connect(tmp_path / "birdman.sqlite") as db:
        # 投稿順と日時順をずらす (履歴は created_at の古い順)
        for id_, at in zip(ids, ["2024-03-01", "2024-01-01", "2024-01-01", "2024-02-01"]):
            db.execute("UPDATE flights SET created_at = ? WHERE id = ?", (f"{at}T00:00:00+00:00", id_))
        for id_, dist, failure in zip(ids, [50, 999, 80, 80], ["stall", "none", "stall", "spiral"]):
            db.execute("UPDATE flights SET distance_m = ?, failure = ? WHERE id = ?", (dist, failure, id_))

    body = client.get("/api/pilots/花子").json()
    assert body["pilot_name"] == "花子"
    assert body["total_flights"] == 3
    assert body["best_distance"] == 80
    assert body["best_flight_id"] == ids[2]  # 同距離なら古い方
    assert [f["id"] for f in body["history"]] == [ids[2], ids[3], ids[0]]
    assert body["failure_counts"] == {"stall": 2, "spiral": 1}
    assert body["common_failure"] == "stall"
    assert body["first_at"].startswith("2024-01-01") and body["last_at"].startswith("2024-03-01")
    assert "path" not in body["history"][0]

    other = client.get("/api/pilots/太郎").json()
    assert other["total_flights"] == 1
    assert other["failure_counts"] == {"none": 1}
    assert other["common_failure"] is None


def test_unknown_pilot_is_404(client):
    res = client.get("/api/pilots/いない人")
    assert res.status_code == 404
    assert res.json()["detail"]["error"] == "パイロットが見つかりません。"


def test_flight_detail_points_to_the_pilots_previous_flight(client):
    first = post(client, name="花子", image=make_png((10, 90, 160))).json()
    other = post(client, name="太郎", image=make_png((90, 10, 160))).json()
    second = post(client, name="花子", image=make_png((160, 90, 10))).json()

    prev = client.get(f"/api/flights/{second['id']}").json()["previous"]
    assert prev["id"] == first["id"]  # 間に挟んだ別パイロットは飛ばす
    assert prev["design_name"] == first["design_name"]
    assert prev["distance_m"] == first["distance_m"]
    assert prev["failure"] == first["failure"]
    assert prev["created_at"] == first["created_at"]
    assert prev["scores"] == first["evaluation"]["scores"]

    assert client.get(f"/api/flights/{first['id']}").json()["previous"] is None
    assert client.get(f"/api/flights/{other['id']}").json()["previous"] is None
