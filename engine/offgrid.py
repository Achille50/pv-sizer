from engine.load import total_daily_wh
from engine.pv_array import required_pv_power_wp, modules_needed
from engine.battery import (
    battery_bank_energy_wh,
    battery_bank_capacity_ah,
    battery_configuration,
)
from engine.inverter import inverter_requirements
from engine.charge_controller import mppt_min_current_a
from engine.strings import array_configuration
from engine.compatibility import check_offgrid, overall_status
from engine.validation import validate_offgrid
from engine.losses import performance_ratio_from_losses

DEFAULTS = {
    "performance_ratio": 0.70,
    "battery_efficiency": 0.90,  # fallback when the selected battery has no efficiency value
    "inverter_efficiency": 0.90,  # fallback for the AC-to-DC conversion path
    "inverter_safety_factor": 1.25,
    "controller_safety_factor": 1.25,
    "t_min_c": 10,
    "t_hot_c": 65,
}

REQUIRED_INPUTS = (
    "appliances", "peak_sun_hours", "autonomy_days", "depth_of_discharge",
    "system_voltage_v", "module", "battery", "controller", "inverter",
)


def size_offgrid(inputs):
    """Full off-grid sizing: load -> PV -> battery -> inverter -> controller -> checks."""
    missing = [k for k in REQUIRED_INPUTS if k not in inputs]
    if missing:
        raise ValueError(f"Missing inputs: {', '.join(missing)}")
    validate_offgrid(inputs)
    p = {**DEFAULTS, **inputs}  # new dict: the caller's inputs are not modified
    if "losses" in inputs:
        if "performance_ratio" in inputs:
            raise ValueError("Give either performance_ratio or losses, not both")
        p["performance_ratio"] = performance_ratio_from_losses(inputs["losses"])    
    daily_wh = total_daily_wh(p["appliances"])

    required_wp = required_pv_power_wp(
        daily_wh, p["peak_sun_hours"], p["performance_ratio"]
    )
    n_needed = modules_needed(required_wp, p["module"]["wp"])
    array = array_configuration(
        n_needed, p["module"], p["controller"], p["t_min_c"], p["t_hot_c"]
    )

    # Appliance entries currently represent AC loads. Account for inverter
    # conversion before calculating the energy that must leave the battery.
    battery_efficiency = p["battery"].get("efficiency", p["battery_efficiency"])
    inverter_efficiency = p["inverter"].get("efficiency", p["inverter_efficiency"])
    battery_side_daily_wh = daily_wh / inverter_efficiency
    energy_wh = battery_bank_energy_wh(
        battery_side_daily_wh, p["autonomy_days"], p["depth_of_discharge"],
        battery_efficiency,
    )
    capacity_ah = battery_bank_capacity_ah(energy_wh, p["system_voltage_v"])
    bank = battery_configuration(
        capacity_ah, p["system_voltage_v"],
        p["battery"]["voltage_v"], p["battery"]["ah"],
    )

    inv_req = inverter_requirements(p["appliances"], p["inverter_safety_factor"])
    controller_a = mppt_min_current_a(
        array["installed_wp"], p["system_voltage_v"], p["controller_safety_factor"]
    )

    required = {
        "inverter_continuous_w": inv_req["continuous_w"],
        "inverter_surge_w": inv_req["surge_w"],
        "controller_current_a": controller_a,
        "battery_discharge_current_a": inv_req["continuous_w"] / (
            p["system_voltage_v"] * inverter_efficiency
        ),
    }
    checks = check_offgrid(
        array, p["controller"], p["inverter"], p["battery"], bank,
        required, p["system_voltage_v"]
    )

    return {
        "assumptions": {**{k: p[k] for k in DEFAULTS},
                        "battery_efficiency": battery_efficiency,
                        "inverter_efficiency": inverter_efficiency,
                        **({"losses": dict(inputs["losses"])} if "losses" in inputs else {})},
        "load": {"daily_wh": daily_wh},
        "system_voltage_v": p["system_voltage_v"],
        "pv": {"required_wp": required_wp, "modules_needed": n_needed},
        "array": array,
        "battery": {"energy_wh": energy_wh, "capacity_ah": capacity_ah,
                    "battery_efficiency": battery_efficiency,
                    "inverter_efficiency": inverter_efficiency, **bank},
        "inverter_required": inv_req,
        "controller_required_current_a": controller_a,
        "checks": checks,
        "overall": overall_status(checks),
    }