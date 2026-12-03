"""改良ループの系譜化 (parent_id) のテスト。"""

import pytest
from fastapi.testclient import TestClient

from app.judge import FakeJudge
from app.main import create_app
from test_api import PNG, make_png


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(data_dir=tmp_path, judge=FakeJudge(), rate_limit=0))


def post(client, name="テスト太郎", image=PNG, parent_id=None):
    data = {"pilot_name": name} | ({"parent_id": parent_id} if parent_id is not None else {})
    return client.post("/api/flights", data=data,
                       files={"image": ("plane.png", image, "image/png")})


def post_job(client, name="テスト太郎", image=PNG, parent_id=None):
    data = {"pilot_name": name} | ({"parent_id": parent_id} if parent_id is not None else {})
    return client.post("/api/flight-jobs", data=data,
                       files={"image": ("plane.png", image, "image/png")})


def test_parent_is_recorded_and_linked_both_ways(client):
    first = post(client).json()
    second = post(client, image=make_png((1, 2, 3)), parent_id=first["id"]).json()

    assert second["parent_id"] == first["id"]
    assert second["parent"]["id"] == first["id"]
    assert second["parent"]["design_name"] == first["design_name"]
    assert second["parent"]["scores"]  # 差分表示のために親の採点も含む
    # 親は必ず自分より前の記録 (id が小さい) なので、系譜は循環しない
    assert second["parent_id"] < second["id"]

    parent_detail = client.get(f"/api/flights/{first['id']}").json()
    assert parent_detail["parent"] is None and parent_detail["parent_id"] is None
    assert [c["id"] for c in parent_detail["children"]] == [second["id"]]


def test_unknown_parent_is_400(client):
    res = post(client, parent_id=9999)
    assert res.status_code == 400
    assert client.get("/api/flights").json() == []


def test_parent_of_another_pilot_is_400(client):
    others = post(client, name="他人").json()
    res = post(client, name="テスト太郎", parent_id=others["id"])
    assert res.status_code == 400
    # 自分の記録はまだ無いので、ランキングには他人の 1 件だけ
    assert [f["pilot_name"] for f in client.get("/api/flights").json()] == ["他人"]


def test_job_with_parent_records_lineage(client):
    first = post(client).json()
    res = post_job(client, image=make_png((9, 9, 9)), parent_id=first["id"])
    assert res.status_code == 202
    job_id = res.json()["job_id"]
    job = client.get(f"/api/flight-jobs/{job_id}").json()
    assert job["status"] == "ready"  # 審査が終わり、飛行待ち
    done = client.post(f"/api/flight-jobs/{job_id}/complete", json={"mode": "auto"})
    assert done.status_code == 200
    assert done.json()["parent_id"] == first["id"]


def test_job_with_bad_parent_is_400_synchronously(client):
    res = post_job(client, parent_id=9999)
    assert res.status_code == 400
    assert client.get("/api/flights").json() == []


def test_pilot_profile_includes_lineage_chain(client):
    v1 = post(client, image=make_png((10, 0, 0))).json()
    v2 = post(client, image=make_png((20, 0, 0)), parent_id=v1["id"]).json()
    v3 = post(client, image=make_png((30, 0, 0)), parent_id=v2["id"]).json()
    post(client, image=make_png((40, 0, 0)))  # 系譜に属さない単独の記録

    profile = client.get("/api/pilots/テスト太郎").json()
    assert len(profile["lineages"]) == 1
    root = profile["lineages"][0]
    assert root["id"] == v1["id"] and root["scores"]
    assert [c["id"] for c in root["children"]] == [v2["id"]]
    assert [c["id"] for c in root["children"][0]["children"]] == [v3["id"]]


def test_pilot_profile_lineage_can_branch(client):
    v1 = post(client, image=make_png((10, 0, 0))).json()
    a = post(client, image=make_png((20, 0, 0)), parent_id=v1["id"]).json()
    b = post(client, image=make_png((30, 0, 0)), parent_id=v1["id"]).json()

    profile = client.get("/api/pilots/テスト太郎").json()
    root = profile["lineages"][0]
    assert [c["id"] for c in root["children"]] == [a["id"], b["id"]]


def test_pilot_without_lineage_has_empty_lineages(client):
    post(client)
    profile = client.get("/api/pilots/テスト太郎").json()
    assert profile["lineages"] == []
