from solar.cache import SolarCache
from solar.resource import worst_month
from solar.service import get_solar_resource

outcome = get_solar_resource(6.37, 2.43, 10, 180, cache=SolarCache())
resource = outcome["resource"]
print("provider:", resource["provider"], "| database:", resource["database"],
      "| plane:", resource["plane"])
print("origin:", outcome["origin"], "| fallback:", outcome["is_fallback"],
      "| retrieved:", resource["retrieved_at"])
print("attempts:", outcome["attempts"])
index, psh = worst_month(resource)
print("worst month index:", index, "| peak sun hours:", round(psh, 2))