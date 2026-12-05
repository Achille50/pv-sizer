# Architecture

## Principles

- **The engine is independent.** `engine/` never imports from `web/`, `catalog/`, `solar/`,
  `places/` or `reports/`. All formulas live there, are tested, and are never duplicated in
  templates.
- **Nothing is invented.** Data from outside carries its provenance (provider, database, period,
  retrieval date, licence). Equipment carries a data status. Fallback and manual data are labelled.
- **All outside input is untrusted:** form fields, uploaded project files, custom equipment, place
  search answers and the data sent back for reports are validated every time they are used.
- **Errors are translatable.** A user error is a `UserError` with a message key and parameters.
- **No inline code in pages.** Scripts and styles come from files (`web/static/ui.js`,
  `web/static/place.js`, `web/static/style.css`), so the content security policy can be strict.

## Data flow

```
form fields ──> web/forms.py        text to numbers, translatable errors
            ──> web/solar_input.py  location or manual data
            ──> solar/service.py    cache, then PVGIS, then NASA POWER, then stale cache
            ──> web/equipment.py    catalog + custom items; automatic ranking or manual choice
            ──> engine/offgrid.py | engine/gridtied.py    sizing and compatibility checks
            ──> engine/protection.py ──> engine/cables.py  device ratings feed cable design currents
            ──> templates | reports/pdf.py | reports/export.py
```

`web/main.py` holds one function, `analyze(kind, values, lang)`, that runs this whole pipeline.
The result pages, the PDF report and the exports all call it, so they always agree.

## Packages

| Package | Main modules |
|---|---|
| `engine` | `load`, `pv_array`, `strings`, `battery`, `inverter`, `charge_controller`, `compatibility`, `production`, `losses`, `cables`, `protection`, `offgrid`, `gridtied`, `validation`, `errors`, `messages` |
| `catalog` | `schema` (validation), `store` (loading), `recommend` (ranking), `custom` (user-entered items), `data/illustrative.json` |
| `solar` | `http` (retries), `pvgis`, `nasa_power`, `resource` (shared data shape), `cache`, `service` (provider chain) |
| `places` | `nominatim` (place search: one request per second, cache, strict validation of answers) |
| `reports` | `pdf` (ReportLab), `export` (CSV and JSON), `text` (font-safe text) |
| `web` | `main` (routes), `forms`, `projects`, `i18n`, `equipment`, `solar_input`, `config`, `security`, `templates/`, `static/`, `locales/` |

## Solar data

`solar/service.get_solar_resource()` tries, in order: a fresh cached copy, PVGIS live, NASA POWER
live, and finally any older cached copy. Unexpected errors are not hidden by the fallback.
Each result comes from exactly one provider; data from different providers is never mixed. The
cache key includes the provider, and cached results keep their original retrieval date.
PVGIS uses SARAH-3, then ERA5; the clear-sky model is never used for sizing.

## Place search and map

`POST /place/search` calls `places.nominatim.PlaceSearch`, which asks the OpenStreetMap Nominatim
service only when the user clicks Search or presses Enter. It serialises requests one second apart,
caches every answer for 30 days in `data/cache/geocode/`, validates the answer strictly and turns
every network problem into a translated message. The only address it can request is the fixed
Nominatim one, and the browser never talks to Nominatim. The map is Leaflet, self-hosted; its tile
address and attribution come from `web/config.py` (environment variables), so the tile provider
can change without touching code. `web/static/place.js` fills the latitude and longitude fields
and never inserts HTML.

## Security layer

`web/security.py` is a middleware that adds the security headers to every response and refuses
requests whose declared size exceeds 2 MB. The content security policy is built from the
configuration (the tile server origin is allowed for images only) and is enforced (SOLVION_CSP_MODE=report-only only reports problems).
`tests/test_security.py` checks the headers, the size limit and that templates contain no inline
scripts, event handlers or style blocks.

## Translations

Texts live in JSON files in `web/locales/`: all files named `en*.json` (and `fr*.json`) are
merged. English texts of errors and check messages are defined once, in `engine/messages.py`;
French texts are in locale files. Tests check that both languages have the same keys and
placeholders, and that every key used in a template exists.

## Project files and exports

A project is a JSON file with `format`, `version`, `type` and the raw form `values`. Loading
validates the structure, sizes and types. Reports and exports are generated from the project data
posted back from the results page, not from stored results, so they always match the current
inputs and language.

## Contracts

The shapes of the structures that pages, reports and exports depend on are pinned by
`tests/test_contracts.py`: solar data, sizing results, equipment selection, cables, protection,
the analysis and the JSON export. Changing one is deliberate: update the test with it.

## Extending

- **A language:** add `xx*.json` locale files and the code to `LANGUAGES` in `web/i18n.py`.
- **A solar provider:** write `fetch(latitude, longitude, tilt, orientation)` returning the shared
  data shape and add a `Provider(...)` to the chain in `solar/service.py`.
- **Verified equipment:** add entries to a new `catalog/data/verified.json` with manufacturer,
  model and datasheet reference, copied from the datasheet. The loader refuses verified entries
  without a reference and illustrative entries that name a product.
- **A compatibility check:** add it in `engine/compatibility.py` with its message keys in
  `engine/messages.py` and the French text in a locale file.
- **A page behaviour:** add a `data-` attribute in the template and handle it in
  `web/static/ui.js`; never an inline handler.
