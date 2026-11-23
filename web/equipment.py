from catalog.recommend import (depth_of_discharge_for, recommend_gridtied,
                               recommend_offgrid)
from catalog.store import engine_specs, load_catalog
from engine.errors import UserError
from engine.gridtied import size_gridtied
from engine.offgrid import size_offgrid
from catalog.custom import load_custom

CATALOG = load_catalog()
OFFGRID_KEYS = ("module", "battery", "controller", "inverter")
GRID_KEYS = ("module", "inverter")
OFFGRID_SLOTS = (("pv_module", "eq_module"), ("battery", "eq_battery"),
                 ("charge_controller", "eq_controller"), ("inverter_offgrid", "eq_inverter"))
GRID_SLOTS = (("pv_module", "eq_module"), ("inverter_grid", "eq_inverter"))


def catalog_for(values, strict=False):
    """The built-in catalog plus the user's own equipment.

    strict=False (for showing a page) ignores damaged custom data;
    strict=True (for sizing) raises a translatable error instead.
    """
    try:
        custom = load_custom(values.get("custom_equipment", ""))
    except UserError:
        if strict:
            raise
        return CATALOG
    return CATALOG.with_items(custom) if custom else CATALOG


def safe_custom_items(text):
    """The custom items to display; damaged data shows as no items."""
    try:
        return load_custom(text)
    except UserError:
        return []

def _summary(item):
    summary = {key: item[key] for key in ("id", "category", "name", "manufacturer",
                                          "model", "data_status", "datasheet")}
    summary["chemistry"] = item["specs"].get("chemistry")
    return summary


def _part(item, count=None):
    return {"category": item["category"], "name": item["name"], "count": count}


def _selection(mode, items, *, qualifying=None, alternatives=None,
               dod_used=None, voltage=None):
    return {
        "mode": mode,
        "items": [_summary(item) for item in items],
        "statuses": sorted({item["data_status"] for item in items}),
        "qualifying": qualifying,
        "alternatives": alternatives or [],
        "dod_used": dod_used,
        "system_voltage_v": voltage,
    }


def pick_item(catalog, category, item_id, t):
    """The catalog entry the user chose, or a translatable error."""
    if not item_id:
        raise UserError("err.equip_not_selected", category=t("equip.category." + category))
    try:
        item = catalog.get(item_id)
    except KeyError:
        raise UserError("err.equip_unknown") from None
    if item["category"] != category:
        raise UserError("err.equip_unknown")
    return item


def rejection_text(rejected, tested, t):
    """The most common reasons why no combination qualified, in words."""
    if tested == 0:
        return t("reject.none")
    ranked = sorted(rejected.items(), key=lambda pair: (-pair[1], pair[0]))[:3]
    return ", ".join(f"{t('reject.' + reason.split(':', 1)[-1])} ({count})"
                     for reason, count in ranked)


def _alternative(rec, catalog, kind):
    equipment = rec["equipment"]
    module = catalog.get(equipment["module"]["id"])
    if kind == "offgrid":
        parts = [
            _part(module, rec["result"]["array"]["total"]),
            _part(catalog.get(equipment["battery"]["id"]), rec["result"]["battery"]["total"]),
            _part(catalog.get(equipment["controller"]["id"])),
            _part(catalog.get(equipment["inverter"]["id"])),
        ]
    else:
        parts = [_part(module, rec["result"]["array"]["total"]),
                 _part(catalog.get(equipment["inverter"]["id"]))]
    return {"rank": rec["rank"], "overall": rec["overall"],
            "score": rec["score"], "parts": parts}


def run_offgrid(values, requirements, catalog, t, *, assumptions=None):
    """Size an off-grid system with catalog equipment, chosen automatically or by the user.

    Returns {"result": engine result, "selection": what the page shows}.
    """
    if values.get("equipment_mode") != "manual":
        out = recommend_offgrid(requirements, catalog, assumptions=assumptions, limit=5)
        if not out["recommendations"]:
            raise UserError("err.no_recommendation", reasons=rejection_text(
                out["rejected"], out["candidates_tested"], t))
        best = out["recommendations"][0]
        items = [catalog.get(best["equipment"][key]["id"]) for key in OFFGRID_KEYS]
        selection = _selection(
            "auto", items, qualifying=out["candidates_qualified"],
            alternatives=[_alternative(r, catalog, "offgrid")
                          for r in out["recommendations"][1:]],
            dod_used=best["depth_of_discharge_used"], voltage=best["system_voltage_v"])
        return {"result": best["result"], "selection": selection,
                "specs": {"module": engine_specs(items[0]), "inverter": engine_specs(items[3])}}
    module = pick_item(catalog, "pv_module", values.get("eq_module"), t)
    battery = pick_item(catalog, "battery", values.get("eq_battery"), t)
    controller = pick_item(catalog, "charge_controller", values.get("eq_controller"), t)
    inverter = pick_item(catalog, "inverter_offgrid", values.get("eq_inverter"), t)
    voltage = requirements["system_voltage_v"] or int(inverter["specs"]["dc_voltage_v"])
    cell = int(battery["specs"]["voltage_v"])
    if cell > voltage or voltage % cell:
        raise UserError("err.equip_battery_voltage_mismatch", cell=cell, voltage=voltage)
    dod = depth_of_discharge_for(requirements["depth_of_discharge"], battery)
    result = size_offgrid({
        **(assumptions or {}),
        "appliances": requirements["appliances"],
        "peak_sun_hours": requirements["peak_sun_hours"],
        "autonomy_days": requirements["autonomy_days"],
        "depth_of_discharge": dod,
        "system_voltage_v": voltage,
        "module": engine_specs(module),
        "battery": engine_specs(battery),
        "controller": engine_specs(controller),
        "inverter": engine_specs(inverter),
    })
    selection = _selection("manual", [module, battery, controller, inverter],
                           dod_used=dod, voltage=voltage)
    return {"result": result, "selection": selection,
            "specs": {"module": engine_specs(module), "inverter": engine_specs(inverter)}}


def run_gridtied(values, requirements, catalog, t, *, assumptions=None):
    """Size a grid-connected system with catalog equipment (automatic or chosen)."""
    if values.get("equipment_mode") != "manual":
        out = recommend_gridtied(requirements, catalog, assumptions=assumptions, limit=5)
        if not out["recommendations"]:
            raise UserError("err.no_recommendation", reasons=rejection_text(
                out["rejected"], out["candidates_tested"], t))
        best = out["recommendations"][0]
        items = [catalog.get(best["equipment"][key]["id"]) for key in GRID_KEYS]
        selection = _selection(
            "auto", items, qualifying=out["candidates_qualified"],
            alternatives=[_alternative(r, catalog, "grid")
                          for r in out["recommendations"][1:]])
        return {"result": best["result"], "selection": selection,
                "specs": {"module": engine_specs(items[0]), "inverter": engine_specs(items[1])}}
    module = pick_item(catalog, "pv_module", values.get("eq_module"), t)
    inverter = pick_item(catalog, "inverter_grid", values.get("eq_inverter"), t)
    result = size_gridtied({**(assumptions or {}), **requirements,
                            "module": engine_specs(module),
                            "inverter": engine_specs(inverter)})
    return {"result": result, "selection": _selection("manual", [module, inverter]),
            "specs": {"module": engine_specs(module), "inverter": engine_specs(inverter)}}