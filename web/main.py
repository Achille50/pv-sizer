from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from engine.gridtied import size_gridtied
from engine.offgrid import size_offgrid
from web.forms import (
    DEFAULT_VALUES, DEFAULT_GRID_VALUES, MONTHS, BLANK_ROW,
    form_values, build_offgrid_inputs, grid_form_values, build_gridtied_inputs,
)
from web.i18n import (
    LANGUAGES, DEFAULT_LANGUAGE, translate, translate_error,
    translator, number_formatter, value_formatter,
)
from web.projects import dump_project, load_project, project_filename
from engine.errors import UserError

BASE_DIR = Path(__file__).parent
app = FastAPI()
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

LANG_NEXT_PAGES = {"/", "/grid", "/open"}   # pages the language link may return to


def get_language(request):
    lang = request.cookies.get("lang", DEFAULT_LANGUAGE)
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def render(request, name, context=None, status_code=200):
    """Render a template with the language tools available as t() and n()."""
    lang = get_language(request)
    context = {
        **(context or {}),
        "t": translator(lang),
        "n": number_formatter(lang),
        "g": value_formatter(lang),
        "lang": lang,
        "current_path": request.url.path,
    }
    return templates.TemplateResponse(request, name, context, status_code=status_code)


@app.get("/lang/{code}")
def set_language(code: str, next_page: str = Query("/", alias="next")):
    if code not in LANGUAGES:
        raise HTTPException(status_code=404)
    target = next_page if next_page in LANG_NEXT_PAGES else "/"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie("lang", code, max_age=365 * 24 * 3600, samesite="lax")
    return response


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return render(request, "form.html", {"values": DEFAULT_VALUES, "error": None})


@app.get("/offgrid/row", response_class=HTMLResponse)
def new_row(request: Request):
    return render(request, "_row.html", {"row": BLANK_ROW})


@app.post("/offgrid", response_class=HTMLResponse)
async def offgrid(request: Request):
    form = await request.form()
    values = form_values(form)
    try:
        result = size_offgrid(build_offgrid_inputs(values))
    except ValueError as exc:
        return render(request, "form.html", {"values": values, "error": translate_error(get_language(request), exc)}, 400)
    return render(request, "results.html", {"result": result})


@app.get("/grid", response_class=HTMLResponse)
def grid_home(request: Request):
    return render(request, "grid_form.html",
                  {"values": DEFAULT_GRID_VALUES, "months": MONTHS, "error": None})


@app.post("/grid", response_class=HTMLResponse)
async def grid(request: Request):
    form = await request.form()
    values = grid_form_values(form)
    try:
        result = size_gridtied(build_gridtied_inputs(values))
    except ValueError as exc:
        return render(request, "grid_form.html",
                      {"values": values, "months": MONTHS, "error": translate_error(get_language(request), exc)}, 400)
    return render(request, "grid_results.html", {"result": result, "months": MONTHS})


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
        return render(request, "open.html", {"error": translate_error(get_language(request), exc)}, 400)
    notice = translate(get_language(request), "project.loaded")
    if project["type"] == "offgrid":
        return render(request, "form.html",
                      {"values": project["values"], "error": None, "notice": notice})
    return render(request, "grid_form.html",
                  {"values": project["values"], "months": MONTHS,
                   "error": None, "notice": notice})