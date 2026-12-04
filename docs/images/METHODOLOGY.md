# Methodology

All formulas below are implemented in `engine/` and covered by tests with hand-calculated
reference cases. Defaults are **planning assumptions**, editable in Engineering Mode.

## 1. Solar resource

- **PVGIS (API v6):** monthly global irradiation on the tilted plane, averaged over 2014-2024
  (SARAH-3, else ERA5). Peak sun hours (PSH) of a month = monthly irradiation (kWh/m2) divided by
  the mean number of days of that month over the data period.
- **NASA POWER:** monthly climatology of the global irradiation on the **horizontal** plane
  (kWh/m2/day, equal to PSH). The tilt is not applied and a warning is shown.
- **Design month (off-grid):** the month with the lowest PSH.
- Default tilt and orientation come from `web/solar_input.default_surface`: roughly the latitude,
  bounded between 10 and 60 degrees, facing the equator (orientation is measured from north).
- Irradiance is power per area (W/m2); irradiation is energy per area (kWh/m2).

## 2. Loss budget and performance ratio

PR = product over all lines of (1 - loss).

| Loss | Off-grid default | Grid default |
|---|---|---|
| Temperature | 8 % | 8 % |
| Soiling | 3 % | 3 % |
| Module mismatch | 2 % | 2 % |
| DC wiring | 2 % | 2 % |
| Charge controller | 3 % | - |
| Battery charging and discharging | 10 % | - |
| Inverter | 5 % | 3 % |
| Other (availability, ageing, shading) | 3 % | 3 % |
| **PR** | **0.689** | **0.806** |

Each line must be between 0 and 50 %; the combined PR must be at least 0.3. The off-grid battery
line assumes all energy passes through the battery (conservative). Without a loss budget (direct
use of the engine) the lumped defaults are 0.70 (off-grid) and 0.80 (grid).

## 3. Off-grid sizing

- Daily energy E = sum of (power x quantity x hours per day), in Wh/day.
- Required array power = E / (PSH_design x PR).
- Modules = ceil(required power / module power).
- Battery energy = E x autonomy days / (depth of discharge x efficiency), efficiency 0.90;
  capacity (Ah) = energy / system voltage; series = system voltage / battery voltage;
  parallel = ceil(capacity / battery Ah).
- Inverter: continuous = running load x 1.25; surge = running load + the largest start-up extra
  (only one appliance is assumed to start at a time); DC current = power / (voltage x efficiency).
- MPPT controller current = array power / system voltage x 1.25.

## 4. String configuration

- Voc at the minimum cell temperature = Voc x (1 + b x (Tmin - 25)); Vmp at the hot temperature
  = Vmp x (1 + b x (Thot - 25)), with b the Voc temperature coefficient (an approximation for Vmp).
  Defaults: Tmin 10 C, Thot 65 C.
- Maximum modules in series = floor(maximum input voltage / cold Voc); minimum = ceil(minimum MPPT
  voltage / hot Vmp).
- Among all valid series lengths, the layout with the fewest modules is chosen; ties go to the
  longer series (fewer parallel strings).

## 5. Grid-connected sizing

- Specific yield = sum over months of (PSH x days) x PR, with days 31, 28, 31, ... (non-leap year).
- Required array power = annual consumption x target ratio / specific yield.
- Monthly production = array power x PSH x days x PR.
- Self-consumed = min(production x self-consumption fraction, consumption); imported = consumption -
  self-consumed; surplus = production - self-consumed, exported only where export is allowed.
- DC/AC ratio = array power / inverter AC power, checked against 0.8 to 1.3 (warning outside).
- Export rules and compensation differ by country: the user must state the assumption.

## 6. Compatibility checks

String Voc when cold within the maximum input voltage; string Vmp when hot above the minimum MPPT
voltage; array Isc within the input current limit; array power within the controller rating at the
battery voltage (warning when above); controller current; inverter DC voltage; inverter continuous
and surge power; DC/AC ratio and unexported surplus (grid). Results are PASS, WARN or FAIL.

## 7. Cables

- Resistivity of copper = 0.017241 x (1 + 0.00393 x (T - 20)) ohm mm2/m, at 70 C in operation.
- Voltage drop = 2 x length x current x resistivity / (cross-section x voltage), out-and-return.
- Cross-section = the larger of the voltage-drop section and the current-density section
  (design current / 4 A/mm2, a conservative planning guard rail that is not a standard value),
  rounded up to a standard size from 1.5 to 240 mm2.
- Design currents: PV array 1.25 x Isc of the array (the usual practice for PV cables under
  IEC 60364-7-712, as quoted in engineering guides); battery side from the inverter rating;
  AC from rated power and 230 V (single phase). A cable must carry at least the rating of its
  protection device (Iz >= In).
- The real current-carrying capacity depends on installation method, temperature and grouping
  (IEC 60364-5-52, cable datasheet) and is **not** computed: the design current shown is the
  minimum it must carry.
- Default lengths and drop limits are placeholders: array 10 m / 2 %, controller to battery
  2 m / 1 %, battery to inverter 2 m / 1 %, AC 15 m / 3 %.

## 8. Protection devices

- **String fuses** (from three strings in parallel): between 1.5 and 2.4 x Isc of one module and
  not above the module's maximum series fuse rating when known.
- **Array protection:** between 1.25 and 2.4 x the array Isc.
- **Battery, controller output and AC devices:** at least the design current of the circuit.
- Ratings are chosen from typical product ranges (not a standard list); the voltage rating must be
  at least the cold string Voc (PV side) or above the battery charging voltage.
- Not checked: DC rating and breaking capacity, polarity, fuse type, protection of both poles,
  surge protection, isolation, earthing, local rules.

## 9. Reference cases used in the tests

| Case | Inputs | Result |
|---|---|---|
| Load | 60 W x 5 h + 4 x 9 W x 6 h + 100 W x 8 h | 1316 Wh/day |
| PV array (lumped PR 0.70) | PSH 5.0 | 376 Wp, 4 modules of 100 Wp |
| PV array (default budget) | PSH 5.0, PR 0.689479 | 381.74 Wp |
| Battery | 2 days, DoD 50 %, 0.90, 24 V | 5848.89 Wh, 243.70 Ah, 6 batteries |
| Inverter | 196 W running, one 100 W fridge with factor 4 | 245 W continuous, 496 W surge |
| Grid (lumped PR 0.80) | 300 kWh/month, PSH 5.0, 7 x 400 Wp | 4088 kWh/year |
| Grid (default budget) | same | 4120.75 kWh/year |
| Cable | 69.44 A, 2 m, 24 V, 1 % | 25 mm2, 0.955 % drop, 15.9 W |
| Plausibility check | PVGIS sample site, default grid budget | about 1640 kWh/kWp-year against PVGIS's own 1618 (+1.4 %) |

The plausibility check compares one site and one configuration against PVGIS's estimate, which
uses its own loss assumptions; it is a sanity check, not a validation.