# Solvion

*Intelligent Solar Engineering.* Web application for the preliminary sizing of **off-grid** and
**grid-connected** solar PV systems, in English and French. (Working name until now: *PV Sizer*.
Technical identifiers such as the file formats `pv-sizer-project` and `pv-sizer-results` keep their
names so that saved projects stay readable.)

> **Status:** first release candidate, local use only. Results are preliminary estimates for
> learning and early design. They do not replace a site-specific design by a qualified
> professional, and they are not a certificate of compliance.

## What it does

- **Off-grid sizing:** load, PV array, battery bank, inverter, charge controller, series and
  parallel layout.
- **Grid-connected sizing:** consumption analysis, array and inverter, string checks, monthly
  and annual production, self-consumption and export assumptions.
- **Site selection:** search for a place by name, click on a map, use the current position, or
  type the coordinates.
- **Solar data retrieved automatically** from the location: PVGIS (European Commission Joint
  Research Centre, API v6), with an automatic and clearly labelled fallback to NASA POWER, and a
  local cache. Manual monthly values are possible in Engineering Mode and are always labelled as
  user-provided.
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

![First page of an off-grid PDF report](docs/images/offgridreport.png)

## Quick start

Requires Python 3 (developed and tested with Python 3.14 on Windows).

```
git clone https://github.com/Achille50/pv-sizer.git
cd pv-sizer
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py -m uvicorn web.main:app --reload
```

Open http://127.0.0.1:8000. On Linux or macOS use `python3` instead of `py`.

The first time a location is used, solar data is fetched from the internet and stored in
`data/cache/solar/`. Without a connection, a location that was fetched before still works, and
coordinates can always be typed.

## Using it

1. Choose **Off-grid** or **Grid-connected** in the menu, and the language (EN or FR).
2. Search for the site, click the map, or type the latitude and longitude, then use
   **Get solar data** to preview the resource.
3. Enter the appliances (off-grid) or the monthly consumption (grid-connected) and the system
   assumptions.
4. Click **Size the system**. The results show the compatibility checks first, then the solar
   data source, the selected equipment, and collapsible sections for losses, cables, protection
   devices and assumptions.
5. Download the PDF report, or the CSV or JSON results, or save the project to reopen it later.

Engineering Mode (switch at the top) adds editable losses, cable limits, manual solar data,
manual equipment selection and custom equipment.

## Configuration

All settings are optional environment variables:

| Variable | Purpose | Default |
|---|---|---|
| `SOLVION_CONTACT` | Contact added to the User-Agent of place searches (an e-mail or a project page) | none |
| `SOLVION_TILE_URL` | Map tile address | OpenStreetMap standard tiles |
| `SOLVION_TILE_ATTRIBUTION` | Attribution shown on the map | OpenStreetMap contributors |
| `SOLVION_CSP_MODE` | `enforce` or `enforce` for the content security policy | `enforce` |

Example (PowerShell): `$env:SOLVION_CSP_MODE = "report-only"` before starting the server, to report problems instead of blocking them.

## Security notes

- Every response carries security headers (content security policy, `nosniff`, no framing,
  referrer and permissions policies). Pages contain no inline scripts or event handlers, and a
  test enforces it. The content security policy is enforced.
- Requests larger than 2 MB are refused. Project files, custom equipment and all form fields are
  validated every time they are used. Downloads are marked as not cacheable.
- Place searches follow the OpenStreetMap Nominatim usage policy (one request per second,
  identifying User-Agent, cached results, no search-as-you-type) and can only ever request the
  Nominatim address.
- The application is designed for **local use**: no accounts, no authentication, no server-side
  storage of projects. Before hosting it publicly, add HTTPS, rate limiting, a dedicated geocoding
  and tile provider, and secure cookie settings.

## Tests

```
py -m pytest
```

The suite contains unit tests with hand-calculated reference cases, route tests, robustness
tests, contract tests, security tests and translation checks. No test uses the network:
providers are replaced by fakes and the fixtures are synthetic. See
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Project layout

| Folder | Purpose |
|---|---|
| `engine/` | Engineering calculations, independent of the web layer |
| `catalog/` | Equipment data, validation, ranking and custom equipment |
| `solar/` | Solar data providers, cache and the provider chain |
| `places/` | Place search (Nominatim) with throttling and cache |
| `reports/` | PDF report and CSV/JSON exports |
| `web/` | FastAPI app, forms, templates, translations, project files, security |
| `tests/` | Automated tests and synthetic fixtures |
| `tools/` | Development helpers (fetching sample provider responses) |
| `docs/` | Architecture, methodology and development notes |

More: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Data sources and licences

- **PVGIS** (European Commission, Joint Research Centre): primary solar source, API v6. Check the
  PVGIS terms of use before redistributing derived data or using the service commercially. The
  repository contains only synthetic test data.
- **NASA POWER:** fallback source, horizontal-plane data, licence CC BY 4.0. Attribution is shown
  in the app and in the reports.
- **OpenStreetMap:** place names come from the Nominatim search service and the map pictures from
  the OpenStreetMap tile servers (data © OpenStreetMap contributors, ODbL). The public servers
  are meant for light use: a public deployment should use its own or a paid provider.
- **Equipment data:** the built-in catalog is *illustrative* and contains no manufacturer data.
  Verified data must be copied from a manufacturer datasheet, with its reference.
- **IEC rules** (cable and protection suggestions) were taken from engineering guides that quote
  the standards, not from the standards themselves. Verify them against the current editions.
- **Components:** Leaflet, htmx, the Inter and Manrope fonts and the Python packages are listed
  with their licences in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Known limitations

- Preliminary sizing only: no hourly simulation, shading analysis, battery ageing or financial
  analysis.
- Solar data are multi-year monthly averages. Fallback data (NASA POWER) are for the horizontal
  plane and the tilt is not applied.
- The temperature loss is an editable assumption, not computed from site temperatures.
- Cable and protection suggestions use simplified rules and typical product ratings. Installation
  method, grouping, earthing, surge protection, isolation and local regulations are not checked.
- AC cables are treated as resistive and single phase.
- Hybrid systems are not implemented yet.
- The map and the place search need an internet connection; typing coordinates always works.

## Roadmap

- A limited hybrid sizing (static sizing, no dispatch simulation), after the first release.
- Verified equipment entries copied from datasheets.
- Cookie hardening and a deployment guide for public hosting.

## Licence

Source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE): free to read, run and
modify for noncommercial purposes (study, research, education, personal projects). Commercial use,
including selling the software or using it in a paid product or service, requires a separate
licence from the author. Contact for commercial licences: through the author's GitHub profile,
https://github.com/Achille50.

Third-party components keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
