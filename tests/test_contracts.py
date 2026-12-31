import asyncio
import json
from pathlib import Path

import pytest

import web.main as main
from reports.export import results_to_json
from solar.nasa_power import parse_climatology
from solar.resource import manual_resource, parse_pvgis_performance
from solar.service import Provider
from web.forms import DEFAULT_GRID_VALUES, DEFAULT_VALUES
from web.projects import dump_project

FIXTURES = Path(__file__).parent / "fixtures"

RESOURCE = {"source_kind", "provider", "api_version", "database", "plane", "license",
            "latitude", "longitude", "elevation_m", "surface_tilt_deg",
            "surface_orientation_deg", "period", "retrieved_at",
            "monthly_irradiation_kwh_m2", "annual_irradiation_kwh_m2",
            "monthly_psh_h_per_day", "monthly_temperature_c"}
ANALYSIS = {"kind", "values", "requirements", "solar", "result", "selection", "cables",
            "protection", "cable_notes"}
SOLAR_VIEW = {"outcome", "resource", "warnings", "design_month", "design_psh"}
OUTCOME = {"resource", "origin", "is_fallback", "attempts"}
OFFGRID_RESULT = {"assumptions", "load", "pv", "array", "battery", "inverter_required",
                  "controller_required_current_a", "checks", "overall", "system_voltage_v"}
GRID_RESULT = {"assumptions", "consumption", "specific_yield_kwh_per_kwp", "pv", "array",
               "dc_ac_ratio", "production_kwh", "balance", "checks", "overall"}
ARRAY = {"series", "parallel", "total", "installed_wp", "string_voc_cold_v",
         "string_vmp_hot_v", "array_isc_a", "array_imp_a", "temp_coeff_vmp_used",
         "temp_coeff_vmp_source"}
CHECK = {"name", "status", "key", "params", "message"}
SELECTION = {"mode", "items", "statuses", "qualifying", "alternatives", "dod_used",
             "system_voltage_v"}
ITEM = {"id", "category", "name", "manufacturer", "model", "data_status", "datasheet",
        "chemistry"}
CABLES = {"circuits", "settings", "total_loss_w", "overall"}
CIRCUIT = {"name", "kind", "design_current_a", "operating_current_a", "voltage_v",
           "length_m", "max_drop_percent", "by_drop_mm2", "by_current_mm2", "limited_by",
           "section_mm2", "drop_percent", "loss_w", "status"}
PROTECTION = {"devices", "overall", "ratings"}
DEVICE = {"name", "circuit", "count", "min_rating_a", "max_rating_a", "suggested_rating_a",
          "voltage_min_v", "status", "notes"}
EXPORT = {"format", "version", "generated_at_utc", "system_type", "project", "solar",
          "solar_origin", "solar_warnings", "result", "equipment", "cables", "cable_notes",
          "protection"}


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def analysis(monkeypatch, kind):
    resource = parse_pvgis_performance(
        load("synthetic_pvgis_v6_response.json"), latitude=6.37, longitude=2.43, tilt=10,
        orientation=180, database="SARAH-3", retrieved_at="2026-11-05T12:00:00+00:00")
    provider = Provider("PVGIS", lambda lat, lon, tilt, orientation: resource, True)
    monkeypatch.setattr(main, "SOLAR_PROVIDERS", (provider,))
    monkeypatch.setattr(main, "SOLAR_CACHE", None)
    base = DEFAULT_VALUES if kind == "offgrid" else {**DEFAULT_GRID_VALUES, "export_allowed": "yes"}
    values = {**base, "latitude": "6.37", "longitude": "2.43"}
    return asyncio.run(main.analyze(kind, values, "en"))


def test_every_solar_data_set_has_the_same_shape():
    pvgis = parse_pvgis_performance(
        load("synthetic_pvgis_v6_response.json"), latitude=6.37, longitude=2.43, tilt=10,
        orientation=180, database="SARAH-3", retrieved_at="2026-11-05T12:00:00+00:00")
    nasa = parse_climatology(load("synthetic_nasa_power_climatology.json"), latitude=6.37,
                             longitude=2.43, retrieved_at="2026-11-05T12:00:00+00:00")
    for resource in (pvgis, nasa, manual_resource([5.0] * 12)):
        assert set(resource) == RESOURCE


def test_the_offgrid_analysis_keeps_its_shape(monkeypatch):
    a = analysis(monkeypatch, "offgrid")
    assert set(a) == ANALYSIS
    assert set(a["solar"]) == SOLAR_VIEW and set(a["solar"]["outcome"]) == OUTCOME
    r = a["result"]
    assert set(r) == OFFGRID_RESULT and set(r["array"]) == ARRAY
    assert set(r["load"]) == {"daily_wh"} and set(r["pv"]) == {"required_wp", "modules_needed"}
    assert set(r["battery"]) == {"energy_wh", "capacity_ah", "series", "parallel", "total"}
    assert set(r["inverter_required"]) == {"running_w", "continuous_w", "surge_w"}
    assert set(r["assumptions"]) == {"performance_ratio", "controller_efficiency",
                                     "battery_charge_efficiency", "battery_discharge_efficiency",
                                     "inverter_efficiency", "inverter_safety_factor",
                                     "controller_safety_factor", "t_min_c", "t_hot_c",
                                     "battery_round_trip_efficiency", "efficiency_sources", "losses"}
    assert all(set(c) == CHECK for c in r["checks"])
    assert set(a["selection"]) == SELECTION and all(set(i) == ITEM for i in a["selection"]["items"])
    assert set(a["cables"]) == CABLES and all(set(c) == CIRCUIT for c in a["cables"]["circuits"])
    assert set(a["protection"]) == PROTECTION
    assert all(set(d) == DEVICE for d in a["protection"]["devices"])


def test_the_grid_analysis_keeps_its_shape(monkeypatch):
    a = analysis(monkeypatch, "grid")
    assert set(a) == ANALYSIS
    r = a["result"]
    assert set(r) == GRID_RESULT and set(r["array"]) == ARRAY
    assert set(r["balance"]) == {"consumption_kwh", "self_consumed_kwh", "imported_kwh",
                                 "exported_kwh", "not_exported_kwh", "annual"}
    assert set(r["balance"]["annual"]) == {
        "production_kwh", "consumption_kwh", "self_consumed_kwh", "imported_kwh",
        "exported_kwh", "not_exported_kwh", "production_ratio", "self_sufficiency"}
    assert set(r["assumptions"]) == {"performance_ratio", "target_production_ratio", "t_min_c",
                                     "t_hot_c", "self_consumption_fraction",
                                     "export_allowed", "losses"}
    assert all(set(c) == CHECK for c in r["checks"])
    assert len(r["production_kwh"]) == 12


def test_the_results_json_keeps_its_shape(monkeypatch):
    ctx = {**analysis(monkeypatch, "offgrid"), "generated_at": "2026-11-25 10:00"}
    assert set(json.loads(results_to_json(ctx))) == EXPORT


def test_the_project_file_keeps_its_shape():
    assert set(json.loads(dump_project("offgrid", DEFAULT_VALUES))) == {
        "format", "version", "type", "values"}