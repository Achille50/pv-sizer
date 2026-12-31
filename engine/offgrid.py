import math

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
from engine.errors import UserError
from engine.validation import validate_offgrid
from engine.losses import performance_ratio_from_losses

DEFAULTS = {
    # Array-side performance ratio; excludes controller, battery and inverter losses.
    "performance_ratio": 0.831349,  # product of the default array-side loss budget
    # Explicit engineering assumptions used only when equipment data is unavailable.
    "controller_efficiency": 0.97,
    "battery_charge_efficiency": 0.95,
    "battery_discharge_efficiency": 0.95,
    "inverter_efficiency": 0.90,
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
    """Size an off-grid system along the PV -> controller -> battery -> inverter path."""
    missing = [k for k in REQUIRED_INPUTS if k not in inputs]
    if missing:
        raise ValueError(f"Missing inputs: {', '.join(missing)}")
    validate_offgrid(inputs)
    system_voltage = inputs["system_voltage_v"]
    battery_voltage = inputs["battery"].get("voltage_v")
    if (isinstance(battery_voltage, (int, float))
            and (battery_voltage <= 0 or system_voltage % battery_voltage != 0)):
        raise UserError("err.equip_battery_voltage_mismatch",
                        cell=battery_voltage, voltage=system_voltage)
    p = {**DEFAULTS, **inputs}  # new dict: the caller's inputs are not modified
    if "losses" in inputs:
        if "performance_ratio" in inputs:
            raise ValueError("Give either performance_ratio or losses, not both")
        separate_stages = {"charge_controller", "controller", "battery", "inverter"}
        duplicated = sorted(separate_stages.intersection(inputs["losses"]))
        if duplicated:
            raise ValueError(
                "Off-grid losses must be array-side only; model these stages separately: "
                + ", ".join(duplicated)
            )
        p["performance_ratio"] = performance_ratio_from_losses(inputs["losses"])
    daily_wh = total_daily_wh(p["appliances"])

    controller_efficiency = p["controller"].get(
        "efficiency", p["controller_efficiency"]
    )
    battery_charge_spec = p["battery"].get("charge_efficiency")
    battery_discharge_spec = p["battery"].get("discharge_efficiency")
    inverter_efficiency = p["inverter"].get(
        "efficiency", p["inverter_efficiency"]
    )
    if ("efficiency" in p["battery"]
            and "round_trip_efficiency" in p["battery"]):
        raise ValueError("Use either legacy battery efficiency or round_trip_efficiency, not both")
    # Older saved projects may still use "efficiency"; interpret it as RTE only.
    battery_round_trip_spec = p["battery"].get(
        "round_trip_efficiency", p["battery"].get("efficiency")
    )

    # RTE is the product of charge and discharge efficiency. If only RTE is
    # known, retain an explicit discharge assumption and derive charge efficiency.
    if battery_charge_spec is not None and battery_discharge_spec is not None:
        battery_charge_efficiency = battery_charge_spec
        battery_discharge_efficiency = battery_discharge_spec
    elif battery_round_trip_spec is not None:
        if battery_charge_spec is not None:
            battery_charge_efficiency = battery_charge_spec
            battery_discharge_efficiency = battery_round_trip_spec / battery_charge_efficiency
        else:
            battery_discharge_efficiency = (
                battery_discharge_spec if battery_discharge_spec is not None
                else p["battery_discharge_efficiency"]
            )
            battery_charge_efficiency = battery_round_trip_spec / battery_discharge_efficiency
    else:
        battery_charge_efficiency = (
            battery_charge_spec if battery_charge_spec is not None
            else p["battery_charge_efficiency"]
        )
        battery_discharge_efficiency = (
            battery_discharge_spec if battery_discharge_spec is not None
            else p["battery_discharge_efficiency"]
        )

    battery_round_trip_efficiency = (
        battery_charge_efficiency * battery_discharge_efficiency
    )
    if (battery_round_trip_spec is not None
            and battery_charge_spec is not None
            and battery_discharge_spec is not None
            and not math.isclose(
                battery_round_trip_efficiency, battery_round_trip_spec,
                rel_tol=0.005, abs_tol=0.005
            )):
        raise ValueError("Battery charge and discharge efficiencies do not match RTE")

    efficiencies = {
        "controller_efficiency": controller_efficiency,
        "battery_charge_efficiency": battery_charge_efficiency,
        "battery_discharge_efficiency": battery_discharge_efficiency,
        "battery_round_trip_efficiency": battery_round_trip_efficiency,
        "inverter_efficiency": inverter_efficiency,
    }
    for name, value in efficiencies.items():
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not 0 < value <= 1 or not math.isfinite(value)):
            raise ValueError(f"{name} must be a finite value in the range (0, 1]")

    # AC load energy must pass through each stage exactly once:
    # PV array -> controller -> battery charge -> battery discharge -> inverter.
    total_path_efficiency = (
        p["performance_ratio"]
        * controller_efficiency
        * battery_charge_efficiency
        * battery_discharge_efficiency
        * inverter_efficiency
    )
    required_wp = required_pv_power_wp(
        daily_wh, p["peak_sun_hours"], total_path_efficiency
    )
    n_needed = modules_needed(required_wp, p["module"]["wp"])
    array = array_configuration(
        n_needed, p["module"], p["controller"], p["t_min_c"], p["t_hot_c"]
    )

    # Battery capacity is based on the discharge path from stored energy to AC load.
    energy_wh = battery_bank_energy_wh(
        daily_wh, p["autonomy_days"], p["depth_of_discharge"],
        battery_discharge_efficiency * inverter_efficiency,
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

    # Controller sizing current includes the design safety factor. Battery
    # charging current is estimated separately: use nominal system voltage
    # (a conservative upper bound versus actual charging voltage), apply
    # controller efficiency, and cap output at the controller's current rating.
    # The sizing safety factor is not actual charging current.
    estimated_charge_current_a = min(
        array["installed_wp"] * controller_efficiency / p["system_voltage_v"],
        p["controller"]["max_output_a"],
    )
    required = {
        "inverter_continuous_w": inv_req["continuous_w"],
        "inverter_surge_w": inv_req["surge_w"],
        "controller_current_a": controller_a,
        "controller_available_charge_current_a": estimated_charge_current_a,
        "battery_discharge_current_a": inv_req["continuous_w"] / (
            p["system_voltage_v"] * inverter_efficiency
        ),
    }
    checks = check_offgrid(
        array, p["controller"], p["inverter"], p["battery"], bank,
        required, p["system_voltage_v"]
    )

    return {
        "assumptions": {
            **{k: p[k] for k in DEFAULTS},
            "controller_efficiency": controller_efficiency,
            "battery_charge_efficiency": battery_charge_efficiency,
            "battery_discharge_efficiency": battery_discharge_efficiency,
            "inverter_efficiency": inverter_efficiency,
            "battery_round_trip_efficiency": battery_round_trip_efficiency,
            "efficiency_sources": {
                "controller": "equipment_entry" if "efficiency" in p["controller"] else "assumption",
                "battery_charge": (
                    "equipment_entry" if battery_charge_spec is not None
                    else "derived_from_rte" if battery_round_trip_spec is not None
                    else "assumption"
                ),
                "battery_discharge": (
                    "equipment_entry" if battery_discharge_spec is not None
                    else "assumption" if battery_round_trip_spec is None
                    else "derived_from_rte" if battery_charge_spec is not None
                    else "assumption"
                ),
                "battery_round_trip": (
                    "equipment_entry" if battery_round_trip_spec is not None
                    else "calculated_from_components"
                ),
                "inverter": "equipment_entry" if "efficiency" in p["inverter"] else "assumption",
            },
            **({"losses": dict(inputs["losses"])} if "losses" in inputs else {}),
        },
        "load": {"daily_wh": daily_wh},
        "system_voltage_v": p["system_voltage_v"],
        "pv": {"required_wp": required_wp, "modules_needed": n_needed},
        "array": array,
        "battery": {"energy_wh": energy_wh, "capacity_ah": capacity_ah,
                    **bank},
        "inverter_required": inv_req,
        "controller_required_current_a": controller_a,
        "checks": checks,
        "overall": overall_status(checks),
    }