import copy

from web.defaults import (
    ILLUSTRATIVE_MODULE, ILLUSTRATIVE_BATTERY,
    ILLUSTRATIVE_CONTROLLER, ILLUSTRATIVE_INVERTER,
)

FIELDS = ("name", "watts", "hours", "quantity", "surge")

# What a freshly added row looks like (quantity and surge pre-filled).
BLANK_ROW = {"name": "", "watts": "", "hours": "", "quantity": "1", "surge": "1"}

DEFAULT_VALUES = {
    "peak_sun_hours": "5",
    "autonomy_days": "2",
    "depth_of_discharge": "50",   # percent
    "system_voltage_v": "24",
    "rows": [
        {"name": "Fan", "watts": "60", "hours": "5", "quantity": "1", "surge": "1"},
        {"name": "LED lamp", "watts": "9", "hours": "6", "quantity": "4", "surge": "1"},
        {"name": "Fridge", "watts": "100", "hours": "8", "quantity": "1", "surge": "4"},
    ],
}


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
        "peak_sun_hours": form.get("peak_sun_hours", ""),
        "autonomy_days": form.get("autonomy_days", ""),
        "depth_of_discharge": form.get("depth_of_discharge", ""),
        "system_voltage_v": form.get("system_voltage_v", ""),
        "rows": rows or [dict(BLANK_ROW)],   # always show at least one row
    }


def _num(text, label):
    try:
        return float(str(text).strip().replace(",", "."))   # accept 4,5 as 4.5
    except ValueError:
        raise ValueError(f"{label} must be a number")


def build_offgrid_inputs(values):
    """Turn raw form strings into the dict that size_offgrid() expects."""
    appliances = []
    for n, row in enumerate(values["rows"], start=1):
        # Quantity and surge are pre-filled in new rows, so only these
        # three fields decide whether the row is untouched.
        if not any(str(row[f]).strip() for f in ("name", "watts", "hours")):
            continue
        quantity = _num(row["quantity"] or "1", f"Row {n}: quantity")
        if quantity != int(quantity):
            raise ValueError(f"Row {n}: quantity must be a whole number")
        appliances.append({
            "name": row["name"].strip() or f"Appliance {n}",
            "watts": _num(row["watts"], f"Row {n}: watts"),
            "hours": _num(row["hours"], f"Row {n}: hours per day"),
            "quantity": int(quantity),
            "surge_factor": _num(row["surge"] or "1", f"Row {n}: surge factor"),
        })
    if not appliances:
        raise ValueError("Add at least one appliance")

    system_voltage = int(_num(values["system_voltage_v"], "System voltage"))
    return {
        "appliances": appliances,
        "peak_sun_hours": _num(values["peak_sun_hours"], "Peak sun hours"),
        "autonomy_days": _num(values["autonomy_days"], "Autonomy days"),
        "depth_of_discharge": _num(values["depth_of_discharge"], "Depth of discharge") / 100,
        "system_voltage_v": system_voltage,
        "module": copy.deepcopy(ILLUSTRATIVE_MODULE),
        "battery": copy.deepcopy(ILLUSTRATIVE_BATTERY),
        "controller": copy.deepcopy(ILLUSTRATIVE_CONTROLLER),
        "inverter": {**ILLUSTRATIVE_INVERTER, "dc_voltage_v": system_voltage},
    }