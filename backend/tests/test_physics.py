from app.physics import PLATFORM_HEIGHT_M, simulate


def evaluation(score: int, **overrides) -> dict:
    data = {
        "is_aircraft_design": True,
        "aircraft_type": "glider",
        "scores": {k: score for k in
                   ["wing_area", "aspect_ratio", "structure", "weight_balance", "stability", "propulsion"]},
        "predicted_failure": "none",
    }
    data.update(overrides)
    return data


def test_same_seed_gives_same_result():
    a = simulate(evaluation(6), seed=42)
    b = simulate(evaluation(6), seed=42)
    assert a.distance_m == b.distance_m
    assert a.path == b.path


def test_better_design_flies_farther():
    for seed in range(20):
        assert simulate(evaluation(8), seed).distance_m > simulate(evaluation(3), seed).distance_m


def test_glider_stays_within_glide_range():
    result = simulate(evaluation(10), seed=1)
    # 滑空比 25 × 高さ 10m に、風 (±12%) と運 (±10%) を乗せた範囲
    assert result.distance_m <= PLATFORM_HEIGHT_M * 25 * 1.12 * 1.1


def test_human_powered_prop_can_cruise_far():
    result = simulate(evaluation(10, aircraft_type="human_powered_prop"), seed=1)
    assert result.distance_m > 10_000


def test_failure_shortens_distance():
    for seed in range(10):
        ok = simulate(evaluation(7), seed).distance_m
        dive = simulate(evaluation(7, predicted_failure="nosedive"), seed).distance_m
        assert dive < ok


def test_weak_structure_breaks_up():
    ev = evaluation(7)
    ev["scores"]["structure"] = 1
    assert simulate(ev, seed=3).failure == "breakup"


def test_non_aircraft_falls_near_platform():
    result = simulate(evaluation(9, is_aircraft_design=False), seed=5)
    assert result.distance_m <= 8
    assert result.failure == "nosedive"


def test_out_of_range_scores_are_clamped():
    a = simulate(evaluation(99), seed=7)
    b = simulate(evaluation(10), seed=7)
    assert a.distance_m == b.distance_m


def test_path_starts_on_platform_and_ends_on_water():
    for failure in ["none", "stall", "spiral", "nosedive", "breakup"]:
        result = simulate(evaluation(6, predicted_failure=failure), seed=9)
        assert result.path[0] == {"x": 0.0, "y": PLATFORM_HEIGHT_M}
        assert result.path[-1]["y"] == 0.0
        assert result.path[-1]["x"] == result.distance_m
        assert all(p["y"] >= 0 for p in result.path)
