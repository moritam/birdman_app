"""審査結果から推定飛行距離と飛行経路 (アニメーション用) を計算する。

距離は Claude に直接言わせず、採点 (0〜10) からこの計算式で決める。
同じ採点・同じ seed なら必ず同じ結果になる。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

PLATFORM_HEIGHT_M = 10.0
MAX_CRUISE_M = 40_000.0  # 人力プロペラ機の最大巡航距離 (琵琶湖往復のイメージ)

# 滑空性能に効く採点項目と重み (合計 1.0)
WEIGHTS = {
    "wing_area": 0.15,
    "aspect_ratio": 0.25,
    "structure": 0.20,
    "weight_balance": 0.20,
    "stability": 0.20,
}

# 審査員が予想した失敗パターンごとの距離の倍率
FAILURE_FACTOR = {
    "none": 1.0,
    "stall": 0.6,
    "spiral": 0.5,
    "nosedive": 0.3,
    "breakup": 0.15,
}


@dataclass
class FlightResult:
    distance_m: float
    failure: str
    wind_ms: float
    quality: float
    glide_ratio: float
    path: list[dict] = field(default_factory=list)


def clamp_score(value: object) -> int:
    try:
        return max(0, min(10, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def quality_of(scores: dict) -> float:
    """採点の加重平均を 0.0〜1.0 で返す。"""
    total = sum(clamp_score(scores.get(k)) * w for k, w in WEIGHTS.items())
    return total / 10.0


def simulate(evaluation: dict, seed: int) -> FlightResult:
    rng = random.Random(seed)
    wind_ms = round(rng.uniform(-3.0, 3.0), 1)  # 正: 追い風、負: 向かい風
    luck = rng.uniform(0.9, 1.1)

    scores = evaluation.get("scores", {})
    failure = evaluation.get("predicted_failure", "none")
    if failure not in FAILURE_FACTOR:
        failure = "none"

    if not evaluation.get("is_aircraft_design", False):
        # 飛行機の設計図ではない → ほぼ真下に着水
        distance = round(rng.uniform(0.5, 8.0), 2)
        return FlightResult(distance, "nosedive", wind_ms, 0.0, 0.0,
                            build_path(distance, "nosedive", "glider"))

    quality = quality_of(scores)
    if clamp_score(scores.get("structure")) <= 2:
        failure = "breakup"

    glide_ratio = 1.5 + 23.5 * quality**1.6
    glide = PLATFORM_HEIGHT_M * glide_ratio

    cruise = 0.0
    aircraft_type = evaluation.get("aircraft_type", "glider")
    if aircraft_type == "human_powered_prop":
        propulsion = clamp_score(scores.get("propulsion")) / 10.0
        cruise = MAX_CRUISE_M * (quality * propulsion) ** 4

    wind_factor = 1.0 + wind_ms * 0.04
    distance = (glide + cruise) * wind_factor * luck * FAILURE_FACTOR[failure]
    distance = round(max(distance, 0.5), 2)

    return FlightResult(distance, failure, wind_ms, round(quality, 3),
                        round(glide_ratio, 2),
                        build_path(distance, failure, aircraft_type))


def build_path(distance: float, failure: str, aircraft_type: str,
               samples: int = 80) -> list[dict]:
    """(x: 水平距離 m, y: 高度 m) の点列。フロントエンドが補間して描く。"""
    h = PLATFORM_HEIGHT_M
    points = []
    for i in range(samples + 1):
        t = i / samples
        x = distance * t
        if failure == "nosedive":
            y = h * (1 - t**0.6)
        elif failure == "breakup":
            # 前半は普通に滑空、30% 地点で分解して落下
            y = h * (1 - 0.25 * t / 0.3) if t < 0.3 else h * 0.925 * (1 - ((t - 0.3) / 0.7) ** 0.5)
        elif failure == "stall":
            # 上下に揺れながら (フゴイド) 高度を失う
            y = h * (1 - t) + 2.5 * math.sin(t * math.pi * 5) * (1 - t)
        elif aircraft_type == "human_powered_prop" and distance > 500:
            # 少し降下したあと低空を巡航し、最後に着水
            if t < 0.05:
                y = h - (h - 4) * (t / 0.05)
            elif t < 0.95:
                y = 4 + 0.6 * math.sin(t * math.pi * 12)
            else:
                y = 4 * (1 - (t - 0.95) / 0.05)
        else:
            # 素直な滑空 (spiral も経路は同じ。回転はフロントで表現)
            y = h * (1 - t**1.15)
        points.append({"x": round(x, 2), "y": round(max(y, 0.0), 2)})
    points[-1]["y"] = 0.0
    return points
