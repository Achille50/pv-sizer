import copy

from engine.errors import UserError
from engine.validation import MONTH_NAMES
from web.defaults import (
    ILLUSTRATIVE_MODULE, ILLUSTRATIVE_BATTERY,
    ILLUSTRATIVE_CONTROLLER, ILLUSTRATIVE_INVERTER,
    ILLUSTRATIVE_GRID_MODULE, ILLUSTRATIVE_GRID_INVERTER,
)

MONTHS = MONTH_NAMES
FIELDS = ("name", "watts", "hours", "quantity", "surge")
SOLAR_FIELDS = ("latitude", "longitude", "tilt", "orientation", "manual_solar")

# What a freshly added row looks like (quantity and surge pre-filled).
BLANK_ROW = {"name": "", "watts": "", "hours": "", "quantity": "1", "surge": "1"}

DEFAULT_VALUES = {
    "project_name": "",
    "peak_sun_hours": "5",   # legacy field: keeps older projects and the reference example working
    "autonomy_days": "2",
    "depth_of_discharge": "50",   # percent
    "system_voltage_v": "24",
    "latitude": "", "longitude": "", "tilt": "", "orientation": "",
    "manual_solar": "", "psh": [""] * 12,
    "rows": [
        {"name": "Fan", "watts": "60", "hours": "5", "quantity": "1", "surge": "1"},
        {"name": "LED lamp", "watts": "9", "hours": "6", "quantity": "4", "surge": "1"},
        {"name": "Fridge", "watts": "100", "hours": "8", "quantity": "1", "surge": "4"},
    ],
}

# What the browser form starts with: a location to fill in, no sun hours to type.
FORM_DEFAULTS = {**copy.deepcopy(DEFAULT_VALUES), "peak_sun_hours": ""}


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
        "psh": _month_list(form, "psh"),
        "rows": rows or [dict(BLANK_ROW)],   # always show at least one row
    }


def _num(text, key, **params):
    """Text to number (accepts 4,5 as 4.5); raises a translatable error."""
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        raise UserError(key, **params) from None


parse_number = _num   # public name for other modules


def build_offgrid_inputs(values, peak_sun_hours=None):
    """Turn raw form strings into the dict that size_offgrid() expects.

    peak_sun_hours: the design value from the solar resource. When omitted,
    it is read from the form's legacy field.
    """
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

    system_voltage = int(_num(values["system_voltage_v"], "err.voltage_nan"))
    if peak_sun_hours is None:
        peak_sun_hours = _num(values["peak_sun_hours"], "err.psh_nan")
    return {
        "appliances": appliances,
        "peak_sun_hours": peak_sun_hours,
        "autonomy_days": _num(values["autonomy_days"], "err.autonomy_nan"),
        "depth_of_discharge": _num(values["depth_of_discharge"], "err.dod_nan") / 100,
        "system_voltage_v": system_voltage,
        "module": copy.deepcopy(ILLUSTRATIVE_MODULE),
        "battery": copy.deepcopy(ILLUSTRATIVE_BATTERY),
        "controller": copy.deepcopy(ILLUSTRATIVE_CONTROLLER),
        "inverter": {**ILLUSTRATIVE_INVERTER, "dc_voltage_v": system_voltage},
    }


DEFAULT_GRID_VALUES = {
    "project_name": "",
    "consumption": ["300"] * 12,
    "psh": ["5"] * 12,   # legacy / manual monthly values
    "latitude": "", "longitude": "", "tilt": "", "orientation": "", "manual_solar": "",
    "self_consumption": "50",   # percent
    "export_allowed": "",       # the user must choose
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
    }


def build_gridtied_inputs(values, monthly_psh=None):
    """Turn raw form strings into the dict that size_gridtied() expects.

    monthly_psh: the 12 monthly values from the solar resource. When omitted,
    they are read from the form's monthly fields.
    """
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
        "module": copy.deepcopy(ILLUSTRATIVE_GRID_MODULE),
        "inverter": copy.deepcopy(ILLUSTRATIVE_GRID_INVERTER),
        "self_consumption_fraction": percent / 100,
        "export_allowed": values["export_allowed"] == "yes",
    }