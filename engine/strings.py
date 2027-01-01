import math
from engine.errors import UserError

def voc_at_temperature(voc_stc_v, temp_coeff_per_c, cell_temp_c):
    """Module Voc at a given cell temperature, in V.

    temp_coeff_per_c: fraction per deg C (e.g. -0.003), not percent.
    """
    if voc_stc_v <= 0:
        raise ValueError("Voc must be > 0")
    if not -0.01 <= temp_coeff_per_c < 0:
        raise ValueError(
            "Temperature coefficient must be a negative fraction per deg C, "
            "e.g. -0.003 (not -0.3)"
        )
    return voc_stc_v * (1 + temp_coeff_per_c * (cell_temp_c - 25))


def series_limits(module, controller, t_min_c=10, t_hot_c=65):
    """Allowed number of modules in series for one string.

    module: dict with voc, vmp, temp_coeff_voc, and optional temp_coeff_vmp
    controller: vmax (absolute max PV input V), vmppt_min and optional vmppt_max (MPPT range)
    If temp_coeff_vmp is absent, use the documented -0.4%/°C fallback assumption.
    """
    if controller["vmax"] <= 0 or controller["vmppt_min"] <= 0:
        raise ValueError("Controller voltage limits must be > 0")
    voc_coeff = module["temp_coeff_voc"]
    # Conservative fallback when manufacturer Vmp temperature data is absent.
    vmp_coeff = module.get("temp_coeff_vmp", -0.004)
    voc_cold = voc_at_temperature(module["voc"], voc_coeff, t_min_c)
    vmp_hot = module["vmp"] * (1 + vmp_coeff * (t_hot_c - 25))
    vmp_cold = module["vmp"] * (1 + vmp_coeff * (t_min_c - 25))
    if vmp_hot <= 0 or vmp_cold <= 0:
        raise ValueError("Vmp at hot temperature is not positive; check inputs")
    max_series = math.floor(round(controller["vmax"] / voc_cold, 6))
    mppt_max = controller.get("vmppt_max")
    if mppt_max is not None:
        max_series = min(max_series, math.floor(round(mppt_max / vmp_cold, 6)))
    min_series = max(1, math.ceil(round(controller["vmppt_min"] / vmp_hot, 6)))
    return {
        "voc_cold_v": voc_cold,
        "vmp_hot_v": vmp_hot,
        "vmp_cold_v": vmp_cold,
        "temp_coeff_vmp_used": vmp_coeff,
        "temp_coeff_vmp_source": "equipment_entry" if "temp_coeff_vmp" in module else "conservative_assumption",
        "min_series": min_series,
        "max_series": max_series,
    }


def array_configuration(modules_needed, module, controller, t_min_c=10, t_hot_c=65):
    """Pick series/parallel layout with the fewest total modules."""
    if modules_needed < 1:
        raise ValueError("Modules needed must be >= 1")
    lim = series_limits(module, controller, t_min_c, t_hot_c)
    if lim["max_series"] < lim["min_series"]:
        raise UserError("err.string_layout_impossible")
    best = None
    for series in range(lim["min_series"], lim["max_series"] + 1):
        parallel = math.ceil(round(modules_needed / series, 6))
        total = series * parallel
        if best is None or total < best[2] or (total == best[2] and series > best[0]):
            best = (series, parallel, total)
    series, parallel, total = best
    return {
        "series": series,
        "parallel": parallel,
        "total": total,
        "installed_wp": total * module["wp"],
        "string_voc_cold_v": series * lim["voc_cold_v"],
        "string_vmp_hot_v": series * lim["vmp_hot_v"],
        "string_vmp_cold_v": series * lim["vmp_cold_v"],
        "temp_coeff_vmp_used": lim["temp_coeff_vmp_used"],
        "temp_coeff_vmp_source": lim["temp_coeff_vmp_source"],
        "array_isc_a": parallel * module["isc"],
        "array_imp_a": parallel * module["imp"],
    }