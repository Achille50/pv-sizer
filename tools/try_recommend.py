from catalog.recommend import recommend_offgrid
from catalog.store import load_catalog

requirements = {
    "appliances": [
        {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
        {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
        {"name": "Fridge", "watts": 100, "hours": 8, "quantity": 1, "surge_factor": 4},
    ],
    "peak_sun_hours": 4.3,        # the least sunny month from the PVGIS sample
    "autonomy_days": 2,
    "depth_of_discharge": None,   # use each battery's own limit
}
out = recommend_offgrid(requirements, load_catalog(), limit=3)
print("tested:", out["candidates_tested"], "| qualified:", out["candidates_qualified"])
print("rejected because of:", out["rejected"])
for rec in out["recommendations"]:
    names = {k: v["name"] for k, v in rec["equipment"].items()}
    array = rec["result"]["array"]
    bank = rec["result"]["battery"]
    print(f"#{rec['rank']} {rec['overall']} | {rec['system_voltage_v']} V | {names}")
    print(f"   array {array['total']} modules ({array['series']}x{array['parallel']}) "
          f"= {array['installed_wp']:.0f} Wp | batteries {bank['total']} "
          f"({bank['series']}x{bank['parallel']}) | DoD {rec['depth_of_discharge_used']}")
    print("   oversizing:", {k: round(v, 2) for k, v in rec["oversizing"].items()})