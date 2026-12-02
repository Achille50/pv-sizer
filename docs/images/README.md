# Solvion

*Intelligent Solar Engineering.* Web application for the preliminary sizing of **off-grid** and
**grid-connected** solar PV systems. (Working name until now: *PV Sizer*. Technical identifiers such
as the file formats `pv-sizer-project` and `pv-sizer-results` keep their names so that saved
projects stay readable.)

> **Status:** first release candidate, not yet published or deployed. Results are preliminary
> estimates for learning and early design. They do not replace a site-specific design by a
> qualified professional, and they are not a certificate of compliance.

## What it does

- **Off-grid sizing:** load, PV array, battery bank, inverter, charge controller, series and
  parallel layout.
- **Grid-connected sizing:** consumption analysis, array and inverter, string checks, monthly
  and annual production, self-consumption and export assumptions.
- **Solar data retrieved automatically** from the location: PVGIS (European Commission Joint
  Research Centre, API v6), with an automatic and clearly labelled fallback to NASA POWER, and
  a local cache. Manual monthly values are possible in Engineering Mode and are always labelled
  as user-provided.

  - **Site selection:** search for a place by name, click on a map, use the current position, or
  type the coordinates.
- **Equipment catalog** with three data statuses: *verified* (requires a datasheet reference),
  *illustrative* (sample data, no manufacturer names) and *user-entered*. Compatible
  combinations are ranked automatically, or equipment is chosen manually.
- **Explicit loss budget** (temperature, soiling, mismatch, wiring, controller, battery,
  inverter, other): the performance ratio is the product of (1 - loss).
- **Electrical checks:** string voltage (cold Voc, hot Vmp), currents, controller and inverter
  limits, cable sizing with voltage drop, protection device suggestions.
- **Guided mode** (defaults, simple form) and **Engineering mode** (editable assumptions,
  manual solar data, manual equipment choice, custom equipment).
- **English and French** across the interface, messages and reports.
- **Bilingual PDF report**, CSV and JSON exports, and projects saved and reopened as JSON files
  (no account needed).

## Screenshots

<!-- Add screenshots to docs/images offgridreport.png, gridreport.png
![Results page](docs/images/results.png) -->

## Quick start

Requires Python 3 (developed and tested with Python 3.14 on Windows).

```
git clone <repository-url>
cd pv-sizer
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py -m uvicorn web.main:app --reload
```

Open http://127.0.0.1:8000. On Linux or macOS use `python3` instead of `py`.

The first time a location is used, solar data is fetched from the internet and stored in
`data/cache/solar/`. Without a connection, a location that was fetched before still works.

## Using it

1. Choose **Off-grid** or **Grid-connected** in the menu, and the language (EN or FR).
2. Enter the latitude and longitude of the site (tilt and orientation are optional) and use
   **Get solar data** to preview the resource.
3. Enter the appliances (off-grid) or the monthly consumption (grid-connected) and the system
   assumptions.
4. Click **Size the system**. The results show the solar data source, the selected equipment,
   the loss budget, compatibility checks, cable sizing and protection devices.
5. Download the PDF report, or the CSV or JSON results, or save the project to reopen it later.

Engineering Mode (menu) adds editable losses, cable limits, manual solar data, manual equipment
selection and custom equipment.

## Tests

```
py -m pytest
```

The suite contains unit tests with hand-calculated reference cases, route tests, robustness
tests, contract tests and translation checks. No test uses the network: providers are replaced
by fakes and the fixtures are synthetic. See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Project layout

| Folder | Purpose |
|---|---|
| `engine/` | Engineering calculations, independent of the web layer |
| `catalog/` | Equipment data, validation, ranking and custom equipment |
| `solar/` | Solar data providers, cache and the provider chain |
| `reports/` | PDF report and CSV/JSON exports |
| `web/` | FastAPI app, forms, templates, translations, project files |
| `tests/` | Automated tests and synthetic fixtures |
| `tools/` | Development helpers (fetching sample provider responses) |
| `docs/` | Architecture, methodology and development notes |

More: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Data sources and licences

- **PVGIS** (European Commission, Joint Research Centre): primary source, API v6. Check the
  PVGIS terms of use before redistributing data derived from it. The repository contains only
  synthetic test data.
- **NASA POWER:** fallback source, horizontal-plane data, licence CC BY 4.0. Attribution is
  shown in the app and in the reports.
- **Equipment data:** the built-in catalog is *illustrative* and contains no manufacturer data.
  Verified data must be copied from a manufacturer datasheet, with its reference.
- **IEC rules** (cable and protection suggestions) were taken from engineering guides that
  quote the standards, not from the standards themselves. Verify them against the current
  editions.

- **OpenStreetMap:** place names come from the Nominatim search service and the map pictures from
  the OpenStreetMap tile servers (data © OpenStreetMap contributors, ODbL). The place search
  follows the Nominatim usage policy: one request per second at most, an identifying User-Agent,
  cached results, attribution, and no search-as-you-type. The standard tiles are meant for light
  use; a public deployment should set `SOLVION_TILE_URL` and `SOLVION_TILE_ATTRIBUTION` to another
  tile provider. `SOLVION_CONTACT` adds a contact (an e-mail or a project page) to the User-Agent.
- **Leaflet** 1.9.4 (BSD 2-Clause licence), self-hosted in `web/static/vendor/leaflet/`.

- **Fonts:** Inter (copyright 2016 The Inter Project Authors) and Manrope (copyright 2019 The
  Manrope Project Authors), licensed under the SIL Open Font License 1.1, self-hosted in
  `web/static/fonts/` from the Fontsource packages (version 5.3.0). The licence texts are in the
  same folder.
  
## Known limitations

- Preliminary sizing only: no hourly simulation, shading analysis, battery ageing or financial
  analysis.
- Solar data are multi-year monthly averages. Fallback data (NASA POWER) are for the
  horizontal plane and the tilt is not applied.
- The temperature loss is an editable assumption, not computed from site temperatures.
- Cable and protection suggestions use simplified rules and typical product ratings. Installation
  method, grouping, earthing, surge protection, isolation and local regulations are not checked.
- AC cables are treated as resistive and single phase.
- Hybrid systems are not implemented yet.
- No user accounts and no server-side storage: designed for local use. It is not hardened for
  public hosting.
  - The map and the place search need an internet connection; typing coordinates always works.

## Roadmap

- Place search and map selection of the site.
- Product identity and interface polish.
- A limited hybrid sizing (static sizing, no dispatch simulation), after the first release.
- Verified equipment entries copied from datasheets.

## Licence

Source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE): free to read, run and
modify for noncommercial purposes (study, research, education, personal projects). Commercial use,
including selling the software or using it in a paid product or service, requires a separate
licence from the author. Contact: <the contact you want to publish>.

Third-party components keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).