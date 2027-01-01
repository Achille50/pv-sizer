# ILLUSTRATIVE values - not from a real datasheet.
# They exist only until the equipment catalog is built (milestone 4).
ILLUSTRATIVE_MODULE = {"wp": 100, "voc": 22.0, "vmp": 18.0, "isc": 6.0,
                       "temp_coeff_voc": -0.003}
ILLUSTRATIVE_BATTERY = {"voltage_v": 12, "ah": 100,
                       "max_charge_a": 30, "max_discharge_a": 50}
ILLUSTRATIVE_CONTROLLER = {"vmax": 100, "vmppt_min": 30, "max_pv_isc_a": 30,
                           "max_pv_power_w": {12: 400, 24: 800, 48: 1600},
                           "max_output_a": 40}
ILLUSTRATIVE_INVERTER = {"continuous_w": 1500, "surge_w": 3000}
ILLUSTRATIVE_GRID_MODULE = {"wp": 400, "voc": 49.0, "vmp": 41.0, "isc": 10.0,
                            "temp_coeff_voc": -0.003}
ILLUSTRATIVE_GRID_INVERTER = {"ac_power_w": 3000, "vmax_dc": 600,
                              "mppt_min_v": 120, "max_input_current_a": 15}