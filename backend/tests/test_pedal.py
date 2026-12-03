"""連打モードの物理 (app/pedal.py) のテスト。

期待値の一部は frontend/src/pedal.js で計算したものと共有しており、
JS と Python で同じタップ列から同じ距離になること (移植の一致) を保証する。
JS 側の対応テストは frontend/src/pedal.test.js の「サーバー (Python) との一致」。
"""

import math

import pytest

from app import pedal
from app.physics import quality_of

SAMPLE_SCORES = {"wing_area": 8, "aspect_ratio": 8, "structure": 8,
                 "weight_balance": 7, "stability": 8, "propulsion": 8}
WEAK_SCORES = {"wing_area": 3, "aspect_ratio": 4, "structure": 3,
               "weight_balance": 4, "stability": 3, "propulsion": 2}
STRONG_SCORES = {"wing_area": 10, "aspect_ratio": 10, "structure": 9,
                 "weight_balance": 10, "stability": 9, "propulsion": 10}
GLIDER_SCORES = {"wing_area": 9, "aspect_ratio": 9, "structure": 8,
                 "weight_balance": 8, "stability": 9, "propulsion": 0}


def taps_range(start, end, step):
    """JS のテストと同じ方法でタップ時刻の列を作る (浮動小数点の並びまでそろえる)。"""
    out = []
    t = start
    while t <= end:
        out.append(round(t * 1e6) / 1e6)
        t += step
    return out


SCHEDULES = {
    "none": [],
    "steady": taps_range(0.22, 90, 0.22),
    "burst": taps_range(0.125, 10, 0.125) + taps_range(20.2, 40, 0.2),
    "sparse": taps_range(0.5, 120, 0.5),
}

# JS (pedal.js の simulateWithTaps) で計算した距離。Python 側と 1e-6 m 以内で一致すること
EXPECTED = {
    ("sample", "none"): 165.3166835108364,
    ("sample", "steady"): 675.8912920329112,
    ("sample", "burst"): 373.2537069535943,
    ("sample", "sparse"): 245.82700192808522,
    ("weak", "steady"): 54.46176020283075,
    ("strong", "steady"): 1078.825108923307,
    ("glider", "burst"): 297.4062528080547,
}
SCORES = {"sample": SAMPLE_SCORES, "weak": WEAK_SCORES, "strong": STRONG_SCORES, "glider": GLIDER_SCORES}


def test_aircraft_conversion_matches_physics_formula():
    a = pedal.create_aircraft(SAMPLE_SCORES)
    assert a["quality"] == pytest.approx(quality_of(SAMPLE_SCORES))
    assert a["glide_ratio"] == pytest.approx(1.5 + 23.5 * a["quality"] ** 1.6)
    assert a["cl"] / a["cd"] == pytest.approx(a["glide_ratio"])
    assert a["wing_area_m2"] == 20.0  # 12 + 10 * (8/10)
    assert a["propulsion"] == 0.8


@pytest.mark.parametrize("scores_name,schedule", sorted(EXPECTED))
def test_simulation_matches_js(scores_name, schedule):
    result = pedal.simulate_taps(SCORES[scores_name], SCHEDULES[schedule])
    assert result["distance"] == pytest.approx(EXPECTED[(scores_name, schedule)], abs=1e-6)
    assert result["samples"][-1]["y"] == 0.0


def test_tap_rate_counts_recent_window():
    taps = [0.1, 0.5, 0.9, 1.05, 1.2]
    assert pedal.tap_rate(taps, 1.2) == 4
    assert pedal.tap_rate(taps, 0.4) == 1
    assert pedal.tap_rate([], 10) == 0


def test_effort_is_capped():
    assert pedal.effort_of(0) == 0
    assert pedal.effort_of(pedal.MAX_TAP_RATE) == 1
    assert pedal.effort_of(pedal.MAX_TAP_RATE * 3) == 1
    assert pedal.effort_of(-2) == 0


def test_stamina_drains_and_recovers():
    assert pedal.stamina_delta(0) > 0
    assert pedal.stamina_delta(1) < 0
    assert pedal.stamina_factor(1) == 1
    assert 0 < pedal.stamina_factor(0) < 1


def test_glide_only_flight_lands():
    result = pedal.simulate_taps(SAMPLE_SCORES, [])
    assert 80 < result["distance"] < 300
    assert result["duration"] > 5


def test_pacing_beats_mashing():
    """一定の上手なペースはおまかせより遠くへ飛び、全力連打は逆に伸びない (JS と同じ性質)。"""
    a = pedal.create_aircraft(SAMPLE_SCORES)
    auto = pedal.simulate(a, lambda t: pedal.AUTO_RATE)
    paced = pedal.simulate(a, lambda t: pedal.AUTO_RATE + 1)
    mash = pedal.simulate(a, lambda t: pedal.MAX_TAP_RATE)
    assert paced["distance"] > auto["distance"] > mash["distance"]


def test_path_ends_on_water():
    result = pedal.simulate_taps(SAMPLE_SCORES, SCHEDULES["steady"])
    path = pedal.path_of(result)
    assert path[0] == {"x": 0.0, "y": 10.0}
    assert path[-1]["y"] == 0.0
    assert path[-1]["x"] == pytest.approx(result["distance"], abs=0.01)
    assert all(p["y"] >= 0 for p in path)
    assert math.isfinite(result["distance"])
