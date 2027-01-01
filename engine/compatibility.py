from engine.messages import MESSAGES

DC_AC_RATIO_RANGE = (0.8, 1.3)  # rule of thumb, to be made editable


def _result(name, status, key, params):
    return {
        "name": name,
        "status": status,
        "key": key,          # translation key
        "params": params,    # values for the message placeholders
        "message": MESSAGES[key].format(**params),   # English text
    }


def _check(name, ok, params, bad_status="fail", base=None):
    base = base or name
    key = f"check.{base}.{'ok' if ok else 'bad'}"
    return _result(name, "pass" if ok else bad_status, key, params)


def check_offgrid(array, controller, inverter, battery, battery_bank, required, system_voltage_v):
    """Compatibility checks for an off-grid system.

    array: output of array_configuration()
    controller: vmax, vmppt_min, max_pv_isc_a, optional max_pv_imp_a, max_output_a,
                max_pv_power_w (dict: battery voltage -> W)
    inverter: continuous_w, surge_w, dc_voltage_v
    required: inverter_continuous_w, inverter_surge_w, controller_current_a,
              controller_available_charge_current_a
    """
    voc = array["string_voc_cold_v"]
    vmp = array["string_vmp_hot_v"]
    vmp_cold = array["string_vmp_cold_v"]
    isc = array["array_isc_a"]
    imp = array["array_imp_a"]
    wp = array["installed_wp"]

    supported_voltages = controller.get("battery_voltages")
    if supported_voltages is None:
        results = [_result("controller_battery_voltage", "warn",
                           "check.controller_battery_voltage.unknown",
                           {"voltage": system_voltage_v})]
    else:
        results = [_check("controller_battery_voltage",
                          system_voltage_v in supported_voltages,
                          {"voltage": system_voltage_v,
                           "supported": ", ".join(str(v) for v in supported_voltages)})]

    results += [
        _check("string_voc_cold", voc <= controller["vmax"],
               {"voc": voc, "limit": controller["vmax"]}),
        _check("string_vmp_hot", vmp >= controller["vmppt_min"],
               {"vmp": vmp, "limit": controller["vmppt_min"]}),
        _check("array_isc", isc <= controller["max_pv_isc_a"],
               {"isc": isc, "limit": controller["max_pv_isc_a"]}),
    ]
    mppt_max = controller.get("vmppt_max")
    if mppt_max is None:
        results.append(_result("string_vmp_cold", "warn",
                               "check.string_vmp_cold.unknown",
                               {"vmp": vmp_cold}))
    else:
        results.append(_check("string_vmp_cold", vmp_cold <= mppt_max,
                              {"vmp": vmp_cold, "limit": mppt_max}))

    max_pv_imp = controller.get("max_pv_imp_a")
    if max_pv_imp is None:
        results.append(_result("array_imp", "warn", "check.array_imp.unknown",
                               {"imp": imp}))
    else:
        results.append(_check("array_imp", imp <= max_pv_imp,
                              {"imp": imp, "limit": max_pv_imp}))

    power_limits = controller["max_pv_power_w"]
    if system_voltage_v not in power_limits:
        results.append(_result("controller_power", "fail",
                               "check.controller_power.unsupported",
                               {"voltage": system_voltage_v}))
    else:
        limit = power_limits[system_voltage_v]
        results.append(_check("controller_power", wp <= limit,
                              {"wp": wp, "limit": limit, "voltage": system_voltage_v},
                              bad_status="warn"))

    needed_a = required["controller_current_a"]
    results += [
        _check("controller_current", controller["max_output_a"] >= needed_a,
               {"rating": controller["max_output_a"], "needed": needed_a},
               bad_status="warn"),
        _check("inverter_dc_voltage", inverter["dc_voltage_v"] == system_voltage_v,
               {"inverter": inverter["dc_voltage_v"], "voltage": system_voltage_v}),
        _check("inverter_continuous",
               inverter["continuous_w"] >= required["inverter_continuous_w"],
               {"have": inverter["continuous_w"], "need": required["inverter_continuous_w"]}),
        _check("inverter_surge",
               inverter["surge_w"] >= required["inverter_surge_w"],
               {"have": inverter["surge_w"], "need": required["inverter_surge_w"]}),
    ]

    parallel = battery_bank["parallel"]
    charge_limit = battery.get("max_charge_a")
    estimated_charge_a = required.get(
        "controller_available_charge_current_a",
        required["controller_current_a"],
    )
    if charge_limit is None:
        results.append(_result("battery_charge_current", "warn",
            "check.battery_charge_current.unknown",
            {"needed": estimated_charge_a}))
    else:
        # Series batteries carry the same current; only parallel strings add
        # current capacity to the battery bank.
        bank_limit = charge_limit * parallel
        results.append(_check("battery_charge_current",
            bank_limit >= estimated_charge_a,
            {"limit": bank_limit, "needed": estimated_charge_a}))

    discharge_limit = battery.get("max_discharge_a")
    if discharge_limit is None:
        results.append(_result("battery_discharge_current", "warn",
            "check.battery_discharge_current.unknown",
            {"needed": required["battery_discharge_current_a"]}))
    else:
        bank_limit = discharge_limit * parallel
        results.append(_check("battery_discharge_current",
            bank_limit >= required["battery_discharge_current_a"],
            {"limit": bank_limit, "needed": required["battery_discharge_current_a"]}))
    return results


def check_gridtied(array, inverter, balance):
    """Checks for a grid-connected system.

    inverter: ac_power_w, vmax_dc, mppt_min_v, max_input_current_a (operating),
              optional max_short_circuit_current_a, n_mppt, mppt_max_v.
    Current ratings are specified per MPPT; this engine currently models one
    aggregate PV array and cannot distribute strings across multiple MPPTs.
    balance: output of energy_balance()
    """
    voc = array["string_voc_cold_v"]
    vmp = array["string_vmp_hot_v"]
    isc = array["array_isc_a"]
    imp = array["array_imp_a"]
    vmp_cold = array["string_vmp_cold_v"]
    ratio = array["installed_wp"] / inverter["ac_power_w"]
    low, high = DC_AC_RATIO_RANGE
    lost = balance["annual"]["not_exported_kwh"]
    results = [
        _check("string_voc_cold", voc <= inverter["vmax_dc"],
               {"voc": voc, "limit": inverter["vmax_dc"]}, base="grid_string_voc_cold"),
        _check("string_vmp_hot", vmp >= inverter["mppt_min_v"],
               {"vmp": vmp, "limit": inverter["mppt_min_v"]}, base="grid_string_vmp_hot"),
        _check("dc_ac_ratio", low <= ratio <= high,
               {"ratio": ratio, "low": low, "high": high}, bad_status="warn"),
        _check("export_surplus", lost <= 1e-9, {"lost": lost}, bad_status="warn"),
    ]
    n_mppt = inverter.get("n_mppt")
    if n_mppt != 1:
        reason = "The inverter MPPT count is missing or greater than one; PV strings are not allocated to individual MPPTs, so per-MPPT current limits cannot be checked."
        results.append(_result("grid_array_imp", "warn", "check.grid_array_imp.unknown",
                               {"imp": imp, "reason": reason}))
        results.append(_result("grid_array_isc", "warn", "check.grid_array_isc.unknown",
                               {"isc": isc, "reason": reason}))
    else:
        max_input = inverter.get("max_input_current_a")
        if max_input is None:
            results.append(_result("grid_array_imp", "warn", "check.grid_array_imp.unknown",
                                   {"imp": imp, "reason": "The inverter maximum operating input current is not specified."}))
        else:
            results.append(_check("grid_array_imp", imp <= max_input,
                                  {"imp": imp, "limit": max_input}))
        max_isc = inverter.get("max_short_circuit_current_a")
        if max_isc is None:
            results.append(_result("grid_array_isc", "warn", "check.grid_array_isc.unknown",
                                   {"isc": isc, "reason": "The inverter maximum PV short-circuit current is not specified."}))
        else:
            results.append(_check("grid_array_isc", isc <= max_isc,
                                  {"isc": isc, "limit": max_isc}))

    mppt_max = inverter.get("mppt_max_v")
    if mppt_max is None:
        results.append(_result("grid_string_vmp_cold", "warn", "check.grid_string_vmp_cold.unknown", {"vmp": vmp_cold}))
    else:
        results.append(_check("grid_string_vmp_cold", vmp_cold <= mppt_max, {"vmp": vmp_cold, "limit": mppt_max}))
    return results


def overall_status(results):
    """'fail' if any check fails, else 'warn' if any warns, else 'pass'."""
    statuses = {r["status"] for r in results}
    if "fail" in statuses:
        return "fail"
    if "warn" in statuses:
        return "warn"
    return "pass"