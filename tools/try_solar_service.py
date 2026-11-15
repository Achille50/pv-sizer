import sys

from solar.cache import SolarCache
from solar.resource import worst_month
from solar.service import get_solar_resource
from web.solar_input import default_surface

latitude = float(sys.argv[1]) if len(sys.argv) > 1 else 6.37
longitude = float(sys.argv[2]) if len(sys.argv) > 2 else 2.43
tilt, orientation = default_surface(latitude)
outcome = get_solar_resource(latitude, longitude, tilt, orientation, cache=SolarCache())
resource = outcome["resource"]
print("tilt/orientation:", tilt, orientation)
print("provider:", resource["provider"], "| database:", resource["database"],
      "| plane:", resource["plane"])
print("origin:", outcome["origin"], "| fallback:", outcome["is_fallback"],
      "| retrieved:", resource["retrieved_at"])
print("attempts:", outcome["attempts"])
index, psh = worst_month(resource)
print("worst month index:", index, "| peak sun hours:", round(psh, 2))