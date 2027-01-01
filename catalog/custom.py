import json

from catalog.schema import normalize_item
from engine.battery import ALLOWED_SYSTEM_VOLTAGES
from engine.errors import UserError

CUSTOM_PREFIX = "custom-"
MAX_ITEMS = 20
MAX_JSON = 60_000

# What the entry form asks for, per category: (specification, unit, scale, required).
# scale 100: the user types a percentage, which is stored as a fraction.
FORM_FIELDS = {
    "pv_module": (
        ("wp", "W", 1, True), ("voc", "V", 1, True), ("vmp", "V", 1, True),
        ("isc", "A", 1, True), ("imp", "A", 1, True),
        ("temp_coeff_voc", "%/°C", 100, True),
        ("temp_coeff_vmp", "%/°C", 100, False), ("efficiency", "%", 100, False),
        ("max_series_fuse_a", "A", 1, False),
    ),
    "battery": (
        ("voltage_v", "V", 1, True), ("ah", "Ah", 1, True),
        ("max_dod", "%", 100, True), ("round_trip_efficiency", "%", 100, True),
    ),
    "charge_controller": (
        ("vmax", "V", 1, True), ("vmppt_min", "V", 1, True),
        ("vmppt_max", "V", 1, False),
        ("max_pv_isc_a", "A", 1, True), ("max_pv_imp_a", "A", 1, False),
        ("max_output_a", "A", 1, True),
    ),
    "inverter_offgrid": (("continuous_w", "W", 1, True), ("surge_w", "W", 1, True)),
    "inverter_grid": (
        ("ac_power_w", "W", 1, True), ("vmax_dc", "V", 1, True),
        ("mppt_min_v", "V", 1, True), ("mppt_max_v", "V", 1, False),
        ("max_input_current_a", "A", 1, True),
        ("max_short_circuit_current_a", "A", 1, False),
        ("n_mppt", "MPPT", 1, False),
    ),
}


def _number(text, field):
    try:
        return float(str(text).strip().replace(",", "."))   # accept 4,5 as 4.5
    except ValueError:
        raise UserError("err.equip_field_not_number", field=field) from None


def _next_id(existing_ids):
    n = 1
    while f"{CUSTOM_PREFIX}{n}" in existing_ids:
        n += 1
    return f"{CUSTOM_PREFIX}{n}"


def build_item(category, fields, existing_ids):
    """A validated user-entered item, built from the raw strings of the entry form.

    fields: name, manufacturer, model, datasheet and spec_* values as text.
    Raises UserError (translatable) for anything missing or impossible.
    """
    if category not in FORM_FIELDS:
        raise UserError("err.equip_choose_category")
    name = str(fields.get("name", "")).strip()
    if not name:
        raise UserError("err.equip_field_missing", field="name")

    specs, scaled = {}, {}
    for spec, _unit, scale, required in FORM_FIELDS[category]:
        text = str(fields.get("spec_" + spec, "")).strip()
        if not text:
            if required:
                raise UserError("err.equip_field_missing", field=spec)
            continue
        specs[spec] = round(_number(text, spec) / scale, 8)
        if scale != 1:
            scaled[spec] = scale

    if category == "battery":
        specs["chemistry"] = str(fields.get("spec_chemistry", ""))
    elif category == "inverter_offgrid":
        specs["dc_voltage_v"] = _number(fields.get("spec_dc_voltage_v", ""), "dc_voltage_v")
    elif category == "charge_controller":
        voltages = [v for v in ALLOWED_SYSTEM_VOLTAGES
                    if fields.get(f"spec_voltage_{v}") == "on"]
        power = {}
        for v in voltages:
            text = str(fields.get(f"spec_pvpower_{v}", "")).strip()
            if not text:
                raise UserError("err.equip_power_table")
            power[str(v)] = _number(text, "max_pv_power_w")
        specs["battery_voltages"] = voltages
        specs["max_pv_power_w"] = power

    raw = {
        "id": _next_id(existing_ids), "category": category, "name": name,
        "manufacturer": fields.get("manufacturer"), "model": fields.get("model"),
        "datasheet": fields.get("datasheet"),
        "data_status": "user_entered", "specs": specs,
    }
    try:
        return normalize_item(raw)
    except UserError as error:
        if error.key == "err.equip_field_range" and error.params["field"] in scaled:
            factor = scaled[error.params["field"]]   # show the bounds in percent
            raise UserError(error.key, field=error.params["field"],
                            low=round(error.params["low"] * factor, 4),
                            high=round(error.params["high"] * factor, 4)) from None
        raise


def load_custom(text):
    """Custom equipment from the text kept in a form or a project file.

    The text is untrusted: every entry is validated again, and its status is
    always forced to user-entered, so it can never pass for verified data.
    """
    if text is None:
        return []
    if not isinstance(text, str) or len(text) > MAX_JSON:
        raise UserError("err.equip_custom_invalid")
    text = text.strip()
    if not text:
        return []
    try:
        raw_items = json.loads(text)
    except ValueError:
        raise UserError("err.equip_custom_invalid") from None
    if not isinstance(raw_items, list) or len(raw_items) > MAX_ITEMS:
        raise UserError("err.equip_custom_invalid")
    items, seen = [], set()
    for raw in raw_items:
        if not isinstance(raw, dict):
            raise UserError("err.equip_custom_invalid")
        item = normalize_item({**raw, "data_status": "user_entered"})
        if not item["id"].startswith(CUSTOM_PREFIX) or item["id"] in seen:
            raise UserError("err.equip_custom_invalid")
        seen.add(item["id"])
        items.append(item)
    return items


def dump_custom(items):
    """The text form of custom equipment (what the form field and project file hold)."""
    return json.dumps(items, sort_keys=True, separators=(",", ":"))