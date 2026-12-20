"""Safe-speed rules (P3, P4, P5, P8), checked against the master plan table and app/frontend/js/rules.js."""
import pytest

from kohra import safety

CAPS = (60, 40)


def test_stopping_distance_60_dry():
    assert safety.stopping_distance(60, 0.35) == pytest.approx(82.2, abs=0.05)


@pytest.mark.parametrize("vis, car, heavy", [
    (50, 40, 35),      # master plan table
    (75, 55, 50),
    (100, 65, 60),     # uncapped values
    (150, 85, 75),
    (200, 105, 90),
])
def test_max_safe_speed_uncapped(vis, car, heavy):
    assert safety.max_safe_speed(vis, 0.35) == car
    assert safety.max_safe_speed(vis, 0.25) == heavy


@pytest.mark.parametrize("vis, road, expected", [
    (50, "dry", (40, 35)),
    (75, "dry", (55, 40)),
    (100, "dry", (60, 40)),    # capped by the seasonal caps
    (50, "wet", (35, 35)),
    (75, "wet", (50, 40)),
    (1000, "wet", (60, 40)),
])
def test_safe_speeds_capped(vis, road, expected):
    assert safety.safe_speeds(vis, road, CAPS) == expected


def test_result_always_fits_visibility():
    for vis in range(50, 400, 7):
        for f in (0.35, 0.25):
            v = safety.max_safe_speed(vis, f)
            assert v % 5 == 0
            assert safety.stopping_distance(v, f) <= vis
            assert safety.stopping_distance(v + 5, f) > vis


@pytest.mark.parametrize("vis, queue, source, mode", [
    (0, False, "camera", "SENSOR_CHECK"),
    (0, True, "camera", "SENSOR_CHECK"),
    (0, False, "patrol", "STOP_CONVOY"),      # a patrol "<50 m" is real
    (30, False, "camera", "STOP_CONVOY"),
    (49.9, False, "patrol", "STOP_CONVOY"),
    (50, False, "patrol", "SPEED"),
    (300, True, "patrol", "QUEUE_WARNING"),
    (30, True, "patrol", "QUEUE_WARNING"),
])
def test_classify(vis, queue, source, mode):
    assert safety.classify(vis, queue, source) == mode


def test_propose_speed_matches_contract_example():
    p = safety.propose("MT", 50, "dry", False, "patrol", CAPS)
    assert p["mode"] == "SPEED" and not p["sensor_fault"]
    assert (p["speed_car"], p["speed_heavy"]) == (40, 35)
    assert p["reason"] == {"stop_dist_at_speed_m": 46, "stop_dist_at_cap_m": 82, "visibility_m": 50}
    assert [s["stretch_id"] for s in p["step_down"]] == ["NJ", "AG"]
    nj = p["step_down"][0]
    assert (nj["speed_car"], nj["speed_heavy"]) == (60, 40)
    assert nj["text_en"] == "FOG AHEAD - SLOW DOWN"
    assert nj["text_hi"] == "आगे कोहरा - धीमे चलें"


@pytest.mark.parametrize("mode_args", [("MT", 20, "dry", False, "patrol"), ("MT", 300, "dry", True, "patrol")])
def test_stop_and_queue_have_no_number(mode_args):
    p = safety.propose(*mode_args, caps=CAPS)
    assert p["speed_car"] is None and p["speed_heavy"] is None
    assert p["reason"]["stop_dist_at_speed_m"] is None
    # stepping down from stopped traffic: 20, 40, then the cap, in both directions
    steps = {s["stretch_id"]: (s["speed_car"], s["speed_heavy"]) for s in p["step_down"]}
    assert steps == {"JW": (40, 40), "NJ": (20, 20), "AG": (20, 20), "GN": (60, 40)}


def test_sensor_check_changes_nothing():
    p = safety.propose("GN", 0, "dry", False, "camera", CAPS)
    assert p["mode"] == "SENSOR_CHECK" and p["sensor_fault"]
    assert p["speed_car"] is None and p["step_down"] == []


def test_step_down_adjacent_difference_at_most_20():
    for sid in ("GN", "JW", "NJ", "MT", "AG"):
        for vis in (50, 60, 75, 100):
            p = safety.propose(sid, vis, "wet", False, "patrol", CAPS)
            speeds = {sid: p["speed_car"], **{s["stretch_id"]: s["speed_car"] for s in p["step_down"]}}
            order = [x for x in ("GN", "JW", "NJ", "MT", "AG") if x in speeds]
            for a, b in zip(order, order[1:]):
                assert abs(speeds[a] - speeds[b]) <= 20


# Cases computed by hand from app/frontend/js/rules.js (buildProposal / stepDownFor) so both copies agree.
BROWSER_CASES = [
    # stretch, vis, road, queue, source -> mode, car, heavy, step_down [(id, car, heavy)]
    ("MT", 50, "dry", False, "patrol", "SPEED", 40, 35, [("NJ", 60, 40), ("AG", 60, 40)]),
    ("GN", 60, "wet", False, "patrol", "SPEED", 40, 40, [("JW", 60, 40)]),
    ("JW", 30, "dry", False, "patrol", "STOP_CONVOY", None, None,
     [("GN", 20, 20), ("NJ", 20, 20), ("MT", 40, 40), ("AG", 60, 40)]),
    ("AG", 400, "dry", True, "patrol", "QUEUE_WARNING", None, None,
     [("JW", 60, 40), ("NJ", 40, 40), ("MT", 20, 20)]),
    ("NJ", 0, "dry", False, "camera", "SENSOR_CHECK", None, None, []),
]


@pytest.mark.parametrize("sid, vis, road, queue, source, mode, car, heavy, steps", BROWSER_CASES)
def test_matches_browser_rules(sid, vis, road, queue, source, mode, car, heavy, steps):
    p = safety.propose(sid, vis, road, queue, source, CAPS)
    assert (p["mode"], p["speed_car"], p["speed_heavy"]) == (mode, car, heavy)
    assert [(s["stretch_id"], s["speed_car"], s["speed_heavy"]) for s in p["step_down"]] == steps
