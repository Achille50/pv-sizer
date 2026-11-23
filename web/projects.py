import json
import re

from web.forms import EQUIPMENT_FIELDS, FIELDS, cable_field_names
from engine.errors import UserError
from catalog.custom import dump_custom, load_custom
from engine.losses import LOSS_NAMES

FORMAT = "pv-sizer-project"
VERSION = 1
MAX_BYTES = 1_000_000
MAX_ROWS = 100
MAX_TEXT = 200


def _text(value):
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise UserError("err.bad_project_file")
    return value


SOLAR_TEXT_FIELDS = ("latitude", "longitude", "tilt", "orientation", "manual_solar")


def _clean_solar(values):
    """Solar-data fields; project files made before this feature do not have them."""
    cleaned = {f: _text(values.get(f, "")) for f in SOLAR_TEXT_FIELDS}
    psh = values.get("psh", [""] * 12)
    if not isinstance(psh, list) or len(psh) != 12:
        raise UserError("err.bad_project_file")
    cleaned["psh"] = [_text(v) for v in psh]
    return cleaned

def _clean_equipment(values):
    cleaned = {f: _text(values.get(f, "")) for f in EQUIPMENT_FIELDS}
    if cleaned["equipment_mode"] not in ("", "auto", "manual"):
        raise UserError("err.bad_project_file")
    try:   # custom equipment is validated again, whatever the file claims
        items = load_custom(values.get("custom_equipment", ""))
    except UserError:
        raise UserError("err.bad_project_file") from None
    cleaned["custom_equipment"] = dump_custom(items) if items else ""
    return cleaned
def _clean_losses(values, kind):
    return {f"loss_{n}": _text(values.get(f"loss_{n}", "")) for n in LOSS_NAMES[kind]}
def _clean_cables(values, kind):
    return {n: _text(values.get(n, "")) for n in cable_field_names(kind)}
def _clean_offgrid(values):
    rows = values["rows"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise UserError("err.bad_project_file")
    return {
        "project_name": _text(values.get("project_name", "")),
        "peak_sun_hours": _text(values["peak_sun_hours"]),
        "autonomy_days": _text(values["autonomy_days"]),
        "depth_of_discharge": _text(values["depth_of_discharge"]),
        "system_voltage_v": _text(values["system_voltage_v"]),
        "rows": [{f: _text(row[f]) for f in FIELDS} for row in rows],
        **_clean_solar(values),
        **_clean_equipment(values),
        **_clean_losses(values, "offgrid"),
        **_clean_cables(values, "offgrid"),
    }


def _clean_grid(values):
    cleaned = {"project_name": _text(values.get("project_name", ""))}
    for key in ("consumption", "psh"):
        column = values[key]
        if not isinstance(column, list) or len(column) != 12:
            raise UserError("err.bad_project_file")
        cleaned[key] = [_text(v) for v in column]
    cleaned["self_consumption"] = _text(values["self_consumption"])
    export = _text(values["export_allowed"])
    if export not in ("", "yes", "no"):
        raise UserError("err.bad_project_file")
    cleaned["export_allowed"] = export
    cleaned.update({f: _text(values.get(f, "")) for f in SOLAR_TEXT_FIELDS})
    cleaned.update(_clean_equipment(values))
    cleaned.update(_clean_losses(values, "grid"))
    cleaned.update(_clean_cables(values, "grid"))
    return cleaned

CLEANERS = {"offgrid": _clean_offgrid, "grid": _clean_grid}


def dump_project(kind, values):
    """Project file content (JSON text) for a form's raw values."""
    return json.dumps(
        {"format": FORMAT, "version": VERSION, "type": kind, "values": values},
        indent=2,
    )


def load_project(raw):
    """Parse and validate an uploaded project file (bytes).

    Returns {"type": ..., "values": ...}; raises ValueError with a friendly message.
    """
    if len(raw) > MAX_BYTES:
        raise UserError("err.project_too_large")
    try:
        data = json.loads(raw.decode("utf-8"))
        if data["format"] != FORMAT or data["version"] != VERSION:
            UserError("err.bad_project_file")
        kind = data["type"]
        if kind not in CLEANERS:
            UserError("err.bad_project_file")
        return {"type": kind, "values": CLEANERS[kind](data["values"])}
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise UserError("err.bad_project_file") from None


def project_filename(name):
    """Safe download file name (without extension) from a project name."""
    return re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "pv-project"