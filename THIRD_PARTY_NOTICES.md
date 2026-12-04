# Third-party components

Licences were read from the package metadata (PyPI and npm) in December 2026. Check them again
before redistributing, and keep the licence texts that ship with each component.

## Served with the application (`web/static/`)

| Component | Licence | Where |
|---|---|---|
| Inter (variable, Latin), copyright 2016 The Inter Project Authors | SIL Open Font License 1.1 | `web/static/fonts/`, licence text next to the file |
| Manrope (variable, Latin), copyright 2019 The Manrope Project Authors | SIL Open Font License 1.1 | `web/static/fonts/`, licence text next to the file |
| Leaflet 1.9.4, copyright 2010-2023 Volodymyr Agafonkin | BSD 2-Clause | `web/static/vendor/leaflet/`, `LICENSE` there |
| htmx 2.0.4 | Zero-Clause BSD (0BSD) | `web/static/htmx.min.js` |

## Python packages used at run time

| Package | Licence |
|---|---|
| FastAPI | MIT |
| Starlette | BSD 3-Clause |
| Jinja2 | BSD 3-Clause |
| Uvicorn | BSD 3-Clause |
| python-multipart | Apache 2.0 |
| ReportLab | BSD-style licence (see the licence file in the package) |

Their own dependencies carry their own licences.

## Tests only

pytest (MIT), pypdf (BSD 3-Clause), httpx (BSD 3-Clause).

## Data and services (fetched at run time, not redistributed)

- PVGIS, European Commission Joint Research Centre: terms of use to be checked before
  redistributing derived data or using the service commercially.
- NASA POWER: CC BY 4.0, attribution shown in the app and in reports.
- OpenStreetMap contributors: ODbL. Place names (Nominatim) and map tiles; attribution shown.
  The public Nominatim and tile servers are meant for light use.