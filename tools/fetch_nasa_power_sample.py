"""Download a sample NASA POWER climatology response for inspection (development helper)."""
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://power.larc.nasa.gov/api/temporal/climatology/point"
PARAMS = {
    "latitude": 6.37, "longitude": 2.43, "community": "re",
    "parameters": "ALLSKY_SFC_SW_DWN,T2M", "format": "json",
}

request = urllib.request.Request(
    f"{URL}?{urllib.parse.urlencode(PARAMS)}",
    headers={"Accept": "application/json", "User-Agent": "Solvion/0.1"})
try:
    with urllib.request.urlopen(request, timeout=120) as response:
        body = response.read()
    print(f"HTTP 200, {len(body)} bytes")
except urllib.error.HTTPError as err:
    print(f"HTTP {err.code}")
    print(err.read().decode("utf-8", errors="replace")[:3000])
    raise SystemExit(1)
except urllib.error.URLError as err:
    print(f"network error: {err.reason}")
    raise SystemExit(1)

Path("tests/fixtures").mkdir(parents=True, exist_ok=True)
Path("tests/fixtures/nasa_power_climatology_sample.json").write_bytes(body)
data = json.loads(body)
print("top-level keys:", list(data.keys()))
print(json.dumps(data, indent=1)[:5000])