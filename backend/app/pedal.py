"""連打モード (ペダル飛行) の物理モデル。frontend/src/pedal.js の Python 移植。

クライアントが送ってきたタップログをサーバーでも再シミュレーションし、
記録する距離をサーバー側で確定するために使う。浮動小数点の演算順序まで
JS 版とそろえてあり、同じタップ列なら両者で (ほぼ) 同じ距離になることを
テストで保証する (tests/test_pedal.py と frontend/src/pedal.test.js が
同じ期待値を共有する)。
"""

from __future__ import annotations

import math

from .physics import PLATFORM_HEIGHT_M, clamp_score

MAX_TAP_RATE = 8  # 連打レートの有効上限 (回/秒)。これ以上叩いても推力は増えない

GRAVITY = 9.81
AIR_DENSITY = 1.225
MAX_PEDAL_POWER_W = 650  # 全力で漕いだときの脚力 (ゲーム寄りの値)
PROP_EFFICIENCY = 0.85
MAX_THRUST_N = 130  # 低速時の推力の上限 (発進で無限に加速しないため)
STAMINA_DRAIN = 0.055  # 全力 (effort=1) を続けたときの 1 秒あたりの減少量
STAMINA_RECOVER = 0.045  # まったく漕がないときの 1 秒あたりの回復量
SUBSTEP_DT = 1 / 240  # 内部積分の刻み (秒)

# physics.WEIGHTS と同じ (JS の WEIGHTS とも同じ並び。合計の順序までそろえる)
WEIGHTS = {
    "wing_area": 0.15,
    "aspect_ratio": 0.25,
    "structure": 0.20,
    "weight_balance": 0.20,
    "stability": 0.20,
}

# おまかせ (自動) パイロットのペース。JS の AUTO_RATE と同じ
AUTO_RATE = 3.5


def create_aircraft(scores: dict) -> dict:
    """採点からシミュレーション用の機体パラメータを作る (JS の createAircraft)。"""
    quality = sum(clamp_score(scores.get(k)) * w for k, w in WEIGHTS.items()) / 10
    # physics.py と同じ式: 滑空比 = 1.5 + 23.5 * quality^1.6
    glide_ratio = 1.5 + 23.5 * quality ** 1.6
    cl = 1.0
    return {
        "quality": quality,
        "glide_ratio": glide_ratio,
        "mass_kg": 80,
        "wing_area_m2": 12 + 10 * (clamp_score(scores.get("wing_area")) / 10),
        "cl": cl,
        "cd": cl / glide_ratio,  # 静止空気中での L/D が滑空比と一致するよう決める
        "propulsion": clamp_score(scores.get("propulsion")) / 10,
    }


def effort_of(rate_per_sec: float) -> float:
    """連打レート (回/秒) → こぎ具合 0.0〜1.0。上限を超えた分は切り捨てる。"""
    return min(max(rate_per_sec, 0), MAX_TAP_RATE) / MAX_TAP_RATE


def tap_rate(taps: list[float], now: float, window_sec: float = 1) -> float:
    """タップ時刻の列から、直近 window_sec 秒間の連打レート (回/秒) を数える。"""
    start = now - window_sec
    count = sum(1 for t in taps if start < t <= now)
    return count / window_sec


def stamina_factor(stamina: float) -> float:
    """スタミナ係数: 満タンで 1.0、空でも 0.3 は残る。"""
    return 0.3 + 0.7 * stamina


def stamina_delta(effort: float) -> float:
    """1 秒あたりのスタミナ変化量。緩めると回復し、全力だと減る。"""
    return STAMINA_RECOVER * (1 - effort) - STAMINA_DRAIN * effort ** 2


def create_flight(aircraft: dict) -> dict:
    """飛行状態を作る。発射台 (高度 10m) から初速つきでスタートする。"""
    return {
        "aircraft": aircraft,
        "t": 0.0,
        "x": 0.0,
        "y": PLATFORM_HEIGHT_M,
        "vx": 7.5,
        "vy": 0.0,
        "stamina": 1.0,
        "effort": 0.0,
        "thrust": 0.0,
        "done": False,
    }


def _step_once(s: dict, dt: float, rate_per_sec: float) -> None:
    a = s["aircraft"]
    effort = effort_of(rate_per_sec)
    s["effort"] = effort
    s["stamina"] = max(0.0, min(1.0, s["stamina"] + stamina_delta(effort) * dt))

    v = max(math.hypot(s["vx"], s["vy"]), 0.1)
    theta = math.atan2(s["vy"], s["vx"])
    q = 0.5 * AIR_DENSITY * v * v * a["wing_area_m2"]
    lift = q * a["cl"]
    drag = q * a["cd"]
    # 推力: 脚力 (W) をプロペラ効率で割り、速度で割って力にする。推進スコアも効く
    power = MAX_PEDAL_POWER_W * effort * stamina_factor(s["stamina"]) * (0.4 + 0.6 * a["propulsion"])
    thrust = min((power * PROP_EFFICIENCY) / max(v, 3), MAX_THRUST_N)
    s["thrust"] = thrust

    cos = math.cos(theta)
    sin = math.sin(theta)
    ax = ((thrust - drag) * cos - lift * sin) / a["mass_kg"]
    ay = ((thrust - drag) * sin + lift * cos) / a["mass_kg"] - GRAVITY
    s["vx"] += ax * dt
    s["vy"] += ay * dt
    s["x"] += s["vx"] * dt
    s["y"] += s["vy"] * dt
    s["t"] += dt
    if s["y"] <= 0:
        s["y"] = 0.0
        s["done"] = True


def step_flight(s: dict, dt: float, rate_per_sec: float) -> dict:
    """飛行状態を dt 秒進める (内部では細かく刻む)。rate_per_sec はその間の連打レート。"""
    rest = dt
    while rest > 1e-9 and not s["done"]:
        h = min(SUBSTEP_DT, rest)
        _step_once(s, h, rate_per_sec)
        rest -= h
    return s


def simulate(aircraft: dict, rate_at, *, dt: float = 1 / 60, max_time: float = 300) -> dict:
    """頭から最後まで一気にシミュレーションする (JS の simulateFlight)。

    rate_at: 経過秒 → 連打レート (回/秒) の関数。
    戻り値: {distance, duration, max_altitude, samples} (samples は 0.25 秒ごとの状態)
    """
    s = create_flight(aircraft)
    samples = [{"t": 0.0, "x": 0.0, "y": s["y"], "v": math.hypot(s["vx"], s["vy"]), "stamina": 1.0}]
    max_altitude = s["y"]
    since = 0.0
    while not s["done"] and s["t"] < max_time:
        step_flight(s, dt, rate_at(s["t"]))
        max_altitude = max(max_altitude, s["y"])
        since += dt
        if since >= 0.25 or s["done"]:
            samples.append({
                "t": s["t"], "x": s["x"], "y": s["y"],
                "v": math.hypot(s["vx"], s["vy"]), "stamina": s["stamina"],
            })
            since = 0.0
    return {"distance": s["x"], "duration": s["t"], "max_altitude": max_altitude, "samples": samples}


def simulate_taps(scores: dict, taps: list[float]) -> dict:
    """タップログ (シミュレーション時刻の列) から飛行を再現する。サーバー検証の本体。"""
    aircraft = create_aircraft(scores)
    return simulate(aircraft, lambda t: tap_rate(taps, t))


def path_of(result: dict) -> list[dict]:
    """シミュレーションのサンプルを、飛行アニメーション用の経路 (x, y の点列) にする。"""
    path = [{"x": round(s["x"], 2), "y": round(s["y"], 2)} for s in result["samples"]]
    if path:
        path[-1]["y"] = 0.0
    return path
