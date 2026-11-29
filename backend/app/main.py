"""鳥人間コンテスト風アプリの API サーバー。

POST /api/flights          設計図を投稿して飛行 (審査 → 距離計算 → 記録)
GET  /api/flights          ランキング (距離の降順)
GET  /api/flights/{id}     飛行記録の詳細 (アニメーション用の経路・講評を含む)
GET  /uploads/{file}       投稿された設計図の画像
"""

from __future__ import annotations

import hashlib
import os
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import FlightStore
from .judge import Judge, JudgeError, default_judge
from .physics import simulate

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # Claude API の画像 1 枚あたりの上限に合わせる
MAX_NAME_LEN = 20

# 画像の先頭バイト (マジックナンバー) で種類を判定する
IMAGE_SIGNATURES = [
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"GIF87a", "image/gif", "gif"),
    (b"GIF89a", "image/gif", "gif"),
]


def detect_image(data: bytes) -> tuple[str, str] | None:
    for sig, media_type, ext in IMAGE_SIGNATURES:
        if data.startswith(sig):
            return media_type, ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


class RateLimiter:
    """IP ごとに 1 時間あたりの投稿回数を制限する (審査は API 料金がかかるため)。"""

    def __init__(self, limit: int, window_sec: int = 3600) -> None:
        self.limit = limit
        self.window = window_sec
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        if self.limit <= 0:
            return True
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


def create_app(*, data_dir: Path | None = None, judge: Judge | None = None,
               rate_limit: int | None = None) -> FastAPI:
    data_dir = data_dir or Path(os.environ.get("BIRDMAN_DATA_DIR", BASE_DIR / "data"))
    upload_dir = data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    store = FlightStore(data_dir / "birdman.sqlite")
    limiter = RateLimiter(rate_limit if rate_limit is not None
                          else int(os.environ.get("BIRDMAN_RATE_LIMIT", "10")))
    judge_instance: Judge | None = judge

    def get_judge() -> Judge:
        nonlocal judge_instance
        if judge_instance is None:
            judge_instance = default_judge()
        return judge_instance

    app = FastAPI(title="Birdman Contest API")

    @app.post("/api/flights", status_code=201)
    async def create_flight(
        request: Request,
        pilot_name: str = Form(""),
        image: UploadFile | None = File(None),
        judge: Judge = Depends(get_judge),
    ):
        pilot_name = pilot_name.strip()
        errors = {}
        if not pilot_name:
            errors["pilot_name"] = "パイロット名を入力してください。"
        elif len(pilot_name) > MAX_NAME_LEN:
            errors["pilot_name"] = f"パイロット名は {MAX_NAME_LEN} 文字以内にしてください。"

        data = await image.read(MAX_IMAGE_BYTES + 1) if image else b""
        detected = detect_image(data)
        if not data:
            errors["image"] = "設計図の画像を選んでください。"
        elif len(data) > MAX_IMAGE_BYTES:
            errors["image"] = "画像は 5MB 以下にしてください。"
        elif detected is None:
            errors["image"] = "PNG・JPEG・GIF・WebP の画像を選んでください。"
        if errors:
            raise HTTPException(status_code=422, detail={"errors": errors})

        client_ip = request.client.host if request.client else "unknown"
        if not limiter.allow(client_ip):
            raise HTTPException(status_code=429, detail={
                "error": "投稿が多すぎます。1 時間ほど待ってからもう一度お試しください。"})

        media_type, ext = detected  # type: ignore[misc]
        try:
            evaluation = judge.evaluate(data, media_type)
        except JudgeError as e:
            raise HTTPException(status_code=502, detail={"error": str(e)}) from e

        seed = int.from_bytes(hashlib.sha256(data + uuid.uuid4().bytes).digest()[:8], "big")
        result = simulate(evaluation, seed)

        image_file = f"{uuid.uuid4().hex}.{ext}"
        (upload_dir / image_file).write_bytes(data)

        flight_id = store.insert(
            pilot_name=pilot_name,
            evaluation=evaluation,
            distance_m=result.distance_m,
            failure=result.failure,
            wind_ms=result.wind_ms,
            path=result.path,
            image_file=image_file,
        )
        return store.get(flight_id)

    @app.get("/api/flights")
    def ranking(limit: int = 50):
        return store.ranking(max(1, min(limit, 200)))

    @app.get("/api/flights/{flight_id}")
    def get_flight(flight_id: int):
        flight = store.get(flight_id)
        if flight is None:
            raise HTTPException(status_code=404, detail={"error": "記録が見つかりません。"})
        return flight

    app.mount("/uploads", StaticFiles(directory=upload_dir), name="uploads")

    # 本番: ビルド済みのフロントエンドを配信する (SPA なので未知のパスは index.html)
    dist = BASE_DIR.parent / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            target = (dist / path).resolve()
            if path and target.is_file() and target.is_relative_to(dist.resolve()):
                return FileResponse(target)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
