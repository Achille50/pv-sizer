MESSAGES = {
    # --- input errors ---
    "err.row_watts_nan": "Row {row}: watts must be a number",
    "err.row_hours_nan": "Row {row}: hours per day must be a number",
    "err.row_quantity_nan": "Row {row}: quantity must be a number",
    "err.row_surge_nan": "Row {row}: surge factor must be a number",
    "err.row_quantity_whole": "Row {row}: quantity must be a whole number",
    "err.no_appliances": "Add at least one appliance",
    "err.voltage_nan": "System voltage must be a number",
    "err.psh_nan": "Peak sun hours must be a number",
    "err.autonomy_nan": "Autonomy days must be a number",
    "err.dod_nan": "Depth of discharge must be a number",
    "err.export_required": "Choose whether exporting surplus energy to the grid is allowed",
    "err.consumption_nan": "Consumption for {month} must be a number",
    "err.psh_month_nan": "Peak sun hours for {month} must be a number",
    "err.self_consumption_nan": "Self-consumption must be a number",
    "err.self_consumption_range": "Self-consumption must be between 0 and 100 %",
    "err.bad_project_file": "This file is not a valid project file",
    "err.project_too_large": "The file is too large to be a project",
    "err.choose_file": "Choose a project file first",
    "err.watts_positive": "{name}: power must be greater than 0 W",
    "err.hours_range": "{name}: hours per day must be between 0 and 24",
    "err.quantity_min": "{name}: quantity must be at least 1",
    "err.surge_min": "{name}: surge factor must be at least 1",
    "err.psh_range": "Peak sun hours must be greater than 0 and at most 12",
    "err.autonomy_positive": "Autonomy days must be greater than 0",
    "err.dod_range": "Depth of discharge must be greater than 0 and at most 100 %",
    "err.voltage_allowed": "System voltage must be one of {allowed} V",
    "err.psh_month_range": "{month}: peak sun hours must be greater than 0 and at most 12",
    "err.consumption_negative": "{month}: consumption cannot be negative",
    "err.consumption_zero": "Total annual consumption must be greater than 0",
    "err.unexpected": "The inputs could not be processed ({detail})",
    # --- off-grid compatibility checks ---
    "check.string_voc_cold.ok": "String Voc when cold ({voc:.1f} V) is within the controller limit ({limit} V).",
    "check.string_voc_cold.bad": "String Voc when cold ({voc:.1f} V) exceeds the controller limit ({limit} V). Use fewer modules in series.",
    "check.string_vmp_hot.ok": "String Vmp when hot ({vmp:.1f} V) is above the minimum MPPT voltage ({limit} V).",
    "check.string_vmp_hot.bad": "String Vmp when hot ({vmp:.1f} V) is below the minimum MPPT voltage ({limit} V). Use more modules in series.",
    "check.array_isc.ok": "Array Isc ({isc:.1f} A) is within the controller input current limit ({limit} A).",
    "check.array_imp.ok": "Array operating current (Imp, {imp:.1f} A) is within the controller input current limit ({limit} A).",
    "check.array_imp.bad": "Array operating current (Imp, {imp:.1f} A) exceeds the controller input current limit ({limit} A). Use fewer parallel strings.",
    "check.array_imp.unknown": "The controller maximum PV operating input current is not specified; verify it against the array operating current of {imp:.1f} A.",    "check.array_isc.bad": "Array Isc ({isc:.1f} A) exceeds the controller input current limit ({limit} A). Use fewer parallel strings.",
    "check.controller_power.ok": "Array power ({wp} Wp) is within the controller rating ({limit} W at {voltage} V).",
    "check.controller_power.bad": "Array power ({wp} Wp) is above the controller rating ({limit} W at {voltage} V). Output may be clipped.",
    "check.controller_power.unsupported": "This controller does not support a {voltage} V battery system.",
    "check.controller_current.ok": "Controller output rating ({rating} A) covers the required current ({needed:.1f} A).",
    "check.controller_current.bad": "Controller output rating ({rating} A) is below the required current ({needed:.1f} A). Choose a larger controller.",
    "check.inverter_dc_voltage.ok": "Inverter DC voltage matches the {voltage} V system.",
    "check.inverter_dc_voltage.bad": "Inverter DC voltage ({inverter} V) does not match the {voltage} V system.",
    "check.inverter_continuous.ok": "Inverter continuous power ({have} W) covers the load ({need:.0f} W).",
    "check.inverter_continuous.bad": "Inverter continuous power ({have} W) is below the required {need:.0f} W.",
    "check.inverter_surge.ok": "Inverter surge power ({have} W) covers start-up peaks ({need:.0f} W).",
    "check.inverter_surge.bad": "Inverter surge power ({have} W) is below the required {need:.0f} W.",
    "check.battery_charge_current.ok": "Battery bank charge-current limit ({limit:.1f} A) covers the estimated charging current ({needed:.1f} A).",
    "check.battery_charge_current.bad": "Battery bank charge-current limit ({limit:.1f} A) is below the estimated charging current ({needed:.1f} A).",
    "check.battery_charge_current.unknown": "Battery maximum charge current is not specified; verify it against the estimated {needed:.1f} A charging current.",
    "check.battery_discharge_current.ok": "Battery bank discharge-current limit ({limit:.1f} A) covers the estimated inverter demand ({needed:.1f} A).",
    "check.battery_discharge_current.bad": "Battery bank discharge-current limit ({limit:.1f} A) is below the estimated inverter demand ({needed:.1f} A).",
    "check.battery_discharge_current.unknown": "Battery maximum discharge current is not specified; verify it against the estimated {needed:.1f} A inverter demand.",
    # --- grid-connected compatibility checks ---
    "check.grid_string_voc_cold.ok": "String Voc when cold ({voc:.1f} V) is within the inverter limit ({limit} V).",
    "check.grid_string_voc_cold.bad": "String Voc when cold ({voc:.1f} V) exceeds the inverter limit ({limit} V).",
    "check.grid_string_vmp_hot.ok": "String Vmp when hot ({vmp:.1f} V) is above the minimum MPPT voltage ({limit} V).",
    "check.grid_string_vmp_hot.bad": "String Vmp when hot ({vmp:.1f} V) is below the minimum MPPT voltage ({limit} V).",
    "check.grid_array_isc.ok": "Array Isc ({isc:.1f} A) is within the inverter input current limit ({limit} A).",
    "check.grid_array_isc.bad": "Array Isc ({isc:.1f} A) exceeds the inverter input current limit ({limit} A).",
    "check.dc_ac_ratio.ok": "DC/AC ratio ({ratio:.2f}) is within the usual range ({low}-{high}).",
    "check.dc_ac_ratio.bad": "DC/AC ratio ({ratio:.2f}) is outside the usual range ({low}-{high}); expect clipping or an oversized inverter.",
    "check.export_surplus.ok": "No surplus energy is left unexported.",
    "check.export_surplus.bad": "{lost:.0f} kWh/year of surplus cannot be exported under the stated assumption. Consider a smaller array or storage.",
}
MESSAGES.update({
    "err.coordinates_range": "Latitude must be between -90 and 90 and longitude between -180 and 180",
    "err.surface_range": "Tilt must be between 0 and 90 degrees and orientation between 0 and 360 degrees",
    "err.solar_unreachable": "Solar data could not be retrieved from {provider} ({detail})",
    "err.solar_bad_response": "{provider} returned solar data in an unexpected format",
    "err.solar_no_coverage": "{provider} has no suitable solar irradiation data for this location",
})

MESSAGES.update({
    "err.solar_unavailable": "No solar data could be retrieved for this location. Try again later or enter peak sun hours manually (Engineering Mode)",
})
MESSAGES.update({
    "err.location_required": "Enter the latitude and longitude of the site",
    "err.lat_nan": "Latitude must be a number",
    "err.lon_nan": "Longitude must be a number",
    "err.tilt_nan": "Tilt must be a number",
    "err.orientation_nan": "Orientation must be a number",
})

MESSAGES.update({
    "err.equip_item_invalid": "The equipment entry is not valid",
    "err.equip_category": "Unknown equipment category",
    "err.equip_status": "Data status must be verified, illustrative or user-entered",
    "err.equip_verified_needs_datasheet": "Verified data requires a datasheet reference",
    "err.equip_illustrative_branded": "Illustrative data must not name a manufacturer or model",
    "err.equip_field_missing": "Specification {field} is missing",
    "err.equip_field_not_number": "Specification {field} must be a number",
    "err.equip_field_range": "Specification {field} must be between {low} and {high}",
    "err.equip_field_unknown": "Unknown specification {field}",
    "err.equip_text_invalid": "{field} must be text of at most 200 characters",
    "err.equip_vmp_voc": "Vmp must be lower than Voc",
    "err.equip_imp_isc": "Imp must be lower than Isc",
    "err.equip_power_mismatch": "Rated power ({wp:.0f} W) does not match Vmp x Imp ({product:.0f} W) within 5 %",
    "err.equip_chemistry": "Battery chemistry must be one of {allowed}",
    "err.equip_battery_efficiency_mismatch": "Battery charge efficiency × discharge efficiency must match round-trip efficiency.",
    "err.equip_battery_voltage": "Battery nominal voltage must be one of {allowed} V",
    "err.equip_mppt_window": "The minimum MPPT voltage must be lower than the maximum input voltage",
    "err.equip_voltage_list": "Supported battery voltages must be chosen among {allowed} V",
    "err.equip_power_table": "Maximum PV power must be given for each supported battery voltage",
    "err.equip_surge_below_continuous": "Surge power must not be lower than continuous power",
    "err.equip_dc_voltage": "Inverter DC voltage must be one of {allowed} V",
})
MESSAGES.update({
    "err.string_layout_impossible": "No valid string length: this module and controller are incompatible",
})
MESSAGES.update({
    "err.equip_not_selected": "Select a {category} from the catalog",
    "err.equip_unknown": "The selected equipment is not in the catalog",
    "err.equip_battery_voltage_mismatch": "A {cell} V battery does not fit a {voltage} V system",
    "err.no_recommendation": "No combination in the catalog fits this project ({reasons}). Review the loads and the system voltage, or choose equipment in Engineering Mode.",
})
MESSAGES.update({
    "err.equip_custom_invalid": "The custom equipment data is not valid",
    "err.equip_custom_limit": "At most {limit} custom equipment items can be added",
    "err.equip_choose_category": "Choose the type of equipment first",
})
MESSAGES.update({
    "err.loss_nan": "The {loss} loss must be a number",
    "err.loss_range": "The {loss} loss must be between 0 and {max} %",
    "err.loss_total": "The combined losses leave a performance ratio of {ratio}, outside the usual range (0.3 to 1)",
})
MESSAGES.update({
    "err.cable_length": "Cable length ({circuit}) must be greater than 0 and at most {max} m",
    "err.cable_length_nan": "Cable length ({circuit}) must be a number",
    "err.cable_drop": "Allowed voltage drop ({circuit}) must be greater than 0 and at most {max} %",
    "err.cable_drop_nan": "Allowed voltage drop ({circuit}) must be a number",
    "err.cable_density": "The current density limit must be between {low} and {high} A/mm²",
    "err.cable_density_nan": "The current density limit must be a number",
    "err.cable_ac_voltage": "The AC voltage must be between {low} and {high} V",
    "err.cable_ac_voltage_nan": "The AC voltage must be a number",
})
MESSAGES.update({
    "err.too_many_rows": "At most {max} appliance rows are allowed",
})
MESSAGES.update({
    "err.place_query": "Type between {min} and {max} characters to search for a place",
    "err.place_unavailable": "Place search is not available right now. Enter the coordinates, or try again later.",
})