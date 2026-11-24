from engine.cables import circuit_inputs

# Typical product ranges, NOT a standard list: availability depends on the manufacturer.
STRING_FUSE_RATINGS_A = (1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 16, 20, 25, 30, 32, 40, 50, 63)
DC_DEVICE_RATINGS_A = (2, 4, 6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125,
                       160, 200, 250, 315, 400)
AC_BREAKER_RATINGS_A = (6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125)

STRING_MIN_FACTOR = 1.5    # x module Isc
STRING_MAX_FACTOR = 2.4
ARRAY_MIN_FACTOR = 1.25    # x array Isc
ARRAY_MAX_FACTOR = 2.4
STRINGS_NEEDING_PROTECTION = 3    # one or two strings in parallel need none

DEVICES = {
    "offgrid": ("pv_strings", "pv_array", "controller_battery", "battery_inverter", "ac_output"),
    "grid": ("pv_strings", "pv_array", "ac_output"),
}


def smallest_rating(minimum, ratings):
    """The smallest rating in the list that is at least the minimum (or None)."""
    for rating in ratings:
        if rating >= minimum - 1e-9:
            return rating
    return None


def _note(key, **params):
    return {"key": key, "params": params}


def _device(name, circuit, min_a, max_a, ratings, voltage_min_v, notes,
            *, required=True, count=1):
    rating = smallest_rating(min_a, ratings) if required else None
    if not required:
        status = "not_required"
    elif rating is None:
        status = "fail"
        notes = [*notes, _note("prot.note.above_range", low=round(min_a, 1))]
    elif max_a is not None and rating > max_a + 1e-9:
        status = "fail"
        notes = [*notes, _note("prot.note.no_rating_in_range",
                               low=round(min_a, 1), high=round(max_a, 1))]
    else:
        status = "pass"
    return {
        "name": name, "circuit": circuit, "count": count,
        "min_rating_a": min_a, "max_rating_a": max_a, "suggested_rating_a": rating,
        "voltage_min_v": voltage_min_v, "status": status, "notes": notes,
    }


def size_protection(kind, result, specs, settings):
    """Preliminary protection devices of a sized system ("offgrid" or "grid").

    Returns {"devices", "overall", "ratings"}; ratings maps a circuit name to the rating
    of the device protecting it, so the cable sizing can require Iz >= In.
    """
    module = specs["module"]
    array = result["array"]
    inputs = {name: (design, voltage)
              for name, _kind, design, _operating, voltage
              in circuit_inputs(kind, result, specs, settings)}
    voc_cold = array["string_voc_cold_v"]
    devices = []

    # String fuses: from three strings in parallel.
    isc, parallel = module["isc"], array["parallel"]
    required = parallel >= STRINGS_NEEDING_PROTECTION
    max_a = STRING_MAX_FACTOR * isc
    notes = [_note("prot.note.rule_string")]
    limit = module.get("max_series_fuse_a")
    if limit is None:
        notes.append(_note("prot.note.module_limit_unknown"))
    else:
        max_a = min(max_a, limit)
        notes.append(_note("prot.note.module_limit_applied", limit=limit))
    notes.append(_note("prot.note.voltage_cold"))
    if not required:
        notes = [_note("prot.note.string_not_required", parallel=parallel)]
    devices.append(_device("pv_strings", None, STRING_MIN_FACTOR * isc, max_a,
                           STRING_FUSE_RATINGS_A, voc_cold, notes,
                           required=required, count=parallel))

    # Array protection.
    array_isc = array["array_isc_a"]
    devices.append(_device("pv_array", "pv_array", ARRAY_MIN_FACTOR * array_isc,
                           ARRAY_MAX_FACTOR * array_isc, DC_DEVICE_RATINGS_A, voc_cold,
                           [_note("prot.note.rule_array"), _note("prot.note.voltage_cold")]))

    if kind == "offgrid":
        for name in ("controller_battery", "battery_inverter"):
            design, voltage = inputs[name]
            devices.append(_device(name, name, design, None, DC_DEVICE_RATINGS_A, voltage,
                                   [_note("prot.note.rule_basic"),
                                    _note("prot.note.battery_voltage", voltage=voltage)]))

    design, voltage = inputs["ac_output"]
    devices.append(_device("ac_output", "ac_output", design, None, AC_BREAKER_RATINGS_A,
                           voltage, [_note("prot.note.rule_basic")]))

    return {
        "devices": devices,
        "overall": "fail" if any(d["status"] == "fail" for d in devices) else "pass",
        "ratings": {d["circuit"]: d["suggested_rating_a"] for d in devices
                    if d["circuit"] and d["status"] == "pass"},
    }