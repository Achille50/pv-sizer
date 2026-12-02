"""Settings read from the environment (all optional)."""
import os

# Map pictures. The standard OpenStreetMap tiles are meant for light use: a public deployment
# should set SOLVION_TILE_URL and SOLVION_TILE_ATTRIBUTION to another provider.
TILE_URL = os.environ.get("SOLVION_TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
TILE_ATTRIBUTION = os.environ.get(
    "SOLVION_TILE_ATTRIBUTION",
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors')

# Contact added to the User-Agent of place searches (the OpenStreetMap policy asks to identify
# the application; an e-mail address or a project page is the usual choice).
CONTACT = os.environ.get("SOLVION_CONTACT", "")

# Content security policy: "report-only" lists problems in the browser console without blocking
# anything; "enforce" blocks. Switch the default to "enforce" once the console stays clean.
CSP_MODE = os.environ.get("SOLVION_CSP_MODE", "report-only")
if CSP_MODE not in ("report-only", "enforce"):
    CSP_MODE = "report-only"