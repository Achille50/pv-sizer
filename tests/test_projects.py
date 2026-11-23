import copy
import json
import pytest
from web.forms import DEFAULT_VALUES, DEFAULT_GRID_VALUES, BLANK_ROW
from web.projects import (dump_project, load_project, project_filename,
                          FORMAT, VERSION, MAX_BYTES, MAX_ROWS)
from engine.errors import UserError
from catalog.custom import build_item, dump_custom

def make(kind, values):
    return json.dumps({"format": FORMAT, "version": VERSION,
                       "type": kind, "values": values}).encode("utf-8")


def test_offgrid_round_trip():
    values = {**DEFAULT_VALUES, "project_name": "Village clinic"}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["type"] == "offgrid"
    assert project["values"] == values


def test_grid_round_trip():
    values = {**DEFAULT_GRID_VALUES, "export_allowed": "yes"}
    project = load_project(dump_project("grid", values).encode("utf-8"))
    assert project["type"] == "grid"
    assert project["values"] == values


def test_rejects_text_that_is_not_json():
    with pytest.raises(ValueError, match="not a valid"):
        load_project(b"hello")


def test_rejects_wrong_format():
    with pytest.raises(ValueError, match="not a valid"):
        load_project(json.dumps({"format": "other"}).encode("utf-8"))


def test_rejects_wrong_number_of_months():
    values = {**DEFAULT_GRID_VALUES, "consumption": ["300"] * 11}
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("grid", values))


def test_rejects_unknown_export_value():
    values = {**DEFAULT_GRID_VALUES, "export_allowed": "maybe"}
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("grid", values))


def test_rejects_non_text_values():
    rows = copy.deepcopy(DEFAULT_VALUES["rows"])
    rows[0]["watts"] = 60   # a number, not a string
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("offgrid", {**DEFAULT_VALUES, "rows": rows}))


def test_rejects_too_many_rows():
    rows = [dict(BLANK_ROW)] * (MAX_ROWS + 1)
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("offgrid", {**DEFAULT_VALUES, "rows": rows}))


def test_rejects_huge_file():
    with pytest.raises(ValueError, match="too large"):
        load_project(b" " * (MAX_BYTES + 1))


def test_filename_is_made_safe():
    assert project_filename("Village clinic!") == "Village-clinic"
    assert project_filename("") == "pv-project"
    assert "/" not in project_filename("../../etc")

def test_solar_fields_round_trip():
    values = {**DEFAULT_VALUES, "latitude": "6.37", "longitude": "2.43",
              "manual_solar": "on", "psh": ["4.5"] * 12}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["values"] == values


def test_old_project_files_without_solar_fields_still_load():
    new_keys = ("latitude", "longitude", "tilt", "orientation", "manual_solar", "psh")
    old = {k: v for k, v in DEFAULT_VALUES.items() if k not in new_keys}
    project = load_project(make("offgrid", old))
    assert project["values"]["latitude"] == ""
    assert project["values"]["psh"] == [""] * 12

def test_equipment_fields_round_trip():
    values = {**DEFAULT_VALUES, "equipment_mode": "manual", "eq_module": "mod-100",
              "eq_battery": "bat-lead-12-100", "eq_controller": "mppt-100-30",
              "eq_inverter": "inv-off-1500-24"}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["values"] == values


def test_unknown_equipment_mode_is_rejected():
    with pytest.raises(UserError):
        load_project(make("offgrid", {**DEFAULT_VALUES, "equipment_mode": "magic"}))

CUSTOM_TEXT = dump_custom([build_item("pv_module", {
    "name": "Test 100 Wp", "spec_wp": "100", "spec_voc": "22", "spec_vmp": "18",
    "spec_isc": "6", "spec_imp": "5.55", "spec_temp_coeff_voc": "-0.3"}, set())])


def test_custom_equipment_round_trips_in_project_files():
    values = {**DEFAULT_VALUES, "custom_equipment": CUSTOM_TEXT}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["values"]["custom_equipment"] == CUSTOM_TEXT


@pytest.mark.parametrize("bad", ["{ not json", "[1]"])
def test_tampered_custom_equipment_in_a_project_file_is_rejected(bad):
    with pytest.raises(UserError) as info:
        load_project(make("offgrid", {**DEFAULT_VALUES, "custom_equipment": bad}))
    assert info.value.key == "err.bad_project_file"

def test_loss_fields_round_trip_and_older_files_still_load():
    values = {**DEFAULT_VALUES, "loss_soiling": "4,5"}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["values"]["loss_soiling"] == "4,5"
    old = {k: v for k, v in DEFAULT_VALUES.items() if not k.startswith("loss_")}
    assert load_project(make("offgrid", old))["values"]["loss_soiling"] == ""
    old_grid = {k: v for k, v in DEFAULT_GRID_VALUES.items() if not k.startswith("loss_")}
    assert load_project(make("grid", old_grid))["values"]["loss_temperature"] == ""

def test_cable_fields_round_trip_and_older_files_still_load():
    values = {**DEFAULT_VALUES, "cable_length_pv_array": "12,5"}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["values"]["cable_length_pv_array"] == "12,5"
    old = {k: v for k, v in DEFAULT_VALUES.items() if not k.startswith("cable_")}
    assert load_project(make("offgrid", old))["values"]["cable_length_pv_array"] == ""
    old_grid = {k: v for k, v in DEFAULT_GRID_VALUES.items() if not k.startswith("cable_")}
    assert load_project(make("grid", old_grid))["values"]["cable_length_ac_output"] == ""