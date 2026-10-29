from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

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