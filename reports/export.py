import csv
import io
import json

from engine.validation import MONTH_NAMES

MONTHS = tuple(m.lower() for m in MONTH_NAMES)
CSV_HEADER = ("section", "item", "value", "unit")


def _fmt(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return format(value, ".6g")
    return "" if value is None else str(value)


def export_rows(ctx):
    """The results as (section, item, value, unit) rows with machine-readable names."""
    rows = []

    def add(section, item, value, unit=""):
        rows.append((section, item, _fmt(value), unit))

    kind, result, values = ctx["kind"], ctx["result"], ctx["values"]
    array = result["array"]
    add("summary", "system_type", kind)
    add("summary", "project_name", values.get("project_name", ""))
    add("summary", "generated_at_utc", ctx["generated_at"])
    add("summary", "required_pv_wp", result["pv"]["required_wp"], "Wp")
    add("summary", "modules_needed", result["pv"]["modules_needed"])
    add("summary", "array_modules", array["total"])
    add("summary", "array_series", array["series"])
    add("summary", "array_parallel", array["parallel"])
    add("summary", "array_installed_wp", array["installed_wp"], "Wp")
    add("summary", "performance_ratio", result["assumptions"]["performance_ratio"])
    if kind == "offgrid":
        battery, needs = result["battery"], result["inverter_required"]
        add("summary", "daily_energy_wh", result["load"]["daily_wh"], "Wh/day")
        add("summary", "system_voltage_v", result["system_voltage_v"], "V")
        add("summary", "depth_of_discharge_used", ctx["selection"]["dod_used"])
        add("summary", "battery_energy_wh", battery["energy_wh"], "Wh")
        add("summary", "battery_capacity_ah", battery["capacity_ah"], "Ah")
        add("summary", "battery_count", battery["total"])
        add("summary", "battery_series", battery["series"])
        add("summary", "battery_parallel", battery["parallel"])
        add("summary", "inverter_continuous_w_min", needs["continuous_w"], "W")
        add("summary", "inverter_surge_w_min", needs["surge_w"], "W")
        add("summary", "controller_current_a_min", result["controller_required_current_a"], "A")
    else:
        annual = result["balance"]["annual"]
        add("summary", "annual_consumption_kwh", result["consumption"]["annual_kwh"], "kWh")
        add("summary", "specific_yield_kwh_per_kwp", result["specific_yield_kwh_per_kwp"],
            "kWh/kWp/year")
        add("summary", "dc_ac_ratio", result["dc_ac_ratio"])
        add("summary", "annual_production_kwh", annual["production_kwh"], "kWh")
        add("summary", "annual_self_consumed_kwh", annual["self_consumed_kwh"], "kWh")
        add("summary", "annual_imported_kwh", annual["imported_kwh"], "kWh")
        add("summary", "annual_exported_kwh", annual["exported_kwh"], "kWh")
        add("summary", "self_sufficiency", annual["self_sufficiency"])
        for i, month in enumerate(MONTHS):
            add("monthly", f"production_kwh_{month}", result["production_kwh"][i], "kWh")
            add("monthly", f"consumption_kwh_{month}", result["balance"]["consumption_kwh"][i], "kWh")
    add("summary", "overall_status", result["overall"])

    solar = ctx["solar"]
    resource = solar["resource"]
    for item in ("provider", "database", "source_kind", "plane", "latitude", "longitude",
                 "retrieved_at"):
        add("solar", item, resource.get(item))
    add("solar", "origin", solar["outcome"]["origin"])
    add("solar", "design_psh_h_per_day", solar["design_psh"], "h/day")
    for i, month in enumerate(MONTHS):
        add("solar", f"monthly_psh_{month}", resource["monthly_psh_h_per_day"][i], "h/day")

    for item in ctx["selection"]["items"]:
        add("equipment", item["category"], item["id"])
        add("equipment", f"{item['category']}_data_status", item["data_status"])
    for check in result["checks"]:
        add("checks", check["name"], check["status"])
    for circuit in ctx["cables"]["circuits"]:
        name = circuit["name"]
        add("cables", f"{name}_design_current_a", circuit["design_current_a"], "A")
        add("cables", f"{name}_section_mm2", circuit["section_mm2"], "mm2")
        add("cables", f"{name}_drop_percent", circuit["drop_percent"], "%")
        add("cables", f"{name}_loss_w", circuit["loss_w"], "W")
    for device in ctx["protection"]["devices"]:
        add("protection", f"{device['name']}_rating_a", device["suggested_rating_a"], "A")
        add("protection", f"{device['name']}_status", device["status"])
    return rows


def results_to_csv(ctx):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    writer.writerows(export_rows(ctx))
    return buffer.getvalue()


def results_to_json(ctx):
    payload = {
        "format": "pv-sizer-results",
        "version": 1,
        "generated_at_utc": ctx["generated_at"],
        "system_type": ctx["kind"],
        "project": ctx["values"],
        "solar": ctx["solar"]["resource"],
        "solar_origin": ctx["solar"]["outcome"]["origin"],
        "solar_warnings": ctx["solar"]["warnings"],
        "result": ctx["result"],
        "equipment": ctx["selection"],
        "cables": ctx["cables"],
        "cable_notes": ctx["cable_notes"],
        "protection": ctx["protection"],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, default=str)