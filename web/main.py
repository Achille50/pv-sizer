import copy
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from engine.errors import UserError
from engine.gridtied import size_gridtied
from engine.offgrid import size_offgrid
from solar.cache import SolarCache
from solar.resource import worst_month
from solar.service import INTERACTIVE_PROVIDERS
from catalog.custom import FORM_FIELDS, MAX_ITEMS, build_item, dump_custom, load_custom
from catalog.schema import CHEMISTRIES
from engine.battery import ALLOWED_SYSTEM_VOLTAGES
from web.equipment import (GRID_SLOTS, OFFGRID_SLOTS, catalog_for, run_gridtied,
                           run_offgrid, safe_custom_items)
from engine.losses import LOSS_NAMES
from web.forms import (
    BLANK_ROW, FORM_DEFAULTS, GRID_FORM_DEFAULTS, MONTHS, EQUIPMENT_FIELDS,
    build_gridtied_requirements, build_offgrid_requirements,
    form_values, grid_form_values,build_losses, build_cable_settings,
)
from web.i18n import (
    LANGUAGES, DEFAULT_LANGUAGE, translate, translate_error,
    translator, number_formatter, value_formatter,
)
from web.projects import dump_project, load_project, project_filename
from web.solar_input import resolve_solar, solar_view
from engine.cables import CIRCUITS, cable_notes, size_cables
from engine.protection import size_protection
from datetime import datetime, timezone

from reports.export import results_to_csv, results_to_json
from reports.pdf import build_report
from places.nominatim import PlaceSearch
from web import config
from web.security import SecurityMiddleware

BASE_DIR = Path(__file__).parent
app = FastAPI()
app.add_middleware(SecurityMiddleware)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

SOLAR_CACHE = SolarCache(BASE_DIR.parent / "data" / "cache" / "solar")
PLACE_SEARCH = PlaceSearch(Path("data/cache/geocode"), contact=config.CONTACT)
SOLAR_PROVIDERS = INTERACTIVE_PROVIDERS   # tests replace these two

MODES = ("guided", "engineering")
DEFAULT_MODE = "guided"
NEXT_PAGES = {"/", "/grid", "/open"}   # pages the language and mode links may return to


def get_language(request):
    lang = request.cookies.get("lang", DEFAULT_LANGUAGE)
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def get_mode(request):
    mode = request.cookies.get("mode", DEFAULT_MODE)
    return mode if mode in MODES else DEFAULT_MODE


def _validation_target(exc, values=None):
    """Return (form field name, repeated-field index) for actionable input errors."""
    if not isinstance(exc, UserError):
        return None, None

    key = exc.key
    params = exc.params

    direct = {
        "err.autonomy_nan": "autonomy_days",
        "err.autonomy_positive": "autonomy_days",
        "err.dod_nan": "depth_of_discharge",
        "err.dod_range": "depth_of_discharge",
        "err.voltage_nan": "system_voltage_v",
        "err.voltage_allowed": "system_voltage_v",
        "err.export_required": "export_allowed",
        "err.self_consumption_nan": "self_consumption",
        "err.self_consumption_range": "self_consumption",
        "err.consumption_zero": "consumption",
        "err.location_required": "latitude",
        "err.lat_nan": "latitude",
        "err.lon_nan": "longitude",
        "err.coordinates_range": "latitude",
        "err.tilt_nan": "tilt",
        "err.orientation_nan": "orientation",
        "err.surface_range": "tilt",
        "err.string_layout_impossible": "eq_module",
        "err.equip_battery_voltage_mismatch": "eq_battery",
    }
    if key in direct:
        return direct[key], (0 if key == "err.consumption_zero" else None)

    row_fields = {
        "err.row_watts_nan": "row_watts",
        "err.row_hours_nan": "row_hours",
        "err.row_quantity_nan": "row_quantity",
        "err.row_quantity_whole": "row_quantity",
        "err.row_surge_nan": "row_surge",
        "err.watts_positive": "row_watts",
        "err.hours_range": "row_hours",
        "err.quantity_min": "row_quantity",
        "err.surge_min": "row_surge",
    }
    if key in row_fields:
        if params.get("row") is not None:
            try:
                return row_fields[key], max(0, int(params["row"]) - 1)
            except (TypeError, ValueError):
                return row_fields[key], 0
        if values and params.get("name"):
            for index, row in enumerate(values.get("rows", [])):
                if str(row.get("name", "")).strip() == str(params["name"]):
                    return row_fields[key], index
        return row_fields[key], 0
    if key == "err.no_appliances":
        return "row_name", 0

    month_fields = {
        "err.consumption_nan": "consumption",
        "err.consumption_negative": "consumption",
        "err.psh_month_nan": "psh",
        "err.psh_month_range": "psh",
    }
    if key in month_fields:
        try:
            return month_fields[key], MONTHS.index(params.get("month"))
        except ValueError:
            return month_fields[key], 0

    if key.startswith("err." + "loss_") and params.get("loss"):
        return "loss_" + str(params["loss"]), None
    if key.startswith("err." + "cable_"):
        circuit = params.get("circuit")
        if circuit:
            suffix = "length" if "length" in key else "drop"
            return "cable_" + suffix + "_" + str(circuit), None
        if "density" in key:
            return "cable_density", None
        if "ac_voltage" in key:
            return "cable_ac_voltage", None
    if key == "err.equip_not_selected":
        category = params.get("category")
        return {
            "pv_module": "eq_module",
            "battery": "eq_battery",
            "charge_controller": "eq_controller",
            "inverter_offgrid": "eq_inverter",
            "inverter_grid": "eq_inverter",
        }.get(category), None
    if key.startswith("err." + "equip_field_") and params.get("field"):
        return "spec_" + str(params["field"]), None

    return None, None


def render(request, name, context=None, status_code=200):
    """Render a template with the language tools available as t(), n() and g()."""
    lang = get_language(request)
    values = (context or {}).get("values") or {}
    custom_json = values.get("custom_equipment", "")
    context = {
        "months": MONTHS,
        "offgrid_losses": LOSS_NAMES["offgrid"],
        "offgrid_cables": CIRCUITS["offgrid"],
        "tile_url": config.TILE_URL,
        "tile_attribution": config.TILE_ATTRIBUTION,
        "grid_cables": CIRCUITS["grid"],
        "grid_losses": LOSS_NAMES["grid"],
        "catalog": catalog_for(values),
        "custom_json": custom_json,
        "custom_items": safe_custom_items(custom_json),
        "custom_error": None,
        "new_category": "",
        "new_values": {},
        "form_fields": FORM_FIELDS,
        "voltages": ALLOWED_SYSTEM_VOLTAGES,
        "chemistries": CHEMISTRIES,
        **(context or {}),
        "t": translator(lang),
        "n": number_formatter(lang),
        "g": value_formatter(lang),
        "lang": lang,
        "mode": get_mode(request),
        "current_path": request.url.path,
    }
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def _cookie_redirect(name, value, next_page):
    target = next_page if next_page in NEXT_PAGES else "/"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(name, value, max_age=365 * 24 * 3600, samesite="lax")
    return response


@app.get("/lang/{code}")
def set_language(code: str, next_page: str = Query("/", alias="next")):
    if code not in LANGUAGES:
        raise HTTPException(status_code=404)
    return _cookie_redirect("lang", code, next_page)


@app.get("/mode/{code}")
def set_mode(code: str, next_page: str = Query("/", alias="next")):
    if code not in MODES:
        raise HTTPException(status_code=404)
    return _cookie_redirect("mode", code, next_page)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    t = translator(get_language(request))
    values = copy.deepcopy(FORM_DEFAULTS)
    for row, key in zip(values["rows"], ("sample.fan", "sample.led", "sample.fridge")):
        row["name"] = t(key)       # the sample appliances follow the language
    return render(request, "form.html", {"values": values, "error": None})


@app.get("/offgrid/row", response_class=HTMLResponse)
def new_row(request: Request):
    return render(request, "_row.html", {"row": BLANK_ROW})

@app.post("/place/search", response_class=HTMLResponse)
async def place_search(request: Request):
    form = await request.form()
    lang = get_language(request)
    query = form.get("place_query", "")
    query = query if isinstance(query, str) else ""
    try:
        places = await run_in_threadpool(PLACE_SEARCH.search, query, lang)
        error = None
    except ValueError as exc:               # a UserError: the answer is a message, not a crash
        places, error = [], translate_error(lang, exc)
    return render(request, "_place_results.html",
                  {"places": places, "place_error": error, "place_query": query.strip()})

@app.post("/solar/preview", response_class=HTMLResponse)
async def solar_preview(request: Request):
    """Show the solar data for a location without sizing anything (always HTTP 200)."""
    form = await request.form()
    values = {name: form.get(name, "")
              for name in ("latitude", "longitude", "tilt", "orientation")}
    try:
        outcome = await run_in_threadpool(
            resolve_solar, values, cache=SOLAR_CACHE, providers=SOLAR_PROVIDERS)
    except ValueError as exc:
        error = translate_error(get_language(request), exc)
        return render(request, "_solar_box.html", {"solar": None, "solar_error": error})
    return render(request, "_solar_box.html",
                  {"solar": solar_view(outcome), "solar_error": None})

@app.get("/grid", response_class=HTMLResponse)
def grid_home(request: Request):
    return render(request, "grid_form.html",
                  {"values": GRID_FORM_DEFAULTS, "months": MONTHS, "error": None})

async def analyze(kind, values, lang):
    """The whole sizing pipeline for a project. Raises ValueError (UserError) on bad input."""
    outcome = await run_in_threadpool(
        resolve_solar, values, cache=SOLAR_CACHE, providers=SOLAR_PROVIDERS)
    t = translator(lang)
    if kind == "offgrid":
        requirements = build_offgrid_requirements(values, worst_month(outcome["resource"])[1])
        assumptions = {"losses": build_losses(values, "offgrid")}
        cable_settings = build_cable_settings(values, "offgrid")
        run = run_offgrid(values, requirements, catalog_for(values, strict=True), t,
                          assumptions=assumptions)
    else:
        requirements = build_gridtied_requirements(
            values, monthly_psh=outcome["resource"]["monthly_psh_h_per_day"])
        assumptions = {"losses": build_losses(values, "grid")}
        cable_settings = build_cable_settings(values, "grid")
        run = run_gridtied(values, requirements, catalog_for(values, strict=True), t,
                           assumptions=assumptions)
    protection = size_protection(kind, run["result"], run["specs"], cable_settings)
    cables = size_cables(kind, run["result"], run["specs"], cable_settings,
                         device_ratings=protection["ratings"])
    return {
        "kind": kind, "values": values, "requirements": requirements,
        "solar": solar_view(outcome), "result": run["result"],
        "selection": run["selection"], "cables": cables, "protection": protection,
        "cable_notes": cable_notes(cables, run["result"]["assumptions"].get("losses")),
    }


def _results_context(analysis):
    keys = ("result", "solar", "selection", "cables", "cable_notes", "protection")
    context = {key: analysis[key] for key in keys}
    context["project_json"] = dump_project(analysis["kind"], analysis["values"])
    context["months"] = MONTHS
    return context


@app.post("/offgrid", response_class=HTMLResponse)
async def offgrid(request: Request):
    form = await request.form()
    values = form_values(form)
    lang = get_language(request)
    try:
        analysis = await analyze("offgrid", values, lang)
    except (ValueError, ArithmeticError) as exc:
        error = translate_error(lang, exc)
        target, index = _validation_target(exc, values)
        return render(request, "form.html", {"values": values, "error": error,
                      "error_target": target, "error_index": index}, 400)
    return render(request, "results.html", _results_context(analysis))


@app.post("/grid", response_class=HTMLResponse)
async def grid(request: Request):
    form = await request.form()
    values = grid_form_values(form)
    lang = get_language(request)
    try:
        analysis = await analyze("grid", values, lang)
    except (ValueError, ArithmeticError) as exc:
        error = translate_error(lang, exc)
        return render(request, "grid_form.html",
                      {"values": values, "months": MONTHS, "error": error,
                       "error_target": _validation_target(exc, values)[0],
                       "error_index": _validation_target(exc, values)[1]}, 400)
    return render(request, "grid_results.html", _results_context(analysis))


async def _analysis_from_project(request, lang):
    form = await request.form()
    text = form.get("project_json", "")
    if not isinstance(text, str):
        raise UserError("err.bad_project_file")
    project = load_project(text.encode("utf-8"))
    return await analyze(project["type"], project["values"], lang)


def _download(content, media_type, filename):
    return Response(content=content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "no-store"})

def _generated_at():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


@app.post("/report/pdf")
async def report_pdf(request: Request):
    lang = get_language(request)
    try:
        analysis = await _analysis_from_project(request, lang)
    except (ValueError, ArithmeticError) as exc:
        return render(request, "open.html", {"error": translate_error(lang, exc)}, 400)
    ctx = {**analysis, "t": translator(lang), "n": number_formatter(lang),
           "g": value_formatter(lang), "lang": lang, "generated_at": _generated_at()}
    pdf = await run_in_threadpool(build_report, ctx)
    name = project_filename(analysis["values"].get("project_name", ""))
    return _download(pdf, "application/pdf", f"{name}-report.pdf")


@app.post("/export/{fmt}")
async def export_results(fmt: str, request: Request):
    if fmt not in ("json", "csv"):
        raise HTTPException(status_code=404)
    lang = get_language(request)
    try:
        analysis = await _analysis_from_project(request, lang)
    except (ValueError, ArithmeticError) as exc:
        return render(request, "open.html", {"error": translate_error(lang, exc)}, 400)
    ctx = {**analysis, "generated_at": _generated_at()}
    name = project_filename(analysis["values"].get("project_name", ""))
    if fmt == "json":
        return _download(results_to_json(ctx).encode("utf-8"), "application/json",
                         f"{name}-results.json")
    return _download(("\ufeff" + results_to_csv(ctx)).encode("utf-8"),
                     "text/csv; charset=utf-8", f"{name}-results.csv")

@app.post("/save/{kind}")
async def save_project(kind: str, request: Request):
    form = await request.form()
    if kind == "offgrid":
        values = form_values(form)
    elif kind == "grid":
        values = grid_form_values(form)
    else:
        raise HTTPException(status_code=404)
    filename = project_filename(values["project_name"])
    return Response(
        content=dump_project(kind, values),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}.json"'},
    )


@app.get("/open", response_class=HTMLResponse)
def open_page(request: Request):
    return render(request, "open.html", {"error": None})


@app.post("/open", response_class=HTMLResponse)
async def open_project(request: Request):
    form = await request.form()
    upload = form.get("project_file")
    try:
        if not hasattr(upload, "read"):
            raise UserError("err.choose_file")
        project = load_project(await upload.read())
    except ValueError as exc:
        error = translate_error(get_language(request), exc)
        return render(request, "open.html", {"error": error}, 400)
    notice = translate(get_language(request), "project.loaded")
    if project["type"] == "offgrid":
        return render(request, "form.html",
                      {"values": project["values"], "error": None, "notice": notice})
    return render(request, "grid_form.html",
                  {"values": project["values"], "months": MONTHS,
                   "error": None, "notice": notice})

def _equipment_block(request, values, kind, *, error=None, new_category="", new_values=None):
    kind = "grid" if kind == "grid" else "offgrid"
    return render(request, "_equipment_fields.html", {
        "values": values,
        "equipment_kind": kind,
        "equipment_slots": GRID_SLOTS if kind == "grid" else OFFGRID_SLOTS,
        "custom_error": error,
        "new_category": new_category,
        "new_values": new_values or {},
    })


def _block_values(form):
    return {f: form.get(f, "") for f in (*EQUIPMENT_FIELDS, "custom_equipment")}


@app.get("/equipment/fields", response_class=HTMLResponse)
def custom_fields(request: Request, new_category: str = ""):
    category = new_category if new_category in FORM_FIELDS else ""
    return render(request, "_custom_fields.html",
                  {"new_category": category, "new_values": {}})


@app.post("/equipment/add", response_class=HTMLResponse)
async def custom_add(request: Request):
    form = await request.form()
    values = _block_values(form)
    kind = form.get("equipment_kind", "offgrid")
    category = form.get("new_category", "")
    typed = {k: v for k, v in form.items() if k.startswith(("new_", "spec_"))}
    fields = {"name": form.get("new_name", ""),
              "manufacturer": form.get("new_manufacturer", ""),
              "model": form.get("new_model", ""),
              "datasheet": form.get("new_datasheet", ""),
              **{k: v for k, v in typed.items() if k.startswith("spec_")}}
    try:
        items = load_custom(values["custom_equipment"])
        if len(items) >= MAX_ITEMS:
            raise UserError("err.equip_custom_limit", limit=MAX_ITEMS)
        items.append(build_item(category, fields, {i["id"] for i in items}))
    except ValueError as exc:   # always HTTP 200 so the page swaps in the message
        error = translate_error(get_language(request), exc)
        return _equipment_block(request, values, kind, error=error,
                                new_category=category, new_values=typed)
    values["custom_equipment"] = dump_custom(items)
    return _equipment_block(request, values, kind)


@app.post("/equipment/remove", response_class=HTMLResponse)
async def custom_remove(request: Request):
    form = await request.form()
    values = _block_values(form)
    remove_id = form.get("remove_id", "")
    items = [i for i in safe_custom_items(values["custom_equipment"]) if i["id"] != remove_id]
    values["custom_equipment"] = dump_custom(items) if items else ""
    return _equipment_block(request, values, form.get("equipment_kind", "offgrid"))
