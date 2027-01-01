import math
import re

from engine.battery import ALLOWED_SYSTEM_VOLTAGES
from engine.errors import UserError

CATEGORIES = ("pv_module", "battery", "charge_controller",
              "inverter_offgrid", "inverter_grid")
STATUSES = ("verified", "illustrative", "user_entered")
CHEMISTRIES = ("lead_acid", "lifepo4", "other")
BATTERY_VOLTAGES = (2, 6, 12, 24, 48)
POWER_TOLERANCE = 0.05        # rated power vs Vmp x Imp
MAX_TEXT = 200
ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")

# (low, high) limits for every numeric specification.
NUMERIC = {
    "pv_module": {
        "required": {"wp": (1, 1000), "voc": (1, 150), "vmp": (1, 150),
                     "isc": (0.1, 40), "imp": (0.1, 40),
                     "temp_coeff_voc": (-0.01, -0.0001)},
        "optional": {"temp_coeff_vmp": (-0.01, -0.0001),  # fraction per deg C
                     "efficiency": (0.05, 0.30), "max_series_fuse_a": (1, 40)},
    },
    "battery": {
        "required": {"voltage_v": (1, 60), "ah": (1, 5000),
                     "max_dod": (0.1, 1)},
        "optional": {"voltage_actual_v": (1, 60), "max_charge_a": (0.1, 5000),
                     "max_discharge_a": (0.1, 5000),
                     "charge_efficiency": (0.5, 1),
                     "discharge_efficiency": (0.5, 1),
                     "round_trip_efficiency": (0.5, 1)},
    },
    "charge_controller": {   # MPPT controllers only
        "required": {"vmax": (5, 1000), "vmppt_min": (5, 1000),
                     "max_pv_isc_a": (1, 500), "max_output_a": (1, 500)},
        "optional": {"efficiency": (0.5, 1), "max_pv_imp_a": (0.1, 500),
                     "vmppt_max": (5, 1000)},
    },
    "inverter_offgrid": {
        "required": {"continuous_w": (50, 100000), "surge_w": (50, 200000),
                     "dc_voltage_v": (12, 48)},
        "optional": {"efficiency": (0.5, 1)},
    },
    "inverter_grid": {
        "required": {"ac_power_w": (100, 1000000), "vmax_dc": (50, 1500),
                     "mppt_min_v": (10, 1500), "max_input_current_a": (1, 500)},
        "optional": {"efficiency": (0.5, 1), "n_mppt": (1, 12), "mppt_max_v": (10, 1500),
                     "max_short_circuit_current_a": (0.1, 500)},
    },
}

# Non-numeric specifications that are also allowed.
EXTRA_KEYS = {
    "battery": {"chemistry"},
    "charge_controller": {"battery_voltages", "max_pv_power_w"},
}


def _text(value, field, required=False):
    if isinstance(value, str):
        value = value.strip()
    if value is None or value == "":
        if required:
            raise UserError("err.equip_field_missing", field=field)
        return None
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise UserError("err.equip_text_invalid", field=field)
    return value


def _number(raw, name, low, high, required):
    value = raw.get(name)
    if value is None:
        if required:
            raise UserError("err.equip_field_missing", field=name)
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise UserError("err.equip_field_not_number", field=name)
    if not low <= value <= high:
        raise UserError("err.equip_field_range", field=name, low=low, high=high)
    return float(value)


def _join(values):
    return ", ".join(str(v) for v in values)


def _check_pv_module(specs, raw):
    if specs["vmp"] >= specs["voc"]:
        raise UserError("err.equip_vmp_voc")
    if specs["imp"] >= specs["isc"]:
        raise UserError("err.equip_imp_isc")
    product = specs["vmp"] * specs["imp"]
    if abs(specs["wp"] - product) > POWER_TOLERANCE * specs["wp"]:
        raise UserError("err.equip_power_mismatch", wp=specs["wp"], product=product)


def _check_battery(specs, raw):
    if raw.get("chemistry") not in CHEMISTRIES:
        raise UserError("err.equip_chemistry", allowed=_join(CHEMISTRIES))
    specs["chemistry"] = raw["chemistry"]
    charge = specs.get("charge_efficiency")
    discharge = specs.get("discharge_efficiency")
    round_trip = specs.get("round_trip_efficiency")
    if charge is not None and discharge is not None and round_trip is not None:
        if not math.isclose(charge * discharge, round_trip, rel_tol=0.005, abs_tol=0.005):
            raise UserError("err.equip_battery_efficiency_mismatch")
    if specs["voltage_v"] not in BATTERY_VOLTAGES:
        raise UserError("err.equip_battery_voltage", allowed=_join(BATTERY_VOLTAGES))


def _check_charge_controller(specs, raw):
    if specs["vmppt_min"] >= specs["vmax"]:
        raise UserError("err.equip_mppt_window")
    mppt_max = specs.get("vmppt_max")
    if mppt_max is not None and not specs["vmppt_min"] < mppt_max <= specs["vmax"]:
        raise UserError("err.equip_mppt_window")
    voltages = raw.get("battery_voltages")
    if (not isinstance(voltages, list) or not voltages
            or any(isinstance(v, bool) or v not in ALLOWED_SYSTEM_VOLTAGES for v in voltages)):
        raise UserError("err.equip_voltage_list", allowed=_join(ALLOWED_SYSTEM_VOLTAGES))
    try:   # JSON turns the integer keys into text: convert them back
        power = {int(k): float(v) for k, v in raw.get("max_pv_power_w").items()}
    except (AttributeError, TypeError, ValueError):
        raise UserError("err.equip_power_table") from None
    supported = sorted({int(v) for v in voltages})
    if set(power) != set(supported) or any(not 1 <= p <= 1_000_000 for p in power.values()):
        raise UserError("err.equip_power_table")
    specs["battery_voltages"] = supported
    specs["max_pv_power_w"] = power


def _check_inverter_offgrid(specs, raw):
    if specs["surge_w"] < specs["continuous_w"]:
        raise UserError("err.equip_surge_below_continuous")
    if specs["dc_voltage_v"] not in ALLOWED_SYSTEM_VOLTAGES:
        raise UserError("err.equip_dc_voltage", allowed=_join(ALLOWED_SYSTEM_VOLTAGES))


def _check_inverter_grid(specs, raw):
    mppt_max = specs.get("mppt_max_v")
    if (specs["mppt_min_v"] >= specs["vmax_dc"]
            or (mppt_max is not None and not specs["mppt_min_v"] < mppt_max <= specs["vmax_dc"])):
        raise UserError("err.equip_mppt_window")


CHECKS = {
    "pv_module": _check_pv_module,
    "battery": _check_battery,
    "charge_controller": _check_charge_controller,
    "inverter_offgrid": _check_inverter_offgrid,
    "inverter_grid": _check_inverter_grid,
}


def _normalize_specs(category, raw):
    if not isinstance(raw, dict):
        raise UserError("err.equip_field_missing", field="specs")
    rules = NUMERIC[category]
    raw = dict(raw)
    if category == "battery" and "efficiency" in raw:
        if "round_trip_efficiency" in raw:
            raise UserError("err.equip_field_unknown", field="efficiency")
        raw["round_trip_efficiency"] = raw.pop("efficiency")
    allowed = set(rules["required"]) | set(rules["optional"]) | EXTRA_KEYS.get(category, set())
    unknown = sorted(str(k) for k in set(raw) - allowed)
    if unknown:
        raise UserError("err.equip_field_unknown", field=unknown[0])
    specs = {}
    for name, (low, high) in rules["required"].items():
        specs[name] = _number(raw, name, low, high, True)
    for name, (low, high) in rules["optional"].items():
        value = _number(raw, name, low, high, False)
        if value is not None:
            specs[name] = value
    CHECKS[category](specs, raw)
    return specs


def normalize_item(raw):
    """Validate one equipment entry and return a clean copy.

    Raises UserError (translatable) for anything wrong, so the same validation
    serves the built-in catalog and equipment typed in by users.
    """
    if not isinstance(raw, dict):
        raise UserError("err.equip_item_invalid")
    category = raw.get("category")
    if category not in CATEGORIES:
        raise UserError("err.equip_category")
    status = raw.get("data_status")
    if status not in STATUSES:
        raise UserError("err.equip_status")
    item_id = _text(raw.get("id"), "id", required=True)
    if not ID_PATTERN.fullmatch(item_id):
        raise UserError("err.equip_text_invalid", field="id")
    name = _text(raw.get("name"), "name", required=True)
    manufacturer = _text(raw.get("manufacturer"), "manufacturer")
    model = _text(raw.get("model"), "model")
    datasheet = _text(raw.get("datasheet"), "datasheet")
    if status == "verified" and not datasheet:
        raise UserError("err.equip_verified_needs_datasheet")
    if status == "illustrative" and (manufacturer or model):
        raise UserError("err.equip_illustrative_branded")
    return {
        "id": item_id, "category": category, "name": name,
        "manufacturer": manufacturer, "model": model,
        "data_status": status, "datasheet": datasheet,
        "specs": _normalize_specs(category, raw.get("specs")),
    }