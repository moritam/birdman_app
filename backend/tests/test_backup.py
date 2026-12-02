import io
import json
import tarfile

import pytest
from fastapi.testclient import TestClient

from app.backup import BackupError, create, main, restore, verify
from app.judge import FakeJudge
from app.main import create_app
from tests.test_api import make_png, post


def start(data_dir):
    return TestClient(create_app(data_dir=data_dir, judge=FakeJudge(), rate_limit=0, daily_limit=0))


def test_backup_and_restore_bring_back_exactly_the_saved_state(tmp_path):
    data = tmp_path / "data"
    client = start(data)
    kept = [post(client, name=f"p{i}", image=make_png((i, 0, 0))).json() for i in range(3)]

    manifest = create(tmp_path / "b.tar.gz", data)
    assert (manifest["flights"], manifest["uploads"]) == (3, 3)
    assert verify(tmp_path / "b.tar.gz") == manifest

    post(client, name="後から", image=make_png((9, 9, 9)))  # バックアップの後に増えた記録
    restore(tmp_path / "b.tar.gz", data)

    client = start(data)
    ranking = client.get("/api/flights").json()
    assert sorted(f["id"] for f in ranking) == sorted(f["id"] for f in kept)
    assert all(client.get(f["image_url"]).status_code == 200 for f in kept)
    assert len(list((data / "uploads").iterdir())) == 3  # 後から増えた画像も消える
    assert post(client, image=make_png((5, 5, 5))).status_code == 201  # 戻した後も書き込める


def test_restore_into_an_empty_place(tmp_path):
    post(start(tmp_path / "a"), image=make_png((1, 2, 3)))
    create(tmp_path / "b.tar.gz", tmp_path / "a")
    (tmp_path / "new").mkdir()
    restore(tmp_path / "b.tar.gz", tmp_path / "new")
    assert len(start(tmp_path / "new").get("/api/flights").json()) == 1


def tar_with(path, files):
    with tarfile.open(path, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


@pytest.mark.parametrize("name", ["../evil.txt", "/etc/passwd", "uploads/../../x.png", "uploads/a.sh", "other.txt"])
def test_unexpected_files_are_rejected_before_anything_is_written(tmp_path, name):
    data = tmp_path / "data"
    post(start(data), image=make_png((1, 2, 3)))
    create(tmp_path / "good.tar.gz", data)
    with tarfile.open(tmp_path / "good.tar.gz") as tar:
        files = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
    tar_with(tmp_path / "bad.tar.gz", files | {name: b"x"})
    before = sorted(p.name for p in (data / "uploads").iterdir())

    with pytest.raises(BackupError, match="想定外"):
        restore(tmp_path / "bad.tar.gz", data)
    assert sorted(p.name for p in (data / "uploads").iterdir()) == before
    assert not (tmp_path / "evil.txt").exists()


def test_counts_that_do_not_match_the_manifest_are_rejected(tmp_path):
    data = tmp_path / "data"
    post(start(data), image=make_png((1, 2, 3)))
    create(tmp_path / "good.tar.gz", data)
    with tarfile.open(tmp_path / "good.tar.gz") as tar:
        files = {m.name: tar.extractfile(m).read() for m in tar.getmembers()}
    files["manifest.json"] = json.dumps({"flights": 5, "uploads": 1}).encode()
    tar_with(tmp_path / "bad.tar.gz", files)
    with pytest.raises(BackupError, match="合いません"):
        verify(tmp_path / "bad.tar.gz")


def test_broken_files_are_reported(tmp_path, capsys):
    (tmp_path / "x.tar.gz").write_bytes(b"not a tar")
    assert main(["verify", str(tmp_path / "x.tar.gz")]) == 1
    assert "読めません" in capsys.readouterr().err
    assert main(["create", str(tmp_path / "o.tar.gz"), str(tmp_path / "missing")]) == 1
