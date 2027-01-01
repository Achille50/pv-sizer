import copy
import json

import pytest

from catalog.schema import normalize_item
from catalog.store import Catalog, engine_specs, load_catalog
from engine.errors import UserError
from engine.gridtied import size_gridtied
from engine.offgrid import size_offgrid

MODULE = {"id": "m1", "category": "pv_module", "name": "100 Wp", "data_status": "user_entered",
          "specs": {"wp": 100, "voc": 22.0, "vmp": 18.0, "isc": 6.0, "imp": 5.55,
                    "temp_coeff_voc": -0.003}}
BATTERY = {"id": "b1", "category": "battery", "name": "12 V 100 Ah", "data_status": "user_entered",
           "specs": {"chemistry": "lead_acid", "voltage_v": 12, "ah": 100,
                     "max_dod": 0.5, "round_trip_efficiency": 0.8, "max_charge_a": 30, "max_discharge_a": 50}}
CONTROLLER = {"id": "c1", "category": "charge_controller", "name": "MPPT", "data_status": "user_entered",
              "specs": {"vmax": 100, "vmppt_min": 30, "max_pv_isc_a": 25, "max_output_a": 30,
                        "battery_voltages": [12, 24], "max_pv_power_w": {"12": 400, "24": 800}}}
INV_OFF = {"id": "i1", "category": "inverter_offgrid", "name": "1500 W", "data_status": "user_entered",
           "specs": {"continuous_w": 1500, "surge_w": 3000, "dc_voltage_v": 24}}
INV_GRID = {"id": "g1", "category": "inverter_grid", "name": "3 kW", "data_status": "user_entered",
            "specs": {"ac_power_w": 3000, "vmax_dc": 600, "mppt_min_v": 120, "max_input_current_a": 15, "n_mppt": 1}}


def spec(base, **changes):
    item = copy.deepcopy(base)
    item["specs"].update(changes)
    return item


def top(base, **changes):
    item = copy.deepcopy(base)
    item.update(changes)
    return item


# --- the built-in catalog ---
def test_builtin_catalog_has_every_category():
    catalog = load_catalog()
    for category in ("pv_module", "battery", "charge_controller",
                     "inverter_offgrid", "inverter_grid"):
        assert len(catalog.list(category)) >= 3


def test_builtin_entries_are_illustrative_and_never_name_a_product():
    catalog = load_catalog()
    for category in ("pv_module", "battery", "charge_controller",
                     "inverter_offgrid", "inverter_grid"):
        for item in catalog.list(category):
            assert item["data_status"] == "illustrative"
            assert item["manufacturer"] is None and item["model"] is None
            assert item["datasheet"] is None


def test_builtin_catalog_reproduces_the_hand_calculated_offgrid_example():
    catalog = load_catalog()
    inputs = {
        "appliances": [
            {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
            {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
            {"name": "Fridge", "watts": 100, "hours": 8, "quantity": 1, "surge_factor": 4},
        ],
        "peak_sun_hours": 5.0, "autonomy_days": 2, "depth_of_discharge": 0.5,
        "system_voltage_v": 24,
        "module": engine_specs(catalog.get("mod-100")),
        "battery": engine_specs(catalog.get("bat-lead-12-100")),
        "controller": engine_specs(catalog.get("mppt-250-80")),
        "inverter": engine_specs(catalog.get("inv-off-1500-24")),
    }
    r = size_offgrid(inputs)
    assert r["load"]["daily_wh"] == 1316
    assert (r["array"]["series"], r["array"]["parallel"]) == (5, 1)
    bank = r["battery"]
    assert (bank["series"], bank["parallel"], bank["total"]) == (2, 3, 6)
    # The illustrative controller omits its maximum PV operating-current rating.
    assert r["overall"] == "warn"
    assert any(c["name"] == "array_imp" and c["status"] == "warn" for c in r["checks"])


def test_builtin_catalog_reproduces_the_hand_calculated_grid_example():
    catalog = load_catalog()
    inputs = {
        "monthly_consumption_kwh": [300] * 12, "monthly_psh": [5.0] * 12,
        "module": engine_specs(catalog.get("mod-400")),
        "inverter": engine_specs(catalog.get("inv-grid-3k")),
        "self_consumption_fraction": 0.5, "export_allowed": True,
    }
    r = size_gridtied(inputs)
    assert r["array"]["installed_wp"] == 2800
    assert r["balance"]["annual"]["production_kwh"] == pytest.approx(4088)
    # The illustrative inverter omits its maximum MPPT operating voltage.
    assert r["overall"] == "warn"
    assert any(c["name"] == "grid_string_vmp_cold" and c["status"] == "warn"
               for c in r["checks"])
    assert any(c["name"] == "grid_array_isc" and c["status"] == "warn"
               for c in r["checks"])


def test_engine_specs_returns_a_copy():
    catalog = load_catalog()
    specs = engine_specs(catalog.get("mppt-100-30"))
    specs["max_pv_power_w"][24] = 1
    assert catalog.get("mppt-100-30")["specs"]["max_pv_power_w"][24] == 800


# --- validation ---
@pytest.mark.parametrize("item, key", [
    (spec(MODULE, voc=None), "err.equip_field_missing"),
    (spec(MODULE, wp="abc"), "err.equip_field_not_number"),
    (spec(MODULE, wp=5000), "err.equip_field_range"),
    (spec(MODULE, vmp=23.0), "err.equip_vmp_voc"),
    (spec(MODULE, imp=6.5), "err.equip_imp_isc"),
    (spec(MODULE, wp=500), "err.equip_power_mismatch"),
    (spec(MODULE, vpm=18.0), "err.equip_field_unknown"),
    (top(MODULE, data_status="great"), "err.equip_status"),
    (top(MODULE, category="toaster"), "err.equip_category"),
    (top(MODULE, data_status="verified"), "err.equip_verified_needs_datasheet"),
    (top(MODULE, data_status="illustrative", manufacturer="Acme"), "err.equip_illustrative_branded"),
    (top(MODULE, id="Bad Id!"), "err.equip_text_invalid"),
    (spec(BATTERY, chemistry="steam"), "err.equip_chemistry"),
    (spec(BATTERY, voltage_v=36), "err.equip_battery_voltage"),
    (spec(CONTROLLER, vmppt_min=120), "err.equip_mppt_window"),
    (spec(CONTROLLER, battery_voltages=[12, 36]), "err.equip_voltage_list"),
    (spec(CONTROLLER, battery_voltages=[]), "err.equip_voltage_list"),
    (spec(CONTROLLER, max_pv_power_w={"12": 400}), "err.equip_power_table"),
    (spec(CONTROLLER, max_pv_power_w={"12": 400, "24": "x"}), "err.equip_power_table"),
    (spec(INV_OFF, surge_w=1000), "err.equip_surge_below_continuous"),
    (spec(INV_OFF, dc_voltage_v=36), "err.equip_dc_voltage"),
    (spec(INV_GRID, mppt_min_v=700), "err.equip_mppt_window"),
])
def test_invalid_entries_give_a_translatable_error(item, key):
    with pytest.raises(UserError) as info:
        normalize_item(item)
    assert info.value.key == key


def test_legacy_battery_efficiency_is_migrated_as_round_trip_efficiency():
    legacy = copy.deepcopy(BATTERY)
    legacy["specs"]["efficiency"] = legacy["specs"].pop("round_trip_efficiency")
    normalized = normalize_item(legacy)
    assert normalized["specs"]["round_trip_efficiency"] == 0.8
    assert "efficiency" not in normalized["specs"]


def test_battery_efficiency_components_must_match_round_trip_value():
    item = copy.deepcopy(BATTERY)
    item["specs"].update({"charge_efficiency": 0.9, "discharge_efficiency": 0.9,
                          "round_trip_efficiency": 0.8})
    with pytest.raises(UserError) as info:
        normalize_item(item)
    assert info.value.key == "err.equip_battery_efficiency_mismatch"


def test_valid_entries_of_every_category_are_accepted():
    for item in (MODULE, BATTERY, CONTROLLER, INV_OFF, INV_GRID):
        assert normalize_item(item)["id"] == item["id"]


def test_verified_data_needs_a_datasheet_reference():
    item = top(MODULE, data_status="verified", manufacturer="Example Maker",
               model="EX-100", datasheet="Example datasheet v1.2")
    assert normalize_item(item)["datasheet"] == "Example datasheet v1.2"


def test_json_round_trip_restores_integer_voltage_keys():
    item = normalize_item(CONTROLLER)
    assert set(item["specs"]["max_pv_power_w"]) == {12, 24}
    again = normalize_item(json.loads(json.dumps(item)))
    assert again == item
    assert 24 in again["specs"]["max_pv_power_w"]


# --- the catalog object and the loader ---
def test_catalog_lookup_and_filtering():
    catalog = Catalog([normalize_item(MODULE),
                       normalize_item(top(MODULE, id="m2", data_status="illustrative"))])
    assert catalog.get("m2")["data_status"] == "illustrative"
    assert [i["id"] for i in catalog.list("pv_module", statuses=("user_entered",))] == ["m1"]
    with pytest.raises(KeyError):
        catalog.get("missing")


def test_duplicate_ids_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        Catalog([normalize_item(MODULE), normalize_item(MODULE)])


def test_loader_names_the_file_and_item_of_a_bad_entry(tmp_path):
    bad = spec(MODULE, voc=None)
    (tmp_path / "bad.json").write_text(json.dumps([bad]), encoding="utf-8")
    with pytest.raises(ValueError, match=r"bad\.json: item m1: .*voc is missing"):
        load_catalog(tmp_path)


def test_loader_reports_invalid_json(tmp_path):
    (tmp_path / "broken.json").write_text("[ not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_catalog(tmp_path)

def test_extra_entries_extend_a_copy_of_the_catalog():
    base = load_catalog()
    custom = normalize_item(top(MODULE, id="custom-1"))
    extended = base.with_items([custom])
    assert len(extended) == len(base) + 1
    assert extended.get("custom-1")["data_status"] == "user_entered"
    assert len(base) == len(load_catalog())      # the original is untouched
    with pytest.raises(ValueError, match="duplicate"):
        extended.with_items([custom])

def test_illustrative_modules_have_a_series_fuse_rating_that_allows_a_string_fuse():
    for item in load_catalog().list("pv_module"):
        specs = item["specs"]
        assert specs["max_series_fuse_a"] >= 1.5 * specs["isc"], item["id"]