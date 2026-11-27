import math
import copy

from engine.errors import UserError
from engine.validation import MONTH_NAMES
from web.defaults import (
    ILLUSTRATIVE_MODULE, ILLUSTRATIVE_BATTERY,
    ILLUSTRATIVE_CONTROLLER, ILLUSTRATIVE_INVERTER,
    ILLUSTRATIVE_GRID_MODULE, ILLUSTRATIVE_GRID_INVERTER,
)
from engine.losses import LOSS_NAMES, default_losses, validate_losses
from engine.cables import CIRCUITS, default_cable_settings, validate_cable_settings

MONTHS = MONTH_NAMES
FIELDS = ("name", "watts", "hours", "quantity", "surge")
SOLAR_FIELDS = ("latitude", "longitude", "tilt", "orientation", "manual_solar")
EQUIPMENT_FIELDS = ("equipment_mode", "eq_module", "eq_battery", "eq_controller", "eq_inverter")

# What a freshly added row looks like (quantity and surge pre-filled).
BLANK_ROW = {"name": "", "watts": "", "hours": "", "quantity": "1", "surge": "1"}
def _loss_defaults(kind):
    """Default loss percentages as the form shows them (blank also means default)."""
    return {f"loss_{name}": f"{value * 100:g}" for name, value in default_losses(kind).items()}

def _cable_defaults(kind):
    """Default cable inputs as the form shows them (blank also means default)."""
    d = default_cable_settings(kind)
    fields = {}
    for name in CIRCUITS[kind]:
        fields[f"cable_length_{name}"] = f"{d['lengths_m'][name]:g}"
        fields[f"cable_drop_{name}"] = f"{d['max_drop_percent'][name]:g}"
    fields["cable_density"] = f"{d['current_density_a_mm2']:g}"
    fields["cable_ac_voltage"] = f"{d['ac_voltage_v']:g}"
    return fields


def cable_field_names(kind):
    return list(_cable_defaults(kind))
DEFAULT_VALUES = {
    "project_name": "",
    "peak_sun_hours": "5",   # legacy field: keeps older projects and the reference example working
    "autonomy_days": "2",
    "depth_of_discharge": "50",   # percent
    "system_voltage_v": "24",
    "latitude": "", "longitude": "", "tilt": "", "orientation": "",
    "manual_solar": "", "psh": [""] * 12,
    "equipment_mode": "",
    "eq_module": "", 
    "eq_battery": "", 
    "eq_controller": "", 
    "eq_inverter": "",
    "custom_equipment": "",
    **_loss_defaults("offgrid"),
    **_cable_defaults("offgrid"),
    "rows": [
        {"name": "Fan", "watts": "60", "hours": "5", "quantity": "1", "surge": "1"},
        {"name": "LED lamp", "watts": "9", "hours": "6", "quantity": "4", "surge": "1"},
        {"name": "Fridge", "watts": "100", "hours": "8", "quantity": "1", "surge": "4"},
    ],
}

# What the browser form starts with: a location to fill in, no sun hours to type.
FORM_DEFAULTS = {**copy.deepcopy(DEFAULT_VALUES), "peak_sun_hours": "", "depth_of_discharge": "", "system_voltage_v": ""}


def form_values(form):
    """Raw strings from the submitted form, so they can be shown again after an error.

    The browser sends one list per column (row_name, row_watts, ...); the number
    of rows is the longest list, and shorter lists are padded with empty strings.
    """
    columns = {f: form.getlist(f"row_{f}") for f in FIELDS}
    count = max(len(c) for c in columns.values())
    rows = [
        {f: (columns[f][i] if i < len(columns[f]) else "") for f in FIELDS}
        for i in range(count)
    ]
    return {
        "project_name": form.get("project_name", ""),
        "peak_sun_hours": form.get("peak_sun_hours", ""),
        "autonomy_days": form.get("autonomy_days", ""),
        "depth_of_discharge": form.get("depth_of_discharge", ""),
        "system_voltage_v": form.get("system_voltage_v", ""),
        **{f: form.get(f, "") for f in SOLAR_FIELDS},
        **{f: form.get(f, "") for f in EQUIPMENT_FIELDS},
        "psh": _month_list(form, "psh"),
        "rows": rows or [dict(BLANK_ROW)],   # always show at least one row
        "custom_equipment": form.get("custom_equipment", ""),
        **{f"loss_{n}": form.get(f"loss_{n}", "") for n in LOSS_NAMES["offgrid"]},
        **{n: form.get(n, "") for n in cable_field_names("offgrid")},
    }


def _num(text, key, **params):
    """Text to number (accepts 4,5 as 4.5); raises a translatable error."""
    try:
        value = float(str(text).strip().replace(",", "."))
    except ValueError:
        raise UserError(key, **params) from None
    if not math.isfinite(value):    # "nan", "inf" and "1e999" are not usable numbers
        raise UserError(key, **params)
    return value


parse_number = _num   # public name for other modules

MAX_FORM_ROWS = 100
def _parse_appliances(values):
    if len(values["rows"]) > MAX_FORM_ROWS:
        raise UserError("err.too_many_rows", max=MAX_FORM_ROWS)
    appliances = []
    for n, row in enumerate(values["rows"], start=1):
        # Quantity and surge are pre-filled in new rows, so only these
        # three fields decide whether the row is untouched.
        if not any(str(row[f]).strip() for f in ("name", "watts", "hours")):
            continue
        quantity = _num(row["quantity"] or "1", "err.row_quantity_nan", row=n)
        if quantity != int(quantity):
            raise UserError("err.row_quantity_whole", row=n)
        appliances.append({
            "name": row["name"].strip() or f"Appliance {n}",
            "watts": _num(row["watts"], "err.row_watts_nan", row=n),
            "hours": _num(row["hours"], "err.row_hours_nan", row=n),
            "quantity": int(quantity),
            "surge_factor": _num(row["surge"] or "1", "err.row_surge_nan", row=n),
        })
    if not appliances:
        raise UserError("err.no_appliances")
    return appliances


def build_offgrid_requirements(values, peak_sun_hours):
    """What the project needs, without any equipment.

    depth_of_discharge and system_voltage_v are None when left blank (automatic).
    """
    dod_text = str(values.get("depth_of_discharge") or "").strip()
    voltage_text = str(values.get("system_voltage_v") or "").strip()
    return {
        "appliances": _parse_appliances(values),
        "peak_sun_hours": peak_sun_hours,
        "autonomy_days": _num(values["autonomy_days"], "err.autonomy_nan"),
        "depth_of_discharge": _num(dod_text, "err.dod_nan") / 100 if dod_text else None,
        "system_voltage_v": int(_num(voltage_text, "err.voltage_nan")) if voltage_text else None,
    }


def build_offgrid_inputs(values, peak_sun_hours=None):
    """Requirements plus the illustrative stand-in equipment.

    Kept for the reference examples in the tests; the pages use catalog equipment.
    """
    if peak_sun_hours is None:
        peak_sun_hours = _num(values["peak_sun_hours"], "err.psh_nan")
    requirements = build_offgrid_requirements(values, peak_sun_hours)
    voltage = requirements["system_voltage_v"] or 24
    dod = 0.5 if requirements["depth_of_discharge"] is None else requirements["depth_of_discharge"]
    return {
        **requirements,
        "depth_of_discharge": dod,
        "system_voltage_v": voltage,
        "module": copy.deepcopy(ILLUSTRATIVE_MODULE),
        "battery": copy.deepcopy(ILLUSTRATIVE_BATTERY),
        "controller": copy.deepcopy(ILLUSTRATIVE_CONTROLLER),
        "inverter": {**ILLUSTRATIVE_INVERTER, "dc_voltage_v": voltage},
    }


DEFAULT_GRID_VALUES = {
    "project_name": "",
    "consumption": ["300"] * 12,
    "psh": ["5"] * 12,   # legacy / manual monthly values
    "latitude": "", "longitude": "", "tilt": "", "orientation": "", "manual_solar": "",
    "self_consumption": "50",   # percent
    "export_allowed": "",       # the user must choose
    "equipment_mode": "", 
    "eq_module": "", 
    "eq_battery": "", 
    "eq_controller": "", 
    "eq_inverter": "",
    "custom_equipment": "",
    **_loss_defaults("grid"),
    **_cable_defaults("grid"),
}

GRID_FORM_DEFAULTS = {**copy.deepcopy(DEFAULT_GRID_VALUES), "psh": [""] * 12}


def _month_list(form, name):
    values = form.getlist(name)[:12]
    return values + [""] * (12 - len(values))   # pad missing months


def grid_form_values(form):
    """Raw strings from the grid-connected form."""
    return {
        "project_name": form.get("project_name", ""),
        "consumption": _month_list(form, "consumption"),
        "psh": _month_list(form, "psh"),
        **{f: form.get(f, "") for f in SOLAR_FIELDS},
        "self_consumption": form.get("self_consumption", ""),
        "export_allowed": form.get("export_allowed", ""),
        **{f: form.get(f, "") for f in EQUIPMENT_FIELDS},
        "custom_equipment": form.get("custom_equipment", ""),
        **{f"loss_{n}": form.get(f"loss_{n}", "") for n in LOSS_NAMES["grid"]},
        **{n: form.get(n, "") for n in cable_field_names("grid")},
    }


def build_gridtied_requirements(values, monthly_psh=None):
    """What a grid-connected project needs, without any equipment."""
    if values["export_allowed"] not in ("yes", "no"):
        raise UserError("err.export_required")
    consumption = [_num(v, "err.consumption_nan", month=MONTHS[i])
                   for i, v in enumerate(values["consumption"])]
    if monthly_psh is None:
        monthly_psh = [_num(v, "err.psh_month_nan", month=MONTHS[i])
                       for i, v in enumerate(values["psh"])]
    percent = _num(values["self_consumption"], "err.self_consumption_nan")
    if not 0 <= percent <= 100:
        raise UserError("err.self_consumption_range")
    return {
        "monthly_consumption_kwh": consumption,
        "monthly_psh": monthly_psh,
        "self_consumption_fraction": percent / 100,
        "export_allowed": values["export_allowed"] == "yes",
    }


def build_gridtied_inputs(values, monthly_psh=None):
    """Requirements plus the illustrative stand-in equipment (used by the tests)."""
    return {
        **build_gridtied_requirements(values, monthly_psh),
        "module": copy.deepcopy(ILLUSTRATIVE_GRID_MODULE),
        "inverter": copy.deepcopy(ILLUSTRATIVE_GRID_INVERTER),
    }

def build_losses(values, kind):
    """The loss budget of a project: typed percentages, blank means the default."""
    losses = {}
    for name, default in default_losses(kind).items():
        text = str(values.get(f"loss_{name}", "")).strip()
        losses[name] = default if not text else _num(text, "err.loss_nan", loss=name) / 100
    validate_losses(losses)
    return losses

def build_cable_settings(values, kind):
    """Cable inputs of a project: typed values, blank means the default."""
    defaults = default_cable_settings(kind)

    def read(field, default, key, **params):
        text = str(values.get(field, "")).strip()
        return default if not text else _num(text, key, **params)

    names = CIRCUITS[kind]
    settings = {
        "lengths_m": {n: read(f"cable_length_{n}", defaults["lengths_m"][n],
                              "err.cable_length_nan", circuit=n) for n in names},
        "max_drop_percent": {n: read(f"cable_drop_{n}", defaults["max_drop_percent"][n],
                                     "err.cable_drop_nan", circuit=n) for n in names},
        "current_density_a_mm2": read("cable_density", defaults["current_density_a_mm2"],
                                      "err.cable_density_nan"),
        "ac_voltage_v": read("cable_ac_voltage", defaults["ac_voltage_v"],
                             "err.cable_ac_voltage_nan"),
    }
    validate_cable_settings(kind, settings)
    return settings