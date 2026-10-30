from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from web.projects import dump_project, load_project, project_filename

from engine.offgrid import size_offgrid
from web.forms import DEFAULT_VALUES, BLANK_ROW, form_values, build_offgrid_inputs
from engine.gridtied import size_gridtied
from web.forms import (
    DEFAULT_VALUES, DEFAULT_GRID_VALUES, MONTHS, BLANK_ROW,
    form_values, build_offgrid_inputs, grid_form_values, build_gridtied_inputs,
)

BASE_DIR = Path(__file__).parent
app = FastAPI()
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request, "form.html", {"values": DEFAULT_VALUES, "error": None}
    )

@app.get("/offgrid/row", response_class=HTMLResponse)
def new_row(request: Request):
    return templates.TemplateResponse(request, "_row.html", {"row": BLANK_ROW})

@app.post("/offgrid", response_class=HTMLResponse)
async def offgrid(request: Request):
    form = await request.form()
    values = form_values(form)
    try:
        result = size_offgrid(build_offgrid_inputs(values))
    except ValueError as exc:
        return templates.TemplateResponse(
            request, "form.html", {"values": values, "error": str(exc)},
            status_code=400,
        )
    return templates.TemplateResponse(request, "results.html", {"result": result})

@app.get("/grid", response_class=HTMLResponse)
def grid_home(request: Request):
    return templates.TemplateResponse(
        request, "grid_form.html",
        {"values": DEFAULT_GRID_VALUES, "months": MONTHS, "error": None},
    )


@app.post("/grid", response_class=HTMLResponse)
async def grid(request: Request):
    form = await request.form()
    values = grid_form_values(form)
    try:
        result = size_gridtied(build_gridtied_inputs(values))
    except ValueError as exc:
        return templates.TemplateResponse(
            request, "grid_form.html",
            {"values": values, "months": MONTHS, "error": str(exc)},
            status_code=400,
        )
    return templates.TemplateResponse(
        request, "grid_results.html", {"result": result, "months": MONTHS}
    )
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
    return templates.TemplateResponse(request, "open.html", {"error": None})


@app.post("/open", response_class=HTMLResponse)
async def open_project(request: Request):
    form = await request.form()
    upload = form.get("project_file")
    try:
        if not hasattr(upload, "read"):
            raise ValueError("Choose a project file first")
        project = load_project(await upload.read())
    except ValueError as exc:
        return templates.TemplateResponse(
            request, "open.html", {"error": str(exc)}, status_code=400
        )
    if project["type"] == "offgrid":
        return templates.TemplateResponse(
            request, "form.html",
            {"values": project["values"], "error": None, "notice": "Project loaded."},
        )
    return templates.TemplateResponse(
        request, "grid_form.html",
        {"values": project["values"], "months": MONTHS, "error": None,
         "notice": "Project loaded."},
    )