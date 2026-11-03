"""Download two sample PVGIS v6 responses for inspection (development helper)."""
import json
import urllib.error
import urllib.parse
import urllib.request
import sys
from pathlib import Path

BASE = "https://photovoltaic-geographic-information-system.ec.europa.eu/api/v6"
OUT = Path("tests/fixtures")
LON, LAT = 2.43, 6.37   # Cotonou


def fetch(path, params, filename):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = response.read()
            print(f"{path}: HTTP {response.status}, {len(body)} bytes")
    except urllib.error.HTTPError as err:
        print(f"{path}: HTTP {err.code}")
        print(err.read().decode("utf-8", errors="replace")[:2000])
        return None
    except urllib.error.URLError as err:
        print(f"{path}: network error: {err.reason}")
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / filename).write_bytes(body)
    return json.loads(body)

sources = fetch(
    "coverage/available-sources-in-selected-location",
    {"longitude": LON, "latitude": LAT},
    "pvgis_v6_coverage_sample.json",
)
print(json.dumps(sources))

START_YEAR = int(sys.argv[1]) if len(sys.argv) > 1 else 2020
END_YEAR = int(sys.argv[2]) if len(sys.argv) > 2 else START_YEAR

performance = fetch(
    "performance/broadband",
    {
        "longitude": LON, "latitude": LAT,
        "surface_orientation": 180, "surface_tilt": 10,
        "start_time": f"{START_YEAR}-01-01T00:00:00",
        "end_time": f"{END_YEAR}-12-31T23:59:59",
        "frequency": "Hourly", "irradiance_source": "SARAH-3",
        "peak-power": 1, "analysis": "Simple", "statistics": "true", "verbose": 0,
    },
    f"pvgis_v6_performance_{START_YEAR}_{END_YEAR}.json",
)
if performance is not None:
    stats = performance["statistics"]
    monthly = stats["monthly_global_inclined_irradiance_before_reflectivity_summary"]["value"]
    print("monthly in-plane irradiation:", monthly)
    print("sum of the 12 months:", round(sum(monthly), 1))
    print("yearly average:", stats["yearly_average_global_inclined_irradiance_before_reflectivity"]["value"])
    print("energy SD by month:", stats["monthly_energy_standard_deviation_due_to_year_to_year_variability"]["value"])
    print("timesteps:", stats["count"])
    print(json.dumps(performance["photovoltaic_performance"], indent=1)[:3000])