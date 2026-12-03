"""非同期の審査ジョブ (POST /api/flight-jobs と GET /api/flight-jobs/{id}) のテスト。"""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.judge import FakeJudge
from app.main import create_app
from test_api import PNG, FailingJudge, make_png


def post_job(client, name="テスト太郎", image=PNG, filename="plane.png"):
    return client.post("/api/flight-jobs", data={"pilot_name": name},
                       files={"image": (filename, image, "image/png")})


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))


def ready_job(client, **kwargs):
    """投稿して審査完了 (ready) になったジョブを返す。"""
    job_id = post_job(client, **kwargs).json()["job_id"]
    job = client.get(f"/api/flight-jobs/{job_id}").json()
    assert job["status"] == "ready"
    return job_id, job


def test_job_is_accepted_and_waits_for_flight_after_judging(client):
    res = post_job(client)
    assert res.status_code == 202
    body = res.json()
    assert body["status"] == "judging" and body["job_id"]
    # TestClient はバックグラウンドタスクをレスポンス後に完了させるので、すぐ審査が終わる。
    # 記録はまだ作られず、飛行待ち (ready) になる
    job = client.get(f"/api/flight-jobs/{body['job_id']}").json()
    assert job["status"] == "ready" and job["error"] is None and job["flight"] is None
    assert job["pending"]["evaluation"]["scores"]  # 飛行画面に必要な機体情報が入っている
    assert job["pending"]["image_url"].startswith("/uploads/")
    assert client.get("/api/flights").json() == []


def test_complete_with_auto_records_an_auto_flight(client):
    job_id, _ = ready_job(client)
    res = client.post(f"/api/flight-jobs/{job_id}/complete", json={"mode": "auto"})
    assert res.status_code == 200
    flight = res.json()
    assert flight["id"] and flight["distance_m"] > 0 and flight["mode"] == "auto"
    job = client.get(f"/api/flight-jobs/{job_id}").json()
    assert job["status"] == "done" and job["flight"]["id"] == flight["id"] and job["pending"] is None
    assert client.get(f"/api/flights/{flight['id']}").status_code == 200


def pedal_taps(step=0.22, seconds=30):
    taps, t = [], step
    while t <= seconds:
        taps.append(round(t * 1e6) / 1e6)
        t += step
    return taps


def test_complete_with_pedal_records_the_server_recalculated_distance(client):
    job_id, job = ready_job(client)
    scores = job["pending"]["evaluation"]["scores"]
    from app.pedal import simulate_taps
    expected = round(simulate_taps(scores, pedal_taps())["distance"], 2)
    res = client.post(f"/api/flight-jobs/{job_id}/complete",
                      json={"mode": "pedal", "taps": pedal_taps(), "distance": expected})
    assert res.status_code == 200
    flight = res.json()
    assert flight["mode"] == "pedal" and flight["failure"] == "none" and flight["wind_ms"] == 0
    assert flight["distance_m"] == expected
    # 記録ページのアニメーション用に、実際に飛んだ経路が入っている
    assert flight["path"][0] == {"x": 0.0, "y": 10.0} and flight["path"][-1]["y"] == 0.0


def test_pedal_ignores_a_bogus_claimed_distance(client):
    """主張距離が再計算と大きくずれても、記録はサーバーの再計算値を採用する。"""
    job_id, job = ready_job(client)
    scores = job["pending"]["evaluation"]["scores"]
    from app.pedal import simulate_taps
    expected = round(simulate_taps(scores, pedal_taps())["distance"], 2)
    res = client.post(f"/api/flight-jobs/{job_id}/complete",
                      json={"mode": "pedal", "taps": pedal_taps(), "distance": 99999.0})
    assert res.status_code == 200
    assert res.json()["distance_m"] == expected


@pytest.mark.parametrize("taps", [
    "not-a-list",
    [0.5, 0.2],                    # 時刻が逆行している
    [-1.0],                        # 負の時刻
    [601.0],                       # 上限を超える時刻
    ["1.0"],                       # 数値でない
    [True],                        # 真偽値は数値として扱わない
    [0.1] * (main.MAX_TAPS + 1),   # 件数の上限を超える
])
def test_pedal_rejects_invalid_tap_logs(client, taps):
    job_id, _ = ready_job(client)
    res = client.post(f"/api/flight-jobs/{job_id}/complete", json={"mode": "pedal", "taps": taps})
    assert res.status_code == 422
    assert client.get("/api/flights").json() == []
    # 拒否されてもジョブは飛行待ちのまま (飛び直せる)
    assert client.get(f"/api/flight-jobs/{job_id}").json()["status"] == "ready"


def test_complete_twice_is_a_conflict(client):
    job_id, _ = ready_job(client)
    assert client.post(f"/api/flight-jobs/{job_id}/complete", json={"mode": "auto"}).status_code == 200
    res = client.post(f"/api/flight-jobs/{job_id}/complete", json={"mode": "auto"})
    assert res.status_code == 409
    assert len(client.get("/api/flights").json()) == 1


def test_ranking_filters_by_mode(client):
    auto_id, _ = ready_job(client)
    client.post(f"/api/flight-jobs/{auto_id}/complete", json={"mode": "auto"})
    pedal_id, _ = ready_job(client, image=make_png((200, 30, 30)))
    client.post(f"/api/flight-jobs/{pedal_id}/complete", json={"mode": "pedal", "taps": pedal_taps()})

    all_flights = client.get("/api/flights").json()
    assert {f["mode"] for f in all_flights} == {"auto", "pedal"}
    pedal_only = client.get("/api/flights?mode=pedal").json()
    assert len(pedal_only) == 1 and pedal_only[0]["mode"] == "pedal"
    auto_only = client.get("/api/flights?mode=auto").json()
    assert len(auto_only) == 1 and auto_only[0]["mode"] == "auto"
    assert client.get("/api/flights?mode=warp").status_code == 422


def test_sync_post_records_an_auto_flight(client):
    res = client.post("/api/flights", data={"pilot_name": "同期太郎"},
                      files={"image": ("plane.png", PNG, "image/png")})
    assert res.status_code == 201
    assert res.json()["mode"] == "auto"


def test_complete_unknown_job_is_404(client):
    assert client.post("/api/flight-jobs/nope/complete", json={"mode": "auto"}).status_code == 404


def test_complete_requires_a_valid_mode(client):
    job_id, _ = ready_job(client)
    assert client.post(f"/api/flight-jobs/{job_id}/complete", json={}).status_code == 422
    assert client.post(f"/api/flight-jobs/{job_id}/complete", json={"mode": "warp"}).status_code == 422


@pytest.mark.parametrize("name,image", [("", PNG), ("テスト太郎", b"not an image")])
def test_validation_errors_are_returned_synchronously(client, name, image):
    res = post_job(client, name=name, image=image)
    assert res.status_code == 422
    assert "errors" in res.json()["detail"]
    assert client.get("/api/flights").json() == []


def test_judge_error_becomes_job_error(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FailingJudge(), rate_limit=0))
    job_id = post_job(client).json()["job_id"]
    job = client.get(f"/api/flight-jobs/{job_id}").json()
    assert job["status"] == "error" and job["flight"] is None
    assert job["error"] == "この画像は審査を断られました。"
    assert client.get("/api/flights").json() == []


def test_inappropriate_image_becomes_job_error(tmp_path):
    class Inappropriate(FakeJudge):
        def evaluate(self, image, media_type, locale="ja"):
            return super().evaluate(image, media_type, locale) | {"is_appropriate": False}

    client = TestClient(create_app(data_dir=tmp_path, judge=Inappropriate(), rate_limit=0))
    job = client.get(f"/api/flight-jobs/{post_job(client).json()['job_id']}").json()
    assert job["status"] == "error"
    assert "投稿できません" in job["error"]
    assert client.get("/api/flights").json() == []


def test_unknown_job_is_404(client):
    assert client.get("/api/flight-jobs/nope").status_code == 404


def test_rate_limit_applies_to_job_creation(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=1))
    assert post_job(client).status_code == 202
    assert post_job(client, image=make_png((1, 2, 3))).status_code == 429


def test_old_jobs_are_dropped_beyond_the_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "MAX_JOBS", 2)
    client = TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))
    ids = [post_job(client, image=make_png((i * 50, 9, 9))).json()["job_id"] for i in range(3)]
    assert client.get(f"/api/flight-jobs/{ids[0]}").status_code == 404
    assert client.get(f"/api/flight-jobs/{ids[2]}").status_code == 200
