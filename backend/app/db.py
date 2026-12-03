"""SQLite に飛行記録を保存する。"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .phash import hamming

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

-- 運営用の計器盤のための記録。kind は 'judge' (審査を実行) か 'cache_hit' (審査結果の使い回し)
CREATE TABLE IF NOT EXISTS stats_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

-- 殿堂入り。終了したシーズン (記録の created_at の年月 'YYYY-MM') の上位記録を固定保存する
CREATE TABLE IF NOT EXISTS hall_of_fame (
    season TEXT NOT NULL,
    flight_id INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    inducted_at TEXT NOT NULL,
    PRIMARY KEY (season, flight_id)
);
"""

# 列を足すときは、既存のデータベースにもここで追加する (CREATE TABLE IF NOT EXISTS は既存の表を変えないため)
MIGRATIONS = [
    ("image_key", "ALTER TABLE flights ADD COLUMN image_key TEXT"),
    ("glyph", "ALTER TABLE flights ADD COLUMN glyph TEXT"),  # 「文字から設計」の文字 (それ以外は NULL)
    ("image_phash", "ALTER TABLE flights ADD COLUMN image_phash TEXT"),  # dHash の 16 進文字列 (近重複の検知用)
    ("parent_id", "ALTER TABLE flights ADD COLUMN parent_id INTEGER"),  # 改良元の記録 (系譜)。新規の機体は NULL
    ("mode", "ALTER TABLE flights ADD COLUMN mode TEXT NOT NULL DEFAULT 'auto'"),  # 飛ばし方: 'pedal' (自分で漕ぐ) | 'auto' (おまかせ)。既存の記録は 'auto'
]
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_flights_image_key ON flights (image_key);
CREATE INDEX IF NOT EXISTS idx_flights_created_at ON flights (created_at);
"""


def season_of(moment: datetime) -> str:
    """シーズン名 ('YYYY-MM', UTC)。"""
    return moment.astimezone(timezone.utc).strftime("%Y-%m")


def season_bounds(season: str) -> tuple[str, str]:
    """シーズンの開始 (その月 1 日 0 時) と終了 (翌月 1 日 0 時) を、created_at と比べられる ISO 形式で返す。"""
    year, month = (int(x) for x in season.split("-"))
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=timezone.utc)
    return start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")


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
               image_key: str | None = None, glyph: str | None = None, image_phash: str | None = None,
               parent_id: int | None = None, mode: str = "auto") -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT INTO flights (pilot_name, design_name, aircraft_type, distance_m,
                   failure, wind_ms, evaluation_json, path_json, image_file, created_at, image_key, glyph, image_phash, parent_id, mode)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
                    image_phash,
                    parent_id,
                    mode,
                ),
            )
            return int(cur.lastrowid)

    def record_event(self, kind: str, model: str = "") -> None:
        """計器盤用の出来事を記録する。kind は 'judge' (審査を実行) か 'cache_hit' (使い回し)。"""
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO stats_events (kind, model, created_at) VALUES (?, ?, ?)",
                (kind, model, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )

    def stats(self, days: int = 30) -> dict:
        """直近 days 日分 (今日を含む、UTC の日付) の投稿数・審査回数・使い回し回数と、モデル別の審査回数。"""
        since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).date().isoformat()
        with self._conn() as conn:
            posts = conn.execute(
                "SELECT date(created_at) AS d, COUNT(*) AS n FROM flights"
                " WHERE date(created_at) >= ? GROUP BY d", (since,)).fetchall()
            events = conn.execute(
                "SELECT date(created_at) AS d, kind, COUNT(*) AS n FROM stats_events"
                " WHERE date(created_at) >= ? GROUP BY d, kind", (since,)).fetchall()
            models = conn.execute(
                "SELECT model, COUNT(*) AS n FROM stats_events"
                " WHERE kind = 'judge' AND date(created_at) >= ? GROUP BY model ORDER BY n DESC, model",
                (since,)).fetchall()
        rows: dict[str, dict] = {}

        def row(date: str) -> dict:
            return rows.setdefault(date, {"date": date, "posts": 0, "judge_calls": 0, "cache_hits": 0})

        for r in posts:
            row(r["d"])["posts"] = r["n"]
        for r in events:
            key = {"judge": "judge_calls", "cache_hit": "cache_hits"}.get(r["kind"])
            if key:
                row(r["d"])[key] = r["n"]
        day_list = [rows[d] for d in sorted(rows)]
        totals = {k: sum(d[k] for d in day_list) for k in ("posts", "judge_calls", "cache_hits")}
        asked = totals["judge_calls"] + totals["cache_hits"]
        totals["cache_hit_rate"] = totals["cache_hits"] / asked if asked else 0.0
        return {
            "days": day_list,
            "totals": totals,
            "models": [{"model": r["model"], "judge_calls": r["n"]} for r in models],
        }

    def find_evaluation(self, image_key: str, locale: str = "ja") -> dict | None:
        """同じ画像 (と同じ審査基準・同じ言語) の過去の審査結果。無ければ None。

        言語は審査結果の JSON に locale として保存されている。locale が無い古い記録は日本語として扱う。
        """
        with self._conn() as conn:
            row = conn.execute(
                """SELECT evaluation_json FROM flights WHERE image_key = ?
                   AND COALESCE(json_extract(evaluation_json, '$.locale'), 'ja') = ?
                   ORDER BY id DESC LIMIT 1""",
                (image_key, locale),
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

    def nearest_similar(self, pilot_name: str, phash: int, exclude_id: int) -> dict | None:
        """同じパイロットの記録のうち、見た目が最も近いもの。無ければ None。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, image_phash FROM flights"
                " WHERE pilot_name = ? AND image_phash IS NOT NULL AND id != ?",
                (pilot_name, exclude_id),
            ).fetchall()
        best = None
        for row in rows:
            distance = hamming(phash, int(row["image_phash"], 16))
            if best is None or distance < best["hamming"]:
                best = {"flight_id": row["id"], "hamming": distance}
        return best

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
            previous = self._previous_summary(conn, row)
            parent = None
            if row["parent_id"] is not None:
                parent_row = conn.execute(
                    "SELECT * FROM flights WHERE id = ?", (row["parent_id"],)).fetchone()
                parent = self._flight_summary(parent_row) if parent_row else None
            child_rows = conn.execute(
                "SELECT * FROM flights WHERE parent_id = ? ORDER BY id ASC", (flight_id,)).fetchall()
            children = [self._flight_summary(r) for r in child_rows]
        return self._to_dict(row, detail=True) | {
            "rank": rank, "total": total, "previous": previous, "parent": parent, "children": children}

    @staticmethod
    def _flight_summary(row) -> dict:
        """関連する記録 (前回・改良元・改良版) の要約。差分の表示に使う。"""
        return {
            "id": row["id"],
            "design_name": row["design_name"],
            "distance_m": row["distance_m"],
            "failure": row["failure"],
            "created_at": row["created_at"],
            "scores": json.loads(row["evaluation_json"]).get("scores", {}),
        }

    @staticmethod
    def _previous_summary(conn, row) -> dict | None:
        """同じパイロットの、この記録より前 (id が小さい) で最も新しい記録の要約。無ければ None。"""
        prev = conn.execute(
            "SELECT * FROM flights WHERE pilot_name = ? AND id < ? ORDER BY id DESC LIMIT 1",
            (row["pilot_name"], row["id"]),
        ).fetchone()
        if prev is None:
            return None
        return FlightStore._flight_summary(prev)

    def pilot_profile(self, name: str) -> dict | None:
        """パイロット個人ページ用のまとめ。記録が無ければ None。"""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM flights WHERE pilot_name = ? ORDER BY created_at ASC, id ASC", (name,)
            ).fetchall()
        if not rows:
            return None
        history = [self._to_dict(row, detail=False) for row in rows]
        # 距離最大。同距離なら古い方 (history は古い順なので、厳密に大きいときだけ入れ替える)
        best = history[0]
        for f in history[1:]:
            if f["distance_m"] > best["distance_m"]:
                best = f
        failure_counts: dict[str, int] = {}
        for f in history:
            failure_counts[f["failure"]] = failure_counts.get(f["failure"], 0) + 1
        failures = {k: v for k, v in failure_counts.items() if k != "none"}
        return {
            "pilot_name": name,
            "total_flights": len(history),
            "best_distance": best["distance_m"],
            "best_flight_id": best["id"],
            "first_at": history[0]["created_at"],
            "last_at": history[-1]["created_at"],
            "history": history,
            "failure_counts": failure_counts,
            "common_failure": max(failures, key=failures.get) if failures else None,
            "lineages": self._lineages(rows),
        }

    @staticmethod
    def _lineages(rows) -> list[dict]:
        """改良の系譜。parent_id のつながりを木にし、改良版のある根 (初代) だけを古い順に返す。

        各ノードは _flight_summary に children (同じ形の配列) を足したもの。枝分かれもありうる。
        親が同じパイロットの記録に無いもの (削除された等) は根として扱う。
        """
        nodes = {}
        for row in rows:
            node = FlightStore._flight_summary(row)
            node["children"] = []
            nodes[row["id"]] = node
        roots = []
        for row in rows:
            node = nodes[row["id"]]
            parent = nodes.get(row["parent_id"])
            if parent is None:
                roots.append(node)
            else:
                parent["children"].append(node)
        return [root for root in roots if root["children"]]

    def close_season(self, season: str, top_n: int = 10) -> list[dict]:
        """そのシーズンの上位 top_n 件を殿堂入りにする (すでに入っている記録はそのまま)。入った記録を返す。"""
        since, until = season_bounds(season)
        top = self.ranking(top_n, since=since, until=until)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._conn() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO hall_of_fame (season, flight_id, rank, inducted_at) VALUES (?, ?, ?, ?)",
                [(season, f["id"], f["rank"], now) for f in top],
            )
        return top

    def close_elapsed_seasons(self) -> list[str]:
        """今月より前で、まだ殿堂入りが 1 件も無いシーズンをすべて締める。締めたシーズンを古い順に返す。"""
        current = season_of(datetime.now(timezone.utc))
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT DISTINCT substr(created_at, 1, 7) AS season FROM flights"
                " WHERE substr(created_at, 1, 7) < ?"
                " AND substr(created_at, 1, 7) NOT IN (SELECT season FROM hall_of_fame)"
                " ORDER BY season", (current,)).fetchall()
        seasons = [r["season"] for r in rows]
        for season in seasons:
            self.close_season(season)
        return seasons

    def hall_of_fame(self) -> list[dict]:
        """殿堂入りの記録をシーズンの新しい順に返す。entries は順位順。削除された記録は含めない。"""
        with self._conn() as conn:
            rows = conn.execute(
                """SELECT f.*, h.season AS season, h.rank AS hof_rank
                   FROM hall_of_fame h JOIN flights f ON f.id = h.flight_id
                   ORDER BY h.season DESC, h.rank ASC, f.id ASC""").fetchall()
        seasons: list[dict] = []
        for row in rows:
            if not seasons or seasons[-1]["season"] != row["season"]:
                seasons.append({"season": row["season"], "entries": []})
            seasons[-1]["entries"].append(self._to_dict(row, detail=False) | {"rank": row["hof_rank"]})
        return seasons

    def ranking(self, limit: int, *, since: str | None = None, until: str | None = None, aircraft_type: str | None = None,
                pilot: str | None = None, glyph_only: bool = False, mode: str | None = None) -> list[dict]:
        """距離の順位表。since (ISO 形式の日時) 以降・until より前・機体の種類・「文字から設計」・飛ばし方で絞った中で順位を付ける。

        pilot を指定すると、その順位のまま、そのパイロットの記録だけを返す。
        """
        where, params = [], []
        if since:
            where.append("created_at >= ?")
            params.append(since)
        if until:
            where.append("created_at < ?")
            params.append(until)
        if aircraft_type:
            where.append("aircraft_type = ?")
            params.append(aircraft_type)
        if glyph_only:
            where.append("glyph IS NOT NULL")
        if mode:
            where.append("mode = ?")
            params.append(mode)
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
            "parent_id": row["parent_id"],
            "mode": row["mode"],
        }
        if detail:
            data["wind_ms"] = row["wind_ms"]
            data["evaluation"] = json.loads(row["evaluation_json"])
            data["path"] = json.loads(row["path_json"])
        return data
