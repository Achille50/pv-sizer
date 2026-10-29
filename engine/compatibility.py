def _check(name, ok, ok_msg, bad_msg, bad_status="fail"):
    return {
        "name": name,
        "status": "pass" if ok else bad_status,
        "message": ok_msg if ok else bad_msg,
    }


def check_offgrid(array, controller, inverter, required, system_voltage_v):
    """Compatibility checks for an off-grid system.

    array: output of array_configuration()
    controller: vmax, vmppt_min, max_pv_isc_a, max_output_a,
                max_pv_power_w (dict: battery voltage -> W)
    inverter: continuous_w, surge_w, dc_voltage_v
    required: inverter_continuous_w, inverter_surge_w, controller_current_a
    """
    voc = array["string_voc_cold_v"]
    vmp = array["string_vmp_hot_v"]
    isc = array["array_isc_a"]
    wp = array["installed_wp"]

    results = [
        _check(
            "string_voc_cold",
            voc <= controller["vmax"],
            f"String Voc when cold ({voc:.1f} V) is within the controller limit ({controller['vmax']} V).",
            f"String Voc when cold ({voc:.1f} V) exceeds the controller limit ({controller['vmax']} V). Use fewer modules in series.",
        ),
        _check(
            "string_vmp_hot",
            vmp >= controller["vmppt_min"],
            f"String Vmp when hot ({vmp:.1f} V) is above the minimum MPPT voltage ({controller['vmppt_min']} V).",
            f"String Vmp when hot ({vmp:.1f} V) is below the minimum MPPT voltage ({controller['vmppt_min']} V). Use more modules in series.",
        ),
        _check(
            "array_isc",
            isc <= controller["max_pv_isc_a"],
            f"Array Isc ({isc:.1f} A) is within the controller input current limit ({controller['max_pv_isc_a']} A).",
            f"Array Isc ({isc:.1f} A) exceeds the controller input current limit ({controller['max_pv_isc_a']} A). Use fewer parallel strings.",
        ),
    ]

    power_limits = controller["max_pv_power_w"]
    if system_voltage_v not in power_limits:
        results.append({
            "name": "controller_power",
            "status": "fail",
            "message": f"This controller does not support a {system_voltage_v} V battery system.",
        })
    else:
        limit = power_limits[system_voltage_v]
        results.append(_check(
            "controller_power",
            wp <= limit,
            f"Array power ({wp} Wp) is within the controller rating ({limit} W at {system_voltage_v} V).",
            f"Array power ({wp} Wp) is above the controller rating ({limit} W at {system_voltage_v} V). Output may be clipped.",
            bad_status="warn",
        ))

    needed_a = required["controller_current_a"]
    results += [
        _check(
            "controller_current",
            controller["max_output_a"] >= needed_a,
            f"Controller output rating ({controller['max_output_a']} A) covers the required current ({needed_a:.1f} A).",
            f"Controller output rating ({controller['max_output_a']} A) is below the required current ({needed_a:.1f} A). Choose a larger controller.",
        ),
        _check(
            "inverter_dc_voltage",
            inverter["dc_voltage_v"] == system_voltage_v,
            f"Inverter DC voltage matches the {system_voltage_v} V system.",
            f"Inverter DC voltage ({inverter['dc_voltage_v']} V) does not match the {system_voltage_v} V system.",
        ),
        _check(
            "inverter_continuous",
            inverter["continuous_w"] >= required["inverter_continuous_w"],
            f"Inverter continuous power ({inverter['continuous_w']} W) covers the load ({required['inverter_continuous_w']:.0f} W).",
            f"Inverter continuous power ({inverter['continuous_w']} W) is below the required {required['inverter_continuous_w']:.0f} W.",
        ),
        _check(
            "inverter_surge",
            inverter["surge_w"] >= required["inverter_surge_w"],
            f"Inverter surge power ({inverter['surge_w']} W) covers start-up peaks ({required['inverter_surge_w']:.0f} W).",
            f"Inverter surge power ({inverter['surge_w']} W) is below the required {required['inverter_surge_w']:.0f} W.",
        ),
    ]
    return results


def overall_status(results):
    """'fail' if any check fails, else 'warn' if any warns, else 'pass'."""
    statuses = {r["status"] for r in results}
    if "fail" in statuses:
        return "fail"
    if "warn" in statuses:
        return "warn"
    return "pass"

DC_AC_RATIO_RANGE = (0.8, 1.3)  # rule of thumb, to be made editable


def check_gridtied(array, inverter, balance):
    """Checks for a grid-connected system.

    inverter: ac_power_w, vmax_dc, mppt_min_v, max_input_current_a
    balance: output of energy_balance()
    """
    voc = array["string_voc_cold_v"]
    vmp = array["string_vmp_hot_v"]
    isc = array["array_isc_a"]
    ratio = array["installed_wp"] / inverter["ac_power_w"]
    low, high = DC_AC_RATIO_RANGE
    lost = balance["annual"]["not_exported_kwh"]
    return [
        _check(
            "string_voc_cold",
            voc <= inverter["vmax_dc"],
            f"String Voc when cold ({voc:.1f} V) is within the inverter limit ({inverter['vmax_dc']} V).",
            f"String Voc when cold ({voc:.1f} V) exceeds the inverter limit ({inverter['vmax_dc']} V).",
        ),
        _check(
            "string_vmp_hot",
            vmp >= inverter["mppt_min_v"],
            f"String Vmp when hot ({vmp:.1f} V) is above the minimum MPPT voltage ({inverter['mppt_min_v']} V).",
            f"String Vmp when hot ({vmp:.1f} V) is below the minimum MPPT voltage ({inverter['mppt_min_v']} V).",
        ),
        _check(
            "array_isc",
            isc <= inverter["max_input_current_a"],
            f"Array Isc ({isc:.1f} A) is within the inverter input current limit ({inverter['max_input_current_a']} A).",
            f"Array Isc ({isc:.1f} A) exceeds the inverter input current limit ({inverter['max_input_current_a']} A).",
        ),
        _check(
            "dc_ac_ratio",
            low <= ratio <= high,
            f"DC/AC ratio ({ratio:.2f}) is within the usual range ({low}-{high}).",
            f"DC/AC ratio ({ratio:.2f}) is outside the usual range ({low}-{high}); expect clipping or an oversized inverter.",
            bad_status="warn",
        ),
        _check(
            "export_surplus",
            lost <= 1e-9,
            "No surplus energy is left unexported.",
            f"{lost:.0f} kWh/year of surplus cannot be exported under the stated assumption. Consider a smaller array or storage.",
            bad_status="warn",
        ),
    ]