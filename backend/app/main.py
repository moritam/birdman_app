"""鳥人間コンテスト風アプリの API サーバー。

POST   /api/flights          設計図を投稿して飛行 (審査 → 距離計算 → 記録、おまかせモード)。parent_id で改良元の記録を、locale で審査コメントの言語 (ja|en) を指定できる
POST   /api/flight-jobs      非同期の投稿 (すぐ job_id を返し、裏で審査する)
GET    /api/flight-jobs/{job_id}  審査の状態 (judging|ready|done|error) と結果の取得 (ポーリング用)。ready は審査完了・飛行待ちで、pending に機体情報が入る
POST   /api/flight-jobs/{job_id}/complete  飛行の記録。{mode: 'pedal', taps: [秒...], distance: 主張距離} か {mode: 'auto'} を送る。pedal はタップログをサーバーで再計算して距離を確定する
GET    /api/flights          ランキング (距離の降順。period=week|month|season・type・pilot・glyph で絞り込める)
GET    /api/flights/{id}     飛行記録の詳細 (アニメーション用の経路・講評を含む)
GET    /api/flights/{id}/card.png  シェア用のカード画像 (SNS のプレビューに使う)
GET    /api/flights/{id}/versus-card.png?opponent={id}  対決 (ゴースト飛行) のシェア用カード画像
DELETE /api/flights/{id}     記録の削除 (運営者用。BIRDMAN_ADMIN_TOKEN が必要)
GET    /api/hall-of-fame     殿堂入り (終わったシーズンの上位 10 件。呼ぶと過去のシーズンを自動で締める)
POST   /api/admin/seasons/close  終わったシーズンを今すぐ締める (運営者用)
GET    /api/admin/stats      運営用の計器盤の数字 (日ごとの投稿・審査・キャッシュ命中。同じトークンが必要)
GET    /api/health           死活監視用
GET    /uploads/{file}       投稿された設計図の画像
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ogp
from .card import render_card, render_versus_card
from .db import FlightStore, season_bounds, season_of
from .glyph import is_single_glyph
from .images import CleanImage, InvalidImage, sanitize
from .judge import JUDGE_VERSION, Judge, JudgeError, default_judge
from .moderation import contains_ng_word, load_ng_words
from .pedal import path_of as pedal_path_of
from .pedal import simulate_taps
from .phash import NEAR_DUPLICATE_MAX_HAMMING, dhash
from .physics import simulate

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger(__name__)

# スマホ写真がそのまま投稿できる大きさ。Claude に送る前に images.sanitize で縮小する
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_NAME_LEN = 20
# 画面のある URL (frontend/src/router.js と合わせる)。ほかは 404 で返す
SPA_PAGES = {"", "design", "ranking", "admin", "proto/pedal"}
# メモリに残す審査ジョブの上限 (超えたら古いものから消す)
MAX_JOBS = 200
# 連打モードのタップログの上限。最長でも数分の飛行で、毎秒 8 回が物理上の上限なので十分すぎる数
MAX_TAPS = 4000
MAX_TAP_TIME_SEC = 600.0  # タップ時刻 (飛行開始からの秒) の上限
FLIGHT_PAGE = re.compile(r"flights/(\d+)/?")
PILOT_PAGE = re.compile(r"pilots/[^/]+/?")
JOB_PAGE = re.compile(r"jobs/[^/]+/?")
# ランキングの期間 (直近の日数)
PERIOD_DAYS = {"week": 7, "month": 30}
# 1 日の審査件数は日本時間の 0 時で区切る (サーバーの時計は UTC のことが多いので、明示する)
JST = timezone(timedelta(hours=9))


class CachedStaticFiles(StaticFiles):
    """返すファイルに Cache-Control を付ける。"""

    def __init__(self, *, cache_control: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.cache_control = cache_control

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = self.cache_control
        return response


def judge_day() -> str:
    return datetime.now(JST).date().isoformat()


# 審査コメントの言語。対応していない値や未指定は日本語にする (後方互換)
LOCALES = ("ja", "en")


def normalize_locale(value: str | None) -> str:
    return value if value in LOCALES else "ja"


class SubmissionError(Exception):
    """投稿の処理 (審査・記録) の失敗。detail は HTTP 応答の detail と同じ形。"""

    def __init__(self, status_code: int, detail: dict) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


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


def image_key(clean: CleanImage, judge_version: str = JUDGE_VERSION) -> str:
    """同じ画像・同じ審査 (基準とモデル) なら同じになるキー。審査結果の使い回しと、飛行の乱数の種に使う。"""
    return hashlib.sha256(judge_version.encode() + b"\0" + clean.data).hexdigest()


def create_app(*, data_dir: Path | None = None, judge: Judge | None = None,
               rate_limit: int | None = None, daily_limit: int | None = None, ng_words: list[str] | None = None,
               admin_token: str | None = None, public_url: str | None = None,
               dist_dir: Path | None = None, client_ip_header: str | None = None) -> FastAPI:
    data_dir = data_dir or Path(os.environ.get("BIRDMAN_DATA_DIR", BASE_DIR / "data"))
    upload_dir = data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    store = FlightStore(data_dir / "birdman.sqlite")
    limiter = RateLimiter(rate_limit if rate_limit is not None
                          else int(os.environ.get("BIRDMAN_RATE_LIMIT", "10")))
    daily_limit = daily_limit if daily_limit is not None else int(os.environ.get("BIRDMAN_DAILY_LIMIT", "100"))
    ng = ng_words if ng_words is not None else load_ng_words(os.environ.get("BIRDMAN_NG_WORDS_FILE"))
    admin_token = admin_token if admin_token is not None else os.environ.get("BIRDMAN_ADMIN_TOKEN", "")
    public_url = (public_url if public_url is not None else os.environ.get("BIRDMAN_PUBLIC_URL", "")).rstrip("/")
    # 接続元 IP を、プロキシが付けるこのヘッダーから読む (例: Fly.io の Fly-Client-IP)。
    # X-Forwarded-For と違い、利用者が送ってきた値はプロキシが上書きするので偽れない
    client_ip_header = (client_ip_header if client_ip_header is not None
                        else os.environ.get("BIRDMAN_CLIENT_IP_HEADER", "")).strip()
    judge_instance: Judge | None = judge
    jobs: dict[str, dict] = {}  # 非同期審査のジョブ (job_id → 状態)
    pendings: dict[str, dict] = {}  # 審査済み・飛行待ちの内部情報 (job_id → judge_submission の戻り値)

    def get_judge() -> Judge:
        nonlocal judge_instance
        if judge_instance is None:
            judge_instance = default_judge()
        return judge_instance

    def require_admin(authorization: str) -> None:
        if not admin_token:
            raise HTTPException(status_code=404)  # 運営者のトークンが未設定なら機能ごと無効
        given = authorization.removeprefix("Bearer ").strip()
        if not secrets.compare_digest(given.encode(), admin_token.encode()):
            raise HTTPException(status_code=401, detail={"error": "認証に失敗しました。"})

    def client_ip(request: Request) -> str:
        if client_ip_header and (value := request.headers.get(client_ip_header, "").strip()):
            return value
        return request.client.host if request.client else "unknown"

    def base_url(request: Request) -> str:
        # SNS のプレビュー画像は絶対 URL が必要。プロキシの後ろでは BIRDMAN_PUBLIC_URL で指定する
        return public_url or str(request.base_url).rstrip("/")

    app = FastAPI(title="Birdman Contest API")

    async def validate_submission(request: Request, pilot_name: str, glyph: str,
                                  image: UploadFile | None,
                                  parent_id: int | None = None) -> tuple[str, str, CleanImage]:
        """投稿の入力検査とレート制限。同期の POST /api/flights と非同期の POST /api/flight-jobs で共通。
        問題があれば HTTPException (400 / 422 / 429) を投げる。"""
        pilot_name = pilot_name.strip()
        errors = {}
        if not pilot_name:
            errors["pilot_name"] = "パイロット名を入力してください。"
        elif len(pilot_name) > MAX_NAME_LEN:
            errors["pilot_name"] = f"パイロット名は {MAX_NAME_LEN} 文字以内にしてください。"
        elif contains_ng_word(pilot_name, ng):
            errors["pilot_name"] = "このパイロット名は使えません。別の名前にしてください。"

        # 「文字から設計」の文字。見た目の印に使うだけで、審査や飛行距離には関係しない
        glyph = glyph.strip()
        if glyph and not is_single_glyph(glyph):
            errors["glyph"] = "文字から設計の文字は 1 文字にしてください。"
        elif glyph and contains_ng_word(glyph, ng):
            errors["glyph"] = "この文字は使えません。別の文字にしてください。"

        data = await image.read(MAX_UPLOAD_BYTES + 1) if image else b""
        clean: CleanImage | None = None
        if not data:
            errors["image"] = "設計図の画像を選んでください。"
        elif len(data) > MAX_UPLOAD_BYTES:
            errors["image"] = "画像は 15MB 以下にしてください。"
        else:
            try:
                # 画像のデコードは重いのでイベントループを止めないよう別スレッドで
                clean = await run_in_threadpool(sanitize, data)
            except InvalidImage as e:
                errors["image"] = str(e)
        if errors:
            raise HTTPException(status_code=422, detail={"errors": errors})

        # 改良元 (系譜の親) は、実在する自分の記録だけ。他人の記録を親に名乗ることはできない。
        # 親は投稿より前に作られた記録しかありえないので、系譜が循環することもない
        if parent_id is not None:
            parent = store.get(parent_id)
            if parent is None or parent["pilot_name"] != pilot_name:
                raise HTTPException(status_code=400, detail={
                    "error": "改良元の記録が見つからないか、別のパイロットの記録です。"})

        if not limiter.allow(client_ip(request)):
            raise HTTPException(status_code=429, detail={
                "error": "投稿が多すぎます。1 時間ほど待ってからもう一度お試しください。"})

        assert clean is not None
        return pilot_name, glyph, clean

    def judge_submission(pilot_name: str, glyph: str, clean: CleanImage, judge: Judge,
                         parent_id: int | None = None, locale: str = "ja") -> dict:
        """審査と画像保存までを行い、飛行待ちの情報 (pending) を返す。
        実際の飛行と記録は record_submission で行う (連打モードは利用者が飛ばしてから記録するため)。
        時間のかかる同期処理なので、スレッドプールで呼ぶこと。
        失敗は SubmissionError (detail は HTTP 応答の detail と同じ形)。"""
        judge_version = getattr(judge, "version", JUDGE_VERSION)
        key = image_key(clean, judge_version)
        # 同じ画像は同じ審査結果・同じ飛行にする (運だけを狙った連投を防ぎ、API 料金も節約する)。
        # 審査コメントの言語が違う場合は別の審査として扱う
        evaluation = store.find_evaluation(key, locale)
        if evaluation is not None:
            store.record_event("cache_hit", judge_version)
        else:
            # API を呼ぶ前に数える。失敗や拒否でも料金がかかりうるので、数えた分は戻さない。
            # 同期・非同期 (ジョブ) のどちらの経路でも効くよう、審査の実行はここに一本化されている
            if daily_limit > 0 and not store.reserve_judgement(judge_day(), daily_limit):
                logger.warning("daily judgement limit reached (%d)", daily_limit)
                raise SubmissionError(429, {
                    "error": "本日の審査の受付は終了しました。日本時間の 0 時に再開します。"})
            try:
                # Claude の審査は数十秒かかる
                evaluation = judge.evaluate(clean.data, clean.media_type, locale)
            except JudgeError as e:
                raise SubmissionError(502, {"error": str(e)}) from e
            # 言語を審査結果に残す (言語別の使い回しの判定と、記録の表示に使う)
            evaluation = {**evaluation, "locale": locale}
            store.record_event("judge", judge_version)

        if evaluation.get("is_appropriate") is False:
            logger.info("rejected inappropriate image (key=%s)", key[:12])
            raise SubmissionError(422, {"errors": {
                "image": "この画像は公開ランキングに載せられないため、投稿できません。"}})

        image_file = f"{uuid.uuid4().hex}.{clean.ext}"
        (upload_dir / image_file).write_bytes(clean.data)

        # 見た目の近さ用のハッシュ (拡大や再圧縮をした「ほぼ同じ絵」を見つけるため)
        phash_value = dhash(clean.data)

        return {
            "pilot_name": pilot_name,
            "glyph": glyph or None,
            "evaluation": evaluation,
            "image_file": image_file,
            "image_key": key,
            "image_phash": phash_value,
            "parent_id": parent_id,
        }

    def record_submission(pending: dict, mode: str, taps: list[float] | None = None) -> dict:
        """飛行して記録する。mode='auto' は従来の自動計算、'pedal' はタップログを
        サーバーで再シミュレーションして距離を確定する (クライアントの主張距離は使わない)。"""
        evaluation = pending["evaluation"]
        if mode == "pedal":
            result = simulate_taps(evaluation.get("scores", {}), taps or [])
            distance_m = round(max(result["distance"], 0.0), 2)
            failure = "none"  # 自分で漕いだ飛行に、審査員の予想失敗は適用しない
            wind_ms = 0.0
            path = pedal_path_of(result)
        else:
            result = simulate(evaluation, seed=int(pending["image_key"][:16], 16))
            distance_m = result.distance_m
            failure = result.failure
            wind_ms = result.wind_ms
            path = result.path

        flight_id = store.insert(
            pilot_name=pending["pilot_name"],
            evaluation=evaluation,
            distance_m=distance_m,
            failure=failure,
            wind_ms=wind_ms,
            path=path,
            image_file=pending["image_file"],
            image_key=pending["image_key"],
            glyph=pending["glyph"],
            image_phash=format(pending["image_phash"], "016x"),
            parent_id=pending["parent_id"],
            mode=mode,
        )
        flight = store.get(flight_id)
        # 近重複でも拒否はせず、同じパイロットの前の記録とほぼ同じことを知らせるだけ
        similar = store.nearest_similar(pending["pilot_name"], pending["image_phash"], exclude_id=flight_id)
        if similar and similar["hamming"] <= NEAR_DUPLICATE_MAX_HAMMING:
            flight["similar_to"] = similar
        return flight

    def process_submission(pilot_name: str, glyph: str, clean: CleanImage, judge: Judge,
                           parent_id: int | None = None, locale: str = "ja") -> dict:
        """審査 → 飛行 (おまかせ) → 記録。同期の POST /api/flights 用。"""
        pending = judge_submission(pilot_name, glyph, clean, judge, parent_id, locale)
        return record_submission(pending, "auto")

    @app.post("/api/flights", status_code=201)
    async def create_flight(
        request: Request,
        pilot_name: str = Form(""),
        glyph: str = Form(""),
        parent_id: int | None = Form(None),
        locale: str = Form("ja"),
        image: UploadFile | None = File(None),
        judge: Judge = Depends(get_judge),
    ):
        pilot_name, glyph, clean = await validate_submission(request, pilot_name, glyph, image, parent_id)
        try:
            # 審査は同期処理なので別スレッドで実行し、その間も他のリクエストに応答できるようにする
            return await run_in_threadpool(process_submission, pilot_name, glyph, clean, judge, parent_id,
                                           normalize_locale(locale))
        except SubmissionError as e:
            raise HTTPException(status_code=e.status_code, detail=e.detail) from e

    def run_job(job_id: str, pilot_name: str, glyph: str, clean: CleanImage, judge: Judge,
                parent_id: int | None = None, locale: str = "ja") -> None:
        """裏で審査して jobs を更新する (通常の def なので FastAPI がスレッドプールで実行する)。
        審査が終わったら status='ready' (飛行待ち) にし、記録は complete の呼び出しで行う。"""
        job = jobs[job_id]
        try:
            pending = judge_submission(pilot_name, glyph, clean, judge, parent_id, locale)
            pendings[job_id] = pending
            # 飛行画面に必要な情報だけを公開する (画像キーやハッシュは内部に残す)
            job["pending"] = {
                "pilot_name": pending["pilot_name"],
                "glyph": pending["glyph"],
                "image_url": f"/uploads/{pending['image_file']}",
                "evaluation": pending["evaluation"],
            }
            job["status"] = "ready"
        except SubmissionError as e:
            # 利用者向けの文言を取り出す (JudgeError は detail.error、不適切画像は detail.errors.image)
            job["error"] = e.detail.get("error") or e.detail.get("errors", {}).get("image") or "審査に失敗しました。"
            job["status"] = "error"
        except Exception:  # 想定外の失敗でも「審査中」のまま固まらないようにする
            logger.exception("flight job %s failed", job_id)
            job["error"] = "審査中に問題が起きました。もう一度お試しください。"
            job["status"] = "error"

    @app.post("/api/flight-jobs", status_code=202)
    async def create_flight_job(
        request: Request,
        background_tasks: BackgroundTasks,
        pilot_name: str = Form(""),
        glyph: str = Form(""),
        parent_id: int | None = Form(None),
        locale: str = Form("ja"),
        image: UploadFile | None = File(None),
        judge: Judge = Depends(get_judge),
    ):
        # 入力検査とレート制限は同期の POST /api/flights と同じ (エラーもその場で返す)
        pilot_name, glyph, clean = await validate_submission(request, pilot_name, glyph, image, parent_id)
        job_id = uuid.uuid4().hex
        jobs[job_id] = {"status": "judging", "flight": None, "error": None, "pending": None}
        # 単一インスタンス前提のメモリ内管理。再起動で消え、複数台構成では共有されない。
        # 増え続けないよう、上限を超えたら古いものから消す (dict は挿入順)
        while len(jobs) > MAX_JOBS:
            old = next(iter(jobs))
            del jobs[old]
            pendings.pop(old, None)
        background_tasks.add_task(run_job, job_id, pilot_name, glyph, clean, judge, parent_id,
                                  normalize_locale(locale))
        return {"job_id": job_id, "status": "judging"}

    @app.get("/api/flight-jobs/{job_id}")
    def get_flight_job(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail={"error": "審査の受付が見つかりません。"})
        return {"job_id": job_id, **job}

    def validate_taps(raw: object) -> list[float]:
        """連打モードのタップログの検査。不正な入力は 422 で拒否する。"""
        error = HTTPException(status_code=422, detail={"error": "タップの記録が不正です。もう一度飛んでください。"})
        if not isinstance(raw, list) or len(raw) > MAX_TAPS:
            raise error
        taps: list[float] = []
        for value in raw:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise error
            t = float(value)
            if not (0.0 <= t <= MAX_TAP_TIME_SEC) or (taps and t < taps[-1]):
                raise error
            taps.append(t)
        return taps

    @app.post("/api/flight-jobs/{job_id}/complete")
    def complete_flight_job(job_id: str, payload: dict):
        """審査済みのジョブを飛ばして記録する。連打モードはタップログをサーバーで
        再シミュレーションし、その距離を記録する (クライアントの主張距離は信用しない)。
        おまかせモードは従来の自動計算。通常の def なのでスレッドプールで実行される。"""
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail={"error": "審査の受付が見つかりません。"})
        if job["status"] == "done":
            raise HTTPException(status_code=409, detail={"error": "この飛行はすでに記録されています。"})
        if job["status"] != "ready" or job_id not in pendings:
            raise HTTPException(status_code=409, detail={"error": "まだ審査が終わっていません。"})
        mode = payload.get("mode")
        if mode not in ("pedal", "auto"):
            raise HTTPException(status_code=422, detail={"error": "飛ばし方が指定されていません。"})
        pending = pendings[job_id]
        if mode == "pedal":
            taps = validate_taps(payload.get("taps"))
            flight = record_submission(pending, "pedal", taps=taps)
            claimed = payload.get("distance")
            if isinstance(claimed, (int, float)) and not isinstance(claimed, bool):
                # 主張距離と再計算が大きくずれる場合も、記録は再計算値を採用する (ログだけ残す)
                if abs(float(claimed) - flight["distance_m"]) > max(2.0, flight["distance_m"] * 0.05):
                    logger.warning("pedal distance mismatch: claimed=%s server=%s (job=%s)",
                                   claimed, flight["distance_m"], job_id[:8])
        else:
            flight = record_submission(pending, "auto")
        job["flight"] = flight
        job["status"] = "done"
        job["pending"] = None
        del pendings[job_id]
        return flight

    @app.get("/api/flights")
    def ranking(limit: int = 50, period: Literal["all", "week", "month", "season"] = "all",
                type: Literal["glider", "human_powered_prop", "other"] | None = None,
                pilot: str | None = None, glyph: bool = False,
                mode: Literal["pedal", "auto"] | None = None):
        since = until = None
        if period == "season":  # 今月 (UTC) の大会
            since, until = season_bounds(season_of(datetime.now(timezone.utc)))
        elif period != "all":
            days = PERIOD_DAYS[period]
            since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        return store.ranking(max(1, min(limit, 200)), since=since, until=until, aircraft_type=type,
                             pilot=(pilot or "").strip() or None, glyph_only=glyph, mode=mode)

    @app.get("/api/pilots/{name}")
    def get_pilot(name: str):
        profile = store.pilot_profile(name.strip())
        if profile is None:
            raise HTTPException(status_code=404, detail={"error": "パイロットが見つかりません。"})
        return profile

    @app.get("/api/hall-of-fame")
    def hall_of_fame():
        store.close_elapsed_seasons()  # 終わった月はここで自動的に締める
        return store.hall_of_fame()

    @app.get("/api/flights/{flight_id}")
    def get_flight(flight_id: int):
        flight = store.get(flight_id)
        if flight is None:
            raise HTTPException(status_code=404, detail={"error": "記録が見つかりません。"})
        return flight

    @app.get("/api/flights/{flight_id}/card.png")
    def flight_card(flight_id: int):
        flight = store.get(flight_id)
        if flight is None:
            raise HTTPException(status_code=404, detail={"error": "記録が見つかりません。"})
        image_path = upload_dir / Path(flight["image_url"]).name
        # 順位は新しい記録で変わるので、長くはキャッシュさせない
        return Response(render_card(flight, image_path), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=300"})

    @app.get("/api/flights/{flight_id}/versus-card.png")
    def flight_versus_card(flight_id: int, opponent: int):
        flight = store.get(flight_id)
        if flight is None:
            raise HTTPException(status_code=404, detail={"error": "記録が見つかりません。"})
        if opponent == flight_id:
            raise HTTPException(status_code=400, detail={"error": "対決相手に自分自身は選べません。"})
        rival = store.get(opponent)
        if rival is None:
            raise HTTPException(status_code=404, detail={"error": "対決相手の記録が見つかりません。"})
        image_path = upload_dir / Path(flight["image_url"]).name
        opponent_image_path = upload_dir / Path(rival["image_url"]).name
        return Response(render_versus_card(flight, rival, image_path, opponent_image_path),
                        media_type="image/png",
                        headers={"Cache-Control": "public, max-age=300"})

    @app.delete("/api/flights/{flight_id}", status_code=204, include_in_schema=False)
    def delete_flight(flight_id: int, authorization: str = Header("")):
        require_admin(authorization)
        image_file = store.delete(flight_id)
        if image_file is None:
            raise HTTPException(status_code=404, detail={"error": "記録が見つかりません。"})
        (upload_dir / image_file).unlink(missing_ok=True)
        logger.info("flight %d deleted by admin", flight_id)
        return Response(status_code=204)

    @app.get("/api/admin/stats", include_in_schema=False)
    def admin_stats(days: int = 30, authorization: str = Header("")):
        require_admin(authorization)
        return store.stats(max(1, min(days, 366)))

    @app.post("/api/admin/seasons/close", include_in_schema=False)
    def admin_close_seasons(authorization: str = Header("")):
        require_admin(authorization)
        return {"closed": store.close_elapsed_seasons()}

    @app.get("/api/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    app.mount("/uploads", CachedStaticFiles(
        # 運営者が消した画像がいつまでも残らないよう、長くはキャッシュさせない
        directory=upload_dir, cache_control="public, max-age=3600"), name="uploads")

    # 本番: ビルド済みのフロントエンドを配信する (SPA なので未知のパスは index.html)
    dist = dist_dir or BASE_DIR.parent / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/assets", CachedStaticFiles(
            # ファイル名に内容のハッシュが入るので、変わることがない
            directory=dist / "assets", cache_control="public, max-age=31536000, immutable"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str, request: Request):
            target = (dist / path).resolve()
            if path and target.is_file() and target.is_relative_to(dist.resolve()):
                return FileResponse(target)
            index_html = (dist / "index.html").read_text(encoding="utf-8")
            root = base_url(request)
            page_url = f"{root}/{path}"
            meta = ogp.site_meta(page_url)
            found = (path.rstrip("/") in SPA_PAGES
                     or PILOT_PAGE.fullmatch(path) is not None
                     or JOB_PAGE.fullmatch(path) is not None)
            if m := FLIGHT_PAGE.fullmatch(path):
                flight = store.get(int(m.group(1)))
                if flight:
                    found = True
                    card_url = f"{root}/api/flights/{flight['id']}/card.png"
                    # 対決リンク (?rival={id}) では、プレビュー画像も対決カードにする
                    rival_id = request.query_params.get("rival", "")
                    if rival_id.isdigit() and int(rival_id) != flight["id"] and store.get(int(rival_id)):
                        card_url = f"{root}/api/flights/{flight['id']}/versus-card.png?opponent={int(rival_id)}"
                    meta = ogp.flight_meta(flight, page_url, card_url)
            return HTMLResponse(ogp.render(index_html, meta), status_code=200 if found else 404,
                                # 更新後に古い画面 (消えた assets を指す) を出さない
                                headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
