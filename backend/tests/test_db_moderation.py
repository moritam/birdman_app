import sqlite3

from app.db import FlightStore
from app.moderation import contains_ng_word, load_ng_words, normalize


def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE flights (
            id INTEGER PRIMARY KEY AUTOINCREMENT, pilot_name TEXT NOT NULL, design_name TEXT NOT NULL,
            aircraft_type TEXT NOT NULL, distance_m REAL NOT NULL, failure TEXT NOT NULL, wind_ms REAL NOT NULL,
            evaluation_json TEXT NOT NULL, path_json TEXT NOT NULL, image_file TEXT NOT NULL, created_at TEXT NOT NULL);
        INSERT INTO flights VALUES (1, '昔の人', '昔号', 'glider', 50, 'none', 0, '{}', '[]', 'a.png', '2026-01-01');
    """)
    conn.commit()
    conn.close()

    store = FlightStore(path)
    assert store.get(1)["pilot_name"] == "昔の人"
    store.insert(pilot_name="新", evaluation={"design_name": "新号"}, distance_m=60, failure="none",
                 wind_ms=0, path=[], image_file="b.png", image_key="k1")
    assert store.find_evaluation("k1") == {"design_name": "新号"}
    assert store.find_evaluation("none") is None
    FlightStore(path)  # 2 回目の起動でも移行で失敗しない


def test_normalize_and_ng_words(tmp_path):
    assert normalize("Ａ ｂ・C-ー") == "abc"
    f = tmp_path / "ng.txt"
    f.write_text("# コメント\n\nだめ\nＢＡＤ\n", encoding="utf-8")
    words = load_ng_words(f)
    assert words == ["だめ", "bad"]
    assert contains_ng_word("だ め だよ", words)
    assert contains_ng_word("so bad", words)
    assert not contains_ng_word("よい名前", words)
    assert load_ng_words(None) == [] and load_ng_words("") == []


def test_concurrent_reservations_never_exceed_the_daily_limit(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store = FlightStore(tmp_path / "db.sqlite")
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: store.reserve_judgement("2026-12-01", 5), range(40)))
    assert results.count(True) == 5
