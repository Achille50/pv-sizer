import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from engine.errors import UserError


def get_json(path, params, *, base_url, provider, timeout=120, attempts=3,
             opener=urllib.request.urlopen, sleep=time.sleep):
    """GET base_url/path and return parsed JSON.

    Retries slow or dropped connections and server-side errors, but not requests
    the provider rejected (retrying cannot fix those).
    """
    url = f"{base_url}/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "Solvion/0.1"})
    last_error = "unknown error"
    for attempt in range(1, attempts + 1):
        try:
            with opener(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as err:        # must come before OSError
            last_error = f"HTTP {err.code}"
            if err.code != 429 and err.code < 500:
                break
        except (OSError, http.client.HTTPException,
                json.JSONDecodeError, UnicodeDecodeError) as err:
            last_error = str(getattr(err, "reason", err))
        if attempt < attempts:
            sleep(2 * attempt)
    raise UserError("err.solar_unreachable", provider=provider, detail=last_error)