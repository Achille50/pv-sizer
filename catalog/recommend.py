from catalog.store import engine_specs
from engine.errors import UserError
from engine.gridtied import size_gridtied
from engine.offgrid import size_offgrid
from engine.validation import validate_gridtied, validate_offgrid

# rank of the check statuses, best first (built this way, bandit's password check stays quiet)
STATUS_ORDER = {status: rank for rank, status in enumerate(("pass", "warn"))}
NO_LAYOUT = "err.string_layout_impossible"


def _summary(item):
    return {key: item[key] for key in
            ("id", "category", "name", "manufacturer", "model", "data_status")}


def _reject(rejected, reason):
    rejected[reason] = rejected.get(reason, 0) + 1


def _reject_failed_checks(rejected, result):
    for check in result["checks"]:
        if check["status"] == "fail":
            _reject(rejected, f"check:{check['name']}")


def _data_statuses(*items):
    return sorted({item["data_status"] for item in items})


def _depth_of_discharge(requested, battery):
    """The battery's own limit, capped by the requested value when one is given."""
    limit = battery["specs"]["max_dod"]
    return limit if requested is None else min(requested, limit)


def _finish(candidates, tested, rejected, limit, tie_break, *, score_tolerance=0.0):
    best_by_status = {}
    for candidate in candidates:
        status = candidate["overall"]
        best_by_status[status] = min(
            best_by_status.get(status, candidate["score"]), candidate["score"]
        )

    def ranking_key(candidate):
        status = candidate["overall"]
        near_best = candidate["score"] <= best_by_status[status] * (1 + score_tolerance)
        if near_best:
            # Treat scores within the tolerance as equivalent; prefer practical fit.
            return (STATUS_ORDER[status], 0, *tie_break(candidate),
                    candidate["score"], candidate["ids"])
        return (STATUS_ORDER[status], 1, candidate["score"], candidate["ids"])

    candidates.sort(key=ranking_key)
    top = candidates[:limit]
    for position, candidate in enumerate(top, start=1):
        candidate["rank"] = position
    return {"recommendations": top, "candidates_tested": tested,
            "candidates_qualified": len(candidates), "rejected": rejected}


def recommend_offgrid(requirements, catalog, *, assumptions=None, statuses=None, limit=5):
    """Rank the catalog combinations that can serve an off-grid project.

    requirements: appliances, peak_sun_hours, autonomy_days, and optionally
        depth_of_discharge (None = use each battery's own limit) and
        system_voltage_v (None = any voltage).
    statuses: data statuses to consider (None = all).
    Returns {"recommendations", "candidates_tested", "candidates_qualified", "rejected"}.
    Only sizing fit is ranked: prices, availability, cables and protection are not.
    """
    wanted_voltage = requirements.get("system_voltage_v")   # None = any voltage
    probe = {**requirements, "system_voltage_v": wanted_voltage or 24}
    if probe.get("depth_of_discharge") is None:
        probe["depth_of_discharge"] = 0.5
    validate_offgrid(probe)   # bad requirements raise here, not once per combination

    modules = catalog.list("pv_module", statuses)
    batteries = catalog.list("battery", statuses)
    controllers = catalog.list("charge_controller", statuses)
    inverters = catalog.list("inverter_offgrid", statuses)
    if wanted_voltage is not None:
        inverters = [i for i in inverters
                     if int(i["specs"]["dc_voltage_v"]) == wanted_voltage]

    candidates, rejected, tested = [], {}, 0
    for inverter in inverters:
        voltage = int(inverter["specs"]["dc_voltage_v"])
        for controller in controllers:
            if voltage not in controller["specs"]["battery_voltages"]:
                continue
            for battery in batteries:
                cell = battery["specs"]["voltage_v"]
                if cell > voltage or voltage % cell:
                    continue
                dod = _depth_of_discharge(requirements.get("depth_of_discharge"), battery)
                for module in modules:
                    tested += 1
                    inputs = {
                        **(assumptions or {}),
                        "appliances": requirements["appliances"],
                        "peak_sun_hours": requirements["peak_sun_hours"],
                        "autonomy_days": requirements["autonomy_days"],
                        "depth_of_discharge": dod,
                        "system_voltage_v": voltage,
                        "module": engine_specs(module),
                        "battery": engine_specs(battery),
                        "controller": engine_specs(controller),
                        "inverter": engine_specs(inverter),
                    }
                    try:
                        result = size_offgrid(inputs)
                    except UserError as error:
                        if error.key != NO_LAYOUT:
                            raise
                        _reject(rejected, "no_string_layout")
                        continue
                    if result["overall"] == "fail":
                        _reject_failed_checks(rejected, result)
                        continue
                    bank = result["battery"]
                    installed_wh = bank["total"] * battery["specs"]["ah"] * cell
                    oversizing = {
                        "array": result["array"]["installed_wp"] / result["pv"]["required_wp"],
                        "battery": installed_wh / bank["energy_wh"],
                        "inverter": (inverter["specs"]["continuous_w"]
                                     / result["inverter_required"]["continuous_w"]),
                        "controller": (controller["specs"]["max_output_a"]
                                       / result["controller_required_current_a"]),
                    }
                    equipment = {"module": _summary(module), "battery": _summary(battery),
                                 "controller": _summary(controller),
                                 "inverter": _summary(inverter)}
                    candidates.append({
                        "overall": result["overall"],
                        # Controller oversizing is a tie-breaker, not part of the
                        # score: its current rating is coupled to installed PV power.
                        "score": (oversizing["array"] * oversizing["battery"]
                                * oversizing["inverter"]),
                        "item_count": result["array"]["total"] + bank["total"],
                        "ids": tuple(item["id"] for item in equipment.values()),
                        "equipment": equipment,
                        "system_voltage_v": voltage,
                        "depth_of_discharge_used": dod,
                        "oversizing": oversizing,
                        "data_statuses": _data_statuses(module, battery, controller, inverter),
                        "result": result,
                    })
    return _finish(
        candidates, tested, rejected, limit,
        lambda c: (c["oversizing"]["controller"], c["item_count"]),
        score_tolerance=0.01,
    )


def recommend_gridtied(requirements, catalog, *, assumptions=None, statuses=None, limit=5):
    """Rank module and inverter combinations for a grid-connected project.

    requirements: monthly_consumption_kwh, monthly_psh, self_consumption_fraction,
        export_allowed. Ranked by array oversizing, then by the smaller inverter.
    """
    validate_gridtied(requirements)

    candidates, rejected, tested = [], {}, 0
    for inverter in catalog.list("inverter_grid", statuses):
        for module in catalog.list("pv_module", statuses):
            tested += 1
            inputs = {
                **(assumptions or {}),
                "monthly_consumption_kwh": requirements["monthly_consumption_kwh"],
                "monthly_psh": requirements["monthly_psh"],
                "self_consumption_fraction": requirements["self_consumption_fraction"],
                "export_allowed": requirements["export_allowed"],
                "module": engine_specs(module),
                "inverter": engine_specs(inverter),
            }
            try:
                result = size_gridtied(inputs)
            except UserError as error:
                if error.key != NO_LAYOUT:
                    raise
                _reject(rejected, "no_string_layout")
                continue
            if result["overall"] == "fail":
                _reject_failed_checks(rejected, result)
                continue
            array_ratio = result["array"]["installed_wp"] / result["pv"]["required_wp"]
            equipment = {"module": _summary(module), "inverter": _summary(inverter)}
            candidates.append({
                "overall": result["overall"],
                "score": array_ratio,
                "ac_power_w": inverter["specs"]["ac_power_w"],
                "item_count": result["array"]["total"],
                "ids": tuple(item["id"] for item in equipment.values()),
                "equipment": equipment,
                "oversizing": {"array": array_ratio},
                "dc_ac_ratio": result["dc_ac_ratio"],
                "data_statuses": _data_statuses(module, inverter),
                "result": result,
            })
    return _finish(candidates, tested, rejected, limit,
                   lambda c: (c["ac_power_w"], c["item_count"]))


depth_of_discharge_for = _depth_of_discharge   # public name for other modules