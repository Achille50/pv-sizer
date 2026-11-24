import math

from engine.errors import UserError
from engine.inverter import inverter_dc_current_a

# Standard conductor cross-sections in mm2 (IEC 60228 sizes).
STANDARD_SECTIONS_MM2 = (1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240)

RHO_CU_20C = 0.017241      # ohm mm2/m: resistivity of copper at 20 C (1/58)
ALPHA_CU = 0.00393         # per degC: temperature coefficient of copper
CONDUCTOR_TEMP_C = 70.0    # assumed conductor temperature in operation
PV_CURRENT_FACTOR = 1.25   # design current of PV cables = 1.25 x Isc

MAX_LENGTH_M = 500
MAX_DROP_PERCENT = 10
DENSITY_RANGE = (0.5, 10.0)
AC_VOLTAGE_RANGE = (100, 480)

OFFGRID_CIRCUITS = ("pv_array", "controller_battery", "battery_inverter", "ac_output")
GRID_CIRCUITS = ("pv_array", "ac_output")
CIRCUITS = {"offgrid": OFFGRID_CIRCUITS, "grid": GRID_CIRCUITS}

# Planning placeholders: replace them with the real values of the installation.
DEFAULT_LENGTHS_M = {"pv_array": 10.0, "controller_battery": 2.0,
                     "battery_inverter": 2.0, "ac_output": 15.0}
DEFAULT_DROP_PERCENT = {"pv_array": 2.0, "controller_battery": 1.0,
                        "battery_inverter": 1.0, "ac_output": 3.0}
DEFAULT_DENSITY = 4.0      # A/mm2: conservative guard rail, not a standard value
DEFAULT_AC_VOLTAGE_V = 230.0


def default_cable_settings(kind):
    names = CIRCUITS[kind]
    return {
        "lengths_m": {n: DEFAULT_LENGTHS_M[n] for n in names},
        "max_drop_percent": {n: DEFAULT_DROP_PERCENT[n] for n in names},
        "current_density_a_mm2": DEFAULT_DENSITY,
        "ac_voltage_v": DEFAULT_AC_VOLTAGE_V,
    }


def _is_number(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value))


def validate_cable_settings(kind, settings):
    for name in CIRCUITS[kind]:
        length = settings["lengths_m"][name]
        if not _is_number(length) or not 0 < length <= MAX_LENGTH_M:
            raise UserError("err.cable_length", circuit=name, max=MAX_LENGTH_M)
        drop = settings["max_drop_percent"][name]
        if not _is_number(drop) or not 0 < drop <= MAX_DROP_PERCENT:
            raise UserError("err.cable_drop", circuit=name, max=MAX_DROP_PERCENT)
    low, high = DENSITY_RANGE
    density = settings["current_density_a_mm2"]
    if not _is_number(density) or not low <= density <= high:
        raise UserError("err.cable_density", low=low, high=high)
    low, high = AC_VOLTAGE_RANGE
    voltage = settings["ac_voltage_v"]
    if not _is_number(voltage) or not low <= voltage <= high:
        raise UserError("err.cable_ac_voltage", low=low, high=high)


def copper_resistivity(temp_c=CONDUCTOR_TEMP_C):
    """Resistivity of copper in ohm mm2/m at a conductor temperature."""
    return RHO_CU_20C * (1 + ALPHA_CU * (temp_c - 20))


def loop_resistance_ohm(length_m, section_mm2, temp_c=CONDUCTOR_TEMP_C):
    """Resistance of the out-and-return run (two conductors of the given length)."""
    return 2 * copper_resistivity(temp_c) * length_m / section_mm2


def voltage_drop_percent(current_a, length_m, section_mm2, voltage_v,
                         temp_c=CONDUCTOR_TEMP_C):
    return 100 * current_a * loop_resistance_ohm(length_m, section_mm2, temp_c) / voltage_v


def min_section_for_drop_mm2(current_a, length_m, voltage_v, max_drop_percent,
                             temp_c=CONDUCTOR_TEMP_C):
    allowed_volts = max_drop_percent / 100 * voltage_v
    return 2 * copper_resistivity(temp_c) * length_m * current_a / allowed_volts


def select_section(required_mm2):
    """The smallest standard cross-section that is at least the required one (or None)."""
    for section in STANDARD_SECTIONS_MM2:
        if section >= required_mm2 - 1e-9:
            return section
    return None


def size_circuit(name, kind, design_current_a, operating_current_a, voltage_v,
                 length_m, max_drop_percent, density_a_mm2, temp_c=CONDUCTOR_TEMP_C):
    """Size one cable run.

    design_current_a: the current the cable must be able to carry (for ampacity).
    operating_current_a: the current that causes the voltage drop in normal operation.
    """
    if min(design_current_a, operating_current_a, voltage_v, length_m) <= 0:
        raise ValueError("currents, voltage and length must be > 0")
    by_drop = min_section_for_drop_mm2(operating_current_a, length_m, voltage_v,
                                       max_drop_percent, temp_c)
    by_current = design_current_a / density_a_mm2
    section = select_section(round(max(by_drop, by_current), 6))
    return {
        "name": name, "kind": kind,
        "design_current_a": design_current_a,
        "operating_current_a": operating_current_a,
        "voltage_v": voltage_v, "length_m": length_m,
        "max_drop_percent": max_drop_percent,
        "by_drop_mm2": by_drop, "by_current_mm2": by_current,
        "limited_by": "drop" if by_drop >= by_current else "current",
        "section_mm2": section,
        "drop_percent": (voltage_drop_percent(operating_current_a, length_m, section,
                                              voltage_v, temp_c) if section else None),
        "loss_w": (operating_current_a ** 2 * loop_resistance_ohm(length_m, section, temp_c)
                   if section else None),
        "status": "pass" if section else "fail",
    }


def circuit_inputs(kind, result, specs, settings):
    """(name, kind, design current, operating current, voltage) of every circuit."""
    module, inverter = specs["module"], specs["inverter"]
    array = result["array"]
    imp = module.get("imp", module["isc"])    # without Imp, Isc is a safe stand-in
    circuits = [("pv_array", "dc",
                 PV_CURRENT_FACTOR * array["array_isc_a"],
                 imp * array["parallel"],
                 array["series"] * module["vmp"])]
    ac_voltage = settings["ac_voltage_v"]
    if kind == "offgrid":
        voltage = result["system_voltage_v"]
        battery_current = inverter_dc_current_a(
            inverter["continuous_w"], voltage, inverter.get("efficiency", 0.9))
        ac_current = inverter["continuous_w"] / ac_voltage
        circuits += [
            ("controller_battery", "dc", result["controller_required_current_a"],
             array["installed_wp"] / voltage, voltage),
            ("battery_inverter", "dc", battery_current, battery_current, voltage),
            ("ac_output", "ac", ac_current, ac_current, ac_voltage),
        ]
    else:
        ac_current = inverter["ac_power_w"] / ac_voltage
        circuits.append(("ac_output", "ac", ac_current, ac_current, ac_voltage))
    return circuits


def size_cables(kind, result, specs, settings, device_ratings=None):
    """Size the cables of a sized system ("offgrid" or "grid").

    result: output of size_offgrid / size_gridtied.
    specs: {"module": ..., "inverter": ...} specification dicts of the chosen equipment.
    device_ratings: {circuit name: rating (A) of the protective device}. A cable must carry
    at least the rating of the device that protects it (Iz >= In), so the rating raises
    the design current of that circuit.
    """
    validate_cable_settings(kind, settings)
    ratings = device_ratings or {}
    circuits = [
        size_circuit(name, ckind, max(design, ratings.get(name) or 0), operating, voltage,
                     settings["lengths_m"][name], settings["max_drop_percent"][name],
                     settings["current_density_a_mm2"])
        for name, ckind, design, operating, voltage
        in circuit_inputs(kind, result, specs, settings)
    ]
    return {
        "circuits": circuits,
        "settings": settings,
        "total_loss_w": sum(c["loss_w"] for c in circuits if c["loss_w"] is not None),
        "overall": "fail" if any(c["status"] == "fail" for c in circuits) else "pass",
    }

def cable_notes(cables, losses):
    """Notices that link the cable results to the loss budget."""
    notes = []
    array = next((c for c in cables["circuits"]
                  if c["name"] == "pv_array" and c["drop_percent"] is not None), None)
    budget = (losses or {}).get("dc_wiring")
    if array and budget is not None and array["drop_percent"] > budget * 100 + 1e-9:
        notes.append({"key": "cable.note.dc_wiring",
                      "params": {"drop": round(array["drop_percent"], 2),
                                 "budget": round(budget * 100, 2)}})
    return notes