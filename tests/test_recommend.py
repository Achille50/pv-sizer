import copy

import pytest

from catalog.recommend import recommend_gridtied, recommend_offgrid
from catalog.schema import normalize_item
from catalog.store import Catalog, load_catalog
from engine.errors import UserError

APPLIANCES = [
    {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
    {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
    {"name": "Fridge", "watts": 100, "hours": 8, "quantity": 1, "surge_factor": 4},
]
OFFGRID_REQ = {"appliances": APPLIANCES, "peak_sun_hours": 5.0,
               "autonomy_days": 2, "depth_of_discharge": None}
GRID_REQ = {"monthly_consumption_kwh": [300] * 12, "monthly_psh": [5.0] * 12,
            "self_consumption_fraction": 0.5, "export_allowed": True}
STATUS_ORDER = {"pass": 0, "warn": 1}


def ids(recommendation):
    return {k: v["id"] for k, v in recommendation["equipment"].items()}


# --- off-grid ---
def test_best_offgrid_combination_matches_the_hand_calculation():
    out = recommend_offgrid(OFFGRID_REQ, load_catalog())
    best = out["recommendations"][0]
    assert ids(best) == {"module": "mod-400", "battery": "bat-lfp-24-100",
                         "controller": "mppt-100-30", "inverter": "inv-off-1500-24"}
    assert best["rank"] == 1 and best["overall"] == "pass"
    assert best["system_voltage_v"] == 24
    # AC load energy passes through the array PR, controller, battery charge,
    # battery discharge and inverter efficiencies exactly once.
    expected_required_wp = 1316 / (5.0 * 0.831349 * 0.97 * 1.0 * 0.95 * 0.90)
    assert best["result"]["pv"]["required_wp"] == pytest.approx(expected_required_wp)
    assert best["oversizing"]["array"] == pytest.approx(400 / expected_required_wp)
    assert best["oversizing"]["battery"] == pytest.approx(4800 / (1316 * 2 / (0.8 * 0.95 * 0.9)))
    assert best["oversizing"]["inverter"] == pytest.approx(1500 / 245)      # 6.1224
    assert best["data_statuses"] == ["illustrative"]
    assert best["result"]["battery"]["total"] == 2


def test_recommendations_use_status_then_near_best_practical_fit():
    recs = recommend_offgrid(OFFGRID_REQ, load_catalog(), limit=1000)["recommendations"]
    assert [r["rank"] for r in recs] == list(range(1, len(recs) + 1))

    for status in STATUS_ORDER:
        group = [r for r in recs if r["overall"] == status]
        if not group:
            continue
        best_score = min(r["score"] for r in group)
        near_best = [r for r in group if r["score"] <= best_score * 1.01]
        remaining = [r for r in group if r["score"] > best_score * 1.01]

        assert group[:len(near_best)] == near_best
        practical_keys = [
            (r["oversizing"]["controller"], r["item_count"], r["score"], r["ids"])
            for r in near_best
        ]
        assert practical_keys == sorted(practical_keys)
        assert [r["score"] for r in remaining] == sorted(
            r["score"] for r in remaining
        )


def test_every_recommendation_passed_the_compatibility_checks():
    recs = recommend_offgrid(OFFGRID_REQ, load_catalog(), limit=1000)["recommendations"]
    assert recs and all(r["result"]["overall"] in ("pass", "warn") for r in recs)


def test_twelve_volt_systems_fail_on_controller_current_and_are_rejected():
    out = recommend_offgrid(OFFGRID_REQ, load_catalog(), limit=1000)
    assert all(r["system_voltage_v"] != 12 for r in out["recommendations"])
    assert out["rejected"]["check:controller_current"] > 0
    assert out["candidates_tested"] > out["candidates_qualified"]


def test_the_battery_limit_is_used_when_no_depth_of_discharge_is_given():
    recs = recommend_offgrid(OFFGRID_REQ, load_catalog(), limit=1000)["recommendations"]
    lithium = next(r for r in recs if r["equipment"]["battery"]["id"] == "bat-lfp-12-100")
    assert lithium["depth_of_discharge_used"] == 0.8
    assert lithium["result"]["battery"]["energy_wh"] == pytest.approx(1316 * 2 / (0.8 * 0.95 * 0.9))


def test_a_requested_depth_of_discharge_caps_the_battery_limit():
    req = {**OFFGRID_REQ, "depth_of_discharge": 0.5}
    recs = recommend_offgrid(req, load_catalog(), limit=1000)["recommendations"]
    lithium = next(r for r in recs if r["equipment"]["battery"]["id"] == "bat-lfp-12-100")
    assert lithium["depth_of_discharge_used"] == 0.5
    assert lithium["result"]["battery"]["energy_wh"] == pytest.approx(1316 * 2 / (0.5 * 0.95 * 0.9))


def test_limit_and_status_filter():
    assert len(recommend_offgrid(OFFGRID_REQ, load_catalog(), limit=3)["recommendations"]) == 3
    out = recommend_offgrid(OFFGRID_REQ, load_catalog(), statuses=("verified",))
    assert out["recommendations"] == [] and out["candidates_tested"] == 0


def test_invalid_requirements_raise_a_translatable_error_once():
    bad = {**OFFGRID_REQ, "appliances": [{**APPLIANCES[0], "hours": 25}]}
    with pytest.raises(UserError) as info:
        recommend_offgrid(bad, load_catalog())
    assert info.value.key == "err.hours_range"


def test_requirements_are_not_modified():
    before = copy.deepcopy(OFFGRID_REQ)
    recommend_offgrid(OFFGRID_REQ, load_catalog())
    assert OFFGRID_REQ == before


def test_user_entered_equipment_is_recommended_like_any_other():
    def entry(item_id, category, name, **specs):
        return normalize_item({"id": item_id, "category": category, "name": name,
                               "data_status": "user_entered", "specs": specs})

    catalog = Catalog([
        entry("m", "pv_module", "100 Wp", wp=100, voc=22.0, vmp=18.0, isc=6.0,
              imp=5.55, temp_coeff_voc=-0.003),
        entry("b", "battery", "12 V 100 Ah", chemistry="lead_acid", voltage_v=12,
              ah=100, max_dod=0.5, efficiency=0.8),
        entry("c", "charge_controller", "MPPT", vmax=100, vmppt_min=30, max_pv_isc_a=25,
              max_output_a=40, battery_voltages=[12, 24],
              max_pv_power_w={"12": 400, "24": 800}),
        entry("i", "inverter_offgrid", "1500 W", continuous_w=1500, surge_w=3000,
              dc_voltage_v=24),
    ])
    recs = recommend_offgrid(OFFGRID_REQ, catalog)["recommendations"]
    assert len(recs) == 1
    assert ids(recs[0]) == {"module": "m", "battery": "b", "controller": "c", "inverter": "i"}
    assert recs[0]["data_statuses"] == ["user_entered"]
    assert (recs[0]["result"]["array"]["series"], recs[0]["result"]["array"]["parallel"]) == (3, 2)


# --- grid-connected ---
def test_best_grid_combinations_match_the_hand_calculation():
    out = recommend_gridtied(GRID_REQ, load_catalog(), limit=4)
    recs = out["recommendations"]
    assert [r["equipment"]["module"]["id"] for r in recs] == [
        "mod-100", "mod-300", "mod-550", "mod-400"]
    assert all(r["equipment"]["inverter"]["id"] == "inv-grid-3k" for r in recs)
    assert all(r["overall"] == "pass" for r in recs)
    top = recs[0]
    assert top["result"]["array"]["installed_wp"] == 2500            # 25 x 100 Wp
    assert top["oversizing"]["array"] == pytest.approx(2500 / 2465.753, rel=1e-4)
    assert top["dc_ac_ratio"] == pytest.approx(2500 / 3000)


def test_poor_dc_ac_matches_rank_after_the_passing_ones():
    recs = recommend_gridtied(GRID_REQ, load_catalog(), limit=1000)["recommendations"]
    statuses = [r["overall"] for r in recs]
    assert statuses == sorted(statuses, key=STATUS_ORDER.get)
    assert "warn" in statuses


def test_grid_requirements_are_validated():
    with pytest.raises(UserError) as info:
        recommend_gridtied({**GRID_REQ, "monthly_psh": [5.0] * 11 + [13]}, load_catalog())
    assert info.value.key == "err.psh_month_range"

def test_a_smaller_adequate_controller_is_preferred():
    best = recommend_offgrid(OFFGRID_REQ, load_catalog())["recommendations"][0]
    assert best["equipment"]["controller"]["id"] == "mppt-100-30"
    assert best["oversizing"]["controller"] == pytest.approx(30 / 20.8333, rel=1e-3)