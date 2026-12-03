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


def test_job_is_accepted_and_finishes_with_a_flight(client):
    res = post_job(client)
    assert res.status_code == 202
    body = res.json()
    assert body["status"] == "judging" and body["job_id"]
    # TestClient はバックグラウンドタスクをレスポンス後に完了させるので、すぐ done になる
    job = client.get(f"/api/flight-jobs/{body['job_id']}").json()
    assert job["status"] == "done" and job["error"] is None
    assert job["flight"]["id"] and job["flight"]["distance_m"] > 0
    assert client.get(f"/api/flights/{job['flight']['id']}").status_code == 200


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
