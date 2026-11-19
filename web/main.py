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
from web.equipment import CATALOG, run_gridtied, run_offgrid
from web.forms import (
    BLANK_ROW, FORM_DEFAULTS, GRID_FORM_DEFAULTS, MONTHS,
    build_gridtied_requirements, build_offgrid_requirements,
    form_values, grid_form_values,
)
from web.i18n import (
    LANGUAGES, DEFAULT_LANGUAGE, translate, translate_error,
    translator, number_formatter, value_formatter,
)
from web.projects import dump_project, load_project, project_filename
from web.solar_input import resolve_solar, solar_view

BASE_DIR = Path(__file__).parent
app = FastAPI()
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

SOLAR_CACHE = SolarCache(BASE_DIR.parent / "data" / "cache" / "solar")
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


def render(request, name, context=None, status_code=200):
    """Render a template with the language tools available as t(), n() and g()."""
    lang = get_language(request)
    context = {
        "months": MONTHS,
        **(context or {}),
        "t": translator(lang),
        "n": number_formatter(lang),
        "g": value_formatter(lang),
        "lang": lang,
        "mode": get_mode(request),
        "current_path": request.url.path,
        "catalog": CATALOG,
        "months": MONTHS,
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
    return render(request, "form.html", {"values": FORM_DEFAULTS, "error": None})


@app.get("/offgrid/row", response_class=HTMLResponse)
def new_row(request: Request):
    return render(request, "_row.html", {"row": BLANK_ROW})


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

@app.post("/offgrid", response_class=HTMLResponse)
async def offgrid(request: Request):
    form = await request.form()
    values = form_values(form)
    lang = get_language(request)
    try:
        outcome = await run_in_threadpool(
            resolve_solar, values, cache=SOLAR_CACHE, providers=SOLAR_PROVIDERS)
        design_psh = worst_month(outcome["resource"])[1]
        requirements = build_offgrid_requirements(values, design_psh)
        run = run_offgrid(values, requirements, CATALOG, translator(lang))
    except ValueError as exc:
        error = translate_error(lang, exc)
        return render(request, "form.html", {"values": values, "error": error}, 400)
    return render(request, "results.html", {
        "result": run["result"], "solar": solar_view(outcome),
        "selection": run["selection"]})

@app.post("/grid", response_class=HTMLResponse)
async def grid(request: Request):
    form = await request.form()
    values = grid_form_values(form)
    lang = get_language(request)
    try:
        outcome = await run_in_threadpool(
            resolve_solar, values, cache=SOLAR_CACHE, providers=SOLAR_PROVIDERS)
        monthly_psh = outcome["resource"]["monthly_psh_h_per_day"]
        requirements = build_gridtied_requirements(values, monthly_psh=monthly_psh)
        run = run_gridtied(values, requirements, CATALOG, translator(lang))
    except ValueError as exc:
        error = translate_error(lang, exc)
        return render(request, "grid_form.html",
                      {"values": values, "months": MONTHS, "error": error}, 400)
    return render(request, "grid_results.html", {
        "result": run["result"], "months": MONTHS, "solar": solar_view(outcome),
        "selection": run["selection"]})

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