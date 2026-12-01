"""SQLite に飛行記録を保存する。"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS flights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pilot_name TEXT NOT NULL,
    design_name TEXT NOT NULL,
    aircraft_type TEXT NOT NULL,
    distance_m REAL NOT NULL,
    failure TEXT NOT NULL,
    wind_ms REAL NOT NULL,
    evaluation_json TEXT NOT NULL,
    path_json TEXT NOT NULL,
    image_file TEXT NOT NULL,
    created_at TEXT NOT NULL,
    image_key TEXT
);
CREATE INDEX IF NOT EXISTS idx_flights_distance ON flights (distance_m DESC);
CREATE TABLE IF NOT EXISTS judge_usage (
    day TEXT PRIMARY KEY,
    count INTEGER NOT NULL
);
"""

# 列を足すときは、既存のデータベースにもここで追加する (CREATE TABLE IF NOT EXISTS は既存の表を変えないため)
MIGRATIONS = [
    ("image_key", "ALTER TABLE flights ADD COLUMN image_key TEXT"),
    ("glyph", "ALTER TABLE flights ADD COLUMN glyph TEXT"),  # 「文字から設計」の文字 (それ以外は NULL)
]
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_flights_image_key ON flights (image_key);
CREATE INDEX IF NOT EXISTS idx_flights_created_at ON flights (created_at);
"""


class FlightStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(flights)")}
            for column, sql in MIGRATIONS:
                if column not in columns:
                    conn.execute(sql)
            conn.executescript(INDEXES)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def insert(self, *, pilot_name: str, evaluation: dict, distance_m: float,
               failure: str, wind_ms: float, path: list[dict], image_file: str,
               image_key: str | None = None, glyph: str | None = None) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT INTO flights (pilot_name, design_name, aircraft_type, distance_m,
                   failure, wind_ms, evaluation_json, path_json, image_file, created_at, image_key, glyph)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pilot_name,
                    evaluation.get("design_name", "")[:30] or "名無し号",
                    evaluation.get("aircraft_type", "other"),
                    distance_m,
                    failure,
                    wind_ms,
                    json.dumps(evaluation, ensure_ascii=False),
                    json.dumps(path),
                    image_file,
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    image_key,
                    glyph,
                ),
            )
            return int(cur.lastrowid)

    def find_evaluation(self, image_key: str) -> dict | None:
        """同じ画像 (と同じ審査基準) の過去の審査結果。無ければ None。"""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT evaluation_json FROM flights WHERE image_key = ? ORDER BY id DESC LIMIT 1",
                (image_key,),
            ).fetchone()
        return json.loads(row["evaluation_json"]) if row else None

    def reserve_judgement(self, day: str, limit: int) -> bool:
        """その日の審査を 1 件ぶん数える。すでに limit 件なら数えずに False。

        1 つの SQL で確認と加算をするので、同時に投稿されても上限を超えない。
        """
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT INTO judge_usage (day, count) VALUES (?, 1)
                   ON CONFLICT (day) DO UPDATE SET count = count + 1 WHERE count < ?""",
                (day, limit),
            )
            return cur.rowcount == 1

    def delete(self, flight_id: int) -> str | None:
        """記録を消し、その画像ファイル名を返す。記録が無ければ None。"""
        with self._conn() as conn:
            row = conn.execute("SELECT image_file FROM flights WHERE id = ?", (flight_id,)).fetchone()
            if row is None:
                return None
            conn.execute("DELETE FROM flights WHERE id = ?", (flight_id,))
        return row["image_file"]

    def get(self, flight_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM flights WHERE id = ?", (flight_id,)).fetchone()
            if row is None:
                return None
            rank = conn.execute(
                "SELECT COUNT(*) FROM flights WHERE distance_m > ?", (row["distance_m"],)
            ).fetchone()[0] + 1
            total = conn.execute("SELECT COUNT(*) FROM flights").fetchone()[0]
        return self._to_dict(row, detail=True) | {"rank": rank, "total": total}

    def ranking(self, limit: int, *, since: str | None = None, aircraft_type: str | None = None,
                pilot: str | None = None, glyph_only: bool = False) -> list[dict]:
        """距離の順位表。since (ISO 形式の日時) 以降・機体の種類・「文字から設計」で絞った中で順位を付ける。

        pilot を指定すると、その順位のまま、そのパイロットの記録だけを返す。
        """
        where, params = [], []
        if since:
            where.append("created_at >= ?")
            params.append(since)
        if aircraft_type:
            where.append("aircraft_type = ?")
            params.append(aircraft_type)
        if glyph_only:
            where.append("glyph IS NOT NULL")
        sql = f"""SELECT * FROM (
                      SELECT *, RANK() OVER (ORDER BY distance_m DESC) AS rank
                      FROM flights {"WHERE " + " AND ".join(where) if where else ""}
                  ) {"WHERE pilot_name = ?" if pilot else ""}
                  ORDER BY distance_m DESC, id ASC LIMIT ?"""
        params += [pilot] if pilot else []
        with self._conn() as conn:
            rows = conn.execute(sql, [*params, limit]).fetchall()
        # 同じ距離なら同順位 (RANK() がそうなる)
        return [self._to_dict(row, detail=False) | {"rank": row["rank"]} for row in rows]

    @staticmethod
    def _to_dict(row: sqlite3.Row, *, detail: bool) -> dict:
        data = {
            "id": row["id"],
            "pilot_name": row["pilot_name"],
            "design_name": row["design_name"],
            "aircraft_type": row["aircraft_type"],
            "distance_m": row["distance_m"],
            "failure": row["failure"],
            "image_url": f"/uploads/{row['image_file']}",
            "created_at": row["created_at"],
            "glyph": row["glyph"],
        }
        if detail:
            data["wind_ms"] = row["wind_ms"]
            data["evaluation"] = json.loads(row["evaluation_json"])
            data["path"] = json.loads(row["path_json"])
        return data
