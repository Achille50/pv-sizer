from engine.production import specific_yield_kwh_per_kwp, monthly_production_kwh
from engine.pv_array import modules_needed
from engine.strings import array_configuration
from engine.compatibility import check_gridtied, overall_status
from engine.validation import validate_gridtied
from engine.losses import performance_ratio_from_losses

DEFAULTS = {
    "performance_ratio": 0.80,
    "target_production_ratio": 1.0,
    "t_min_c": 10,
    "t_hot_c": 65,
}

REQUIRED_INPUTS = (
    "monthly_consumption_kwh", "monthly_psh", "module", "inverter",
    "self_consumption_fraction", "export_allowed",
)


def required_array_wp(annual_consumption_kwh, specific_yield, target_production_ratio=1.0):
    """Array power (Wp) that produces target_ratio x annual consumption."""
    if annual_consumption_kwh <= 0 or specific_yield <= 0 or target_production_ratio <= 0:
        raise ValueError("Consumption, yield and target ratio must be > 0")
    return annual_consumption_kwh * target_production_ratio / specific_yield * 1000


def energy_balance(production_kwh, consumption_kwh, self_consumption_fraction, export_allowed):
    """Monthly and annual balance between production and consumption, in kWh."""
    if len(production_kwh) != 12 or len(consumption_kwh) != 12:
        raise ValueError("Production and consumption need 12 monthly values")
    if not 0 <= self_consumption_fraction <= 1:
        raise ValueError("Self-consumption fraction must be between 0 and 1")
    if any(c < 0 for c in consumption_kwh) or sum(consumption_kwh) <= 0:
        raise ValueError("Consumption must be >= 0 and not all zero")

    self_used, imported, surplus = [], [], []
    for prod, cons in zip(production_kwh, consumption_kwh):
        used = min(prod * self_consumption_fraction, cons)
        self_used.append(used)
        imported.append(cons - used)
        surplus.append(prod - used)
    exported = surplus if export_allowed else [0.0] * 12
    not_exported = [s - e for s, e in zip(surplus, exported)]

    total_prod = sum(production_kwh)
    total_cons = sum(consumption_kwh)
    return {
        "consumption_kwh": list(consumption_kwh),
        "self_consumed_kwh": self_used,
        "imported_kwh": imported,
        "exported_kwh": exported,
        "not_exported_kwh": not_exported,
        "annual": {
            "production_kwh": total_prod,
            "consumption_kwh": total_cons,
            "self_consumed_kwh": sum(self_used),
            "imported_kwh": sum(imported),
            "exported_kwh": sum(exported),
            "not_exported_kwh": sum(not_exported),
            "production_ratio": total_prod / total_cons,
            "self_sufficiency": sum(self_used) / total_cons,
        },
    }


def size_gridtied(inputs):
    """Full grid-connected sizing: consumption -> array -> production -> balance -> checks."""
    missing = [k for k in REQUIRED_INPUTS if k not in inputs]
    if missing:
        raise ValueError(f"Missing inputs: {', '.join(missing)}")
    validate_gridtied(inputs)
    p = {**DEFAULTS, **inputs}
    inv = p["inverter"]
    if "losses" in inputs:
        if "performance_ratio" in inputs:
            raise ValueError("Give either performance_ratio or losses, not both")
        p["performance_ratio"] = performance_ratio_from_losses(inputs["losses"])

    annual_kwh = sum(p["monthly_consumption_kwh"])
    yield_kwh = specific_yield_kwh_per_kwp(p["monthly_psh"], p["performance_ratio"])
    required_wp = required_array_wp(annual_kwh, yield_kwh, p["target_production_ratio"])
    n_needed = modules_needed(required_wp, p["module"]["wp"])

    # array_configuration expects 'vmax' and 'vmppt_min'; map the inverter's names
    limits = {"vmax": inv["vmax_dc"], "vmppt_min": inv["mppt_min_v"]}
    if inv.get("mppt_max_v") is not None:
        limits["vmppt_max"] = inv["mppt_max_v"]
    array = array_configuration(n_needed, p["module"], limits, p["t_min_c"], p["t_hot_c"])

    production = monthly_production_kwh(
        array["installed_wp"] / 1000, p["monthly_psh"], p["performance_ratio"]
    )
    balance = energy_balance(
        production, p["monthly_consumption_kwh"],
        p["self_consumption_fraction"], p["export_allowed"],
    )
    checks = check_gridtied(array, inv, balance)

    return {
        "assumptions": {
            **{k: p[k] for k in DEFAULTS},
            "self_consumption_fraction": p["self_consumption_fraction"],
            "export_allowed": p["export_allowed"],
            **({"losses": dict(inputs["losses"])} if "losses" in inputs else {}),           
        },
        "consumption": {"annual_kwh": annual_kwh},
        "specific_yield_kwh_per_kwp": yield_kwh,
        "pv": {"required_wp": required_wp, "modules_needed": n_needed},
        "array": array,
        "dc_ac_ratio": array["installed_wp"] / inv["ac_power_w"],
        "production_kwh": production,
        "balance": balance,
        "checks": checks,
        "overall": overall_status(checks),
    }

