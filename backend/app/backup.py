"""記録 (SQLite) と投稿画像を 1 つのファイルにまとめる・戻す。

scripts/backup.sh と scripts/restore.sh が、公開中のマシンの中でこれを実行する。

    python -m app.backup create <出力先.tar.gz> [データの場所]
    python -m app.backup verify <バックアップ.tar.gz>
    python -m app.backup restore <バックアップ.tar.gz> [データの場所]

データの場所を省くと BIRDMAN_DATA_DIR (無ければ backend/data)。
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

DB_NAME = "birdman.sqlite"
MANIFEST = "manifest.json"
# 投稿画像のファイル名 (main.py が uuid4().hex + 拡張子で付ける)
UPLOAD_NAME = re.compile(r"uploads/[0-9a-f]{32}\.(png|jpg|gif|webp)")


class BackupError(Exception):
    pass


def default_data_dir() -> Path:
    return Path(os.environ.get("BIRDMAN_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(datetime.now(timezone.utc).timestamp())
    tar.addfile(info, io.BytesIO(data))


def _count_flights(db_path: Path) -> int:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise BackupError("データベースが壊れています。")
        return conn.execute("SELECT COUNT(*) FROM flights").fetchone()[0]
    except sqlite3.DatabaseError as e:
        raise BackupError(f"データベースを読めません: {e}") from e
    finally:
        conn.close()


def create(out: Path, data_dir: Path) -> dict:
    """データベースは、書き込み中でも一貫した状態のコピーを取る (sqlite3 の backup)。"""
    db_path = data_dir / DB_NAME
    if not db_path.is_file():
        raise BackupError(f"{db_path} がありません。")
    uploads = sorted(p for p in (data_dir / "uploads").glob("*") if UPLOAD_NAME.fullmatch(f"uploads/{p.name}"))
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / DB_NAME
        src, dst = sqlite3.connect(db_path), sqlite3.connect(snapshot)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "flights": _count_flights(snapshot),
            "uploads": len(uploads),
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(out, "w:gz") as tar:
            _add_bytes(tar, MANIFEST, json.dumps(manifest, ensure_ascii=False).encode())
            tar.add(snapshot, DB_NAME)
            for p in uploads:
                tar.add(p, f"uploads/{p.name}")
    return manifest


def _members(tar: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    """中身を確かめる。決まった名前の普通のファイルだけを許す (パスの細工やリンクで外に書かせない)。"""
    members = {}
    for m in tar.getmembers():
        if not m.isfile() or not (m.name in (MANIFEST, DB_NAME) or UPLOAD_NAME.fullmatch(m.name)):
            raise BackupError(f"バックアップに想定外のものが入っています: {m.name!r}")
        if m.name in members:
            raise BackupError(f"同じ名前が 2 回入っています: {m.name!r}")
        members[m.name] = m
    if DB_NAME not in members or MANIFEST not in members:
        raise BackupError("バックアップにデータベースか目録がありません。")
    return members


def verify(archive: Path) -> dict:
    """中身が正しく、目録どおりの件数があるかを確かめ、目録を返す。"""
    try:
        with tarfile.open(archive, "r:gz") as tar, tempfile.TemporaryDirectory() as tmp:
            members = _members(tar)
            manifest = json.loads(tar.extractfile(members[MANIFEST]).read())
            db = Path(tmp) / DB_NAME
            with tar.extractfile(members[DB_NAME]) as f, open(db, "wb") as out:
                shutil.copyfileobj(f, out)
            flights = _count_flights(db)
            uploads = sum(1 for name in members if name.startswith("uploads/"))
    except (tarfile.TarError, OSError, ValueError) as e:
        raise BackupError(f"バックアップを読めません: {e}") from e
    if (flights, uploads) != (manifest.get("flights"), manifest.get("uploads")):
        raise BackupError(f"件数が目録と合いません (記録 {flights}・画像 {uploads}、目録 {manifest})。")
    return manifest


def restore(archive: Path, data_dir: Path) -> dict:
    """データの場所を、バックアップの時点とまったく同じ中身にする (後から増えた記録と画像は消える)。"""
    manifest = verify(archive)
    upload_dir = data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    owner = data_dir.stat()
    with tarfile.open(archive, "r:gz") as tar:
        members = _members(tar)
        names = {name.removeprefix("uploads/") for name in members if name.startswith("uploads/")}
        written = []
        for name in sorted(names):
            with tar.extractfile(members[f"uploads/{name}"]) as f, open(upload_dir / name, "wb") as out:
                shutil.copyfileobj(f, out)
            written.append(upload_dir / name)
        # 動いているアプリはリクエストごとに開き直すので、置き換えた瞬間から新しい中身を読む
        incoming = data_dir / f"{DB_NAME}.restoring"
        with tar.extractfile(members[DB_NAME]) as f, open(incoming, "wb") as out:
            shutil.copyfileobj(f, out)
        written.append(incoming)
    if os.geteuid() == 0:  # root で戻したときも、アプリ (データの場所の持ち主) が書けるようにする
        for p in written:
            os.chown(p, owner.st_uid, owner.st_gid)
    os.replace(incoming, data_dir / DB_NAME)
    for p in upload_dir.iterdir():
        if p.name not in names:
            p.unlink()
    return manifest


def main(argv: list[str]) -> int:
    commands = {
        "create": lambda a: create(Path(a[0]), Path(a[1]) if len(a) > 1 else default_data_dir()),
        "verify": lambda a: verify(Path(a[0])),
        "restore": lambda a: restore(Path(a[0]), Path(a[1]) if len(a) > 1 else default_data_dir()),
    }
    if len(argv) < 2 or argv[0] not in commands:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(json.dumps(commands[argv[0]](argv[1:]), ensure_ascii=False))
    except BackupError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
