from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether

from engine.load import appliance_daily_wh
from engine.validation import MONTH_NAMES
from reports.text import pdf_text

PRODUCT_NAME = "PV Sizer"      # the one place to change when the product is renamed
MONTHS = tuple(m.lower() for m in MONTH_NAMES)

GREEN = colors.HexColor("#153D35")
EMERALD = colors.HexColor("#27866D")
SLATE = colors.HexColor("#566070")
GRID_LINE = colors.HexColor("#C9D1D9")
AMBER_BG = colors.HexColor("#FFF6E0")
AMBER_LINE = colors.HexColor("#E0A100")
RED_BG = colors.HexColor("#FDE7E7")
PAGE_MARGIN = 18 * mm

_sheet = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_sheet["BodyText"], fontName="Helvetica",
                      fontSize=9, leading=12)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10, textColor=SLATE)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=18,
                       leading=22, textColor=GREEN, spaceAfter=4)
HEADING = ParagraphStyle("heading", parent=BODY, fontName="Helvetica-Bold", fontSize=12,
                         leading=15, textColor=GREEN, spaceBefore=10, spaceAfter=4)
SUBHEADING = ParagraphStyle("subheading", parent=BODY, fontName="Helvetica-Bold",
                            fontSize=9.5, leading=12, textColor=EMERALD,
                            spaceBefore=6, spaceAfter=2)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=8, firstLineIndent=-8, spaceAfter=2)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10)
CELL_HEAD = ParagraphStyle("cellhead", parent=CELL, fontName="Helvetica-Bold",
                           textColor=colors.white)
NOTICE = ParagraphStyle("notice", parent=BODY, fontSize=8.5, leading=11, backColor=AMBER_BG,
                        borderColor=AMBER_LINE, borderWidth=0.6, borderPadding=4,
                        spaceBefore=4, spaceAfter=6)


def _p(text, style=BODY):
    """A paragraph: the text is cleaned for the PDF font and escaped for ReportLab's markup."""
    return Paragraph(escape(pdf_text(str(text))), style)


def _bullet(text):
    return _p("- " + str(text), BULLET)


def _cap(text):
    return text[:1].upper() + text[1:]


def _fmt(n, value):
    """A number without decimals when it is whole, else with two."""
    return n(value, 0 if float(value).is_integer() else 2)


def _table(rows, widths, *, header=True, fail_rows=()):
    data = []
    for r, row in enumerate(rows):
        style = CELL_HEAD if header and r == 0 else CELL
        data.append([_p(cell, style) for cell in row])
    table = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.25, GRID_LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        commands.append(("BACKGROUND", (0, 0), (-1, 0), EMERALD))
    for r in fail_rows:
        commands.append(("BACKGROUND", (0, r), (-1, r), RED_BG))
    table.setStyle(TableStyle(commands))
    return KeepTogether([table]) if len(rows) <= 14 else table


def _heading(number, text):
    return _p(f"{number}. {text}", HEADING)


def _month_table(ctx, values, digits):
    t, n = ctx["t"], ctx["n"]
    head = [t("month." + m) for m in MONTHS]
    return _table([head, [n(v, digits) for v in values]], [14.5] * 12)


def _header(ctx):
    t = ctx["t"]
    name = (ctx["values"].get("project_name") or "").strip() or t("report.field.no_name")
    rows = [
        [t("report.field.project"), name],
        [t("report.field.type"), t("report.type." + ctx["kind"])],
        [t("report.field.generated"), ctx["generated_at"]],
    ]
    return [_p(t("report.title"), TITLE), _p(PRODUCT_NAME, SMALL), Spacer(1, 3 * mm),
            _heading(1, t("report.section.project")),
            _table(rows, [55, 119], header=False),
            Spacer(1, 2 * mm), _p(t("report.disclaimer"), NOTICE)]


def _solar(ctx):
    t, n, g = ctx["t"], ctx["n"], ctx["g"]
    solar = ctx["solar"]
    r = solar["resource"]
    provider = t("solar.provider.user") if r["source_kind"] == "manual" else r["provider"]
    rows = [[t("solar.provider"), provider]]
    if r["database"]:
        rows.append([t("solar.database"), r["database"]])
    if r["latitude"] is not None:
        rows.append([t("solar.location"),
                     t("solar.location_value", lat=g(r["latitude"]), lon=g(r["longitude"]))])
    if r["elevation_m"] is not None:
        rows.append([t("solar.elevation"), f"{n(r['elevation_m'])} m"])
    if r["plane"] == "horizontal":
        rows.append([t("solar.plane"), t("solar.plane.horizontal")])
    elif r["plane"] == "tilted":
        rows.append([t("solar.plane"), t("solar.plane.tilted", tilt=n(r["surface_tilt_deg"]),
                                         orientation=n(r["surface_orientation_deg"]))])
    if r["period"]:
        rows.append([t("solar.period"), t("solar.period_value", start=r["period"]["start_year"],
                                          end=r["period"]["end_year"])])
    if r["retrieved_at"]:
        rows.append([t("solar.retrieved"), r["retrieved_at"][:10]])
    rows.append([t("solar.status"), t("solar.origin." + solar["outcome"]["origin"])])
    if r["annual_irradiation_kwh_m2"]:
        rows.append([t("solar.annual"),
                     t("solar.annual_value", value=n(r["annual_irradiation_kwh_m2"]))])
    story = [_heading(2, t("solar.section")), _table(rows, [55, 119], header=False),
             _p(t("solar.monthly"), SUBHEADING),
             _month_table(ctx, r["monthly_psh_h_per_day"], 2),
             _p(t("solar.worst", month=t("month." + MONTHS[solar["design_month"]]),
                  psh=n(solar["design_psh"], 2)))]
    if r["license"]:
        story.append(_p(t("solar.license", license=r["license"], provider=r["provider"]), SMALL))
    for warning in solar["warnings"]:
        text = (t("solar.warning.fallback", provider=r["provider"]) if warning == "fallback"
                else t("solar.warning." + warning))
        story.append(_p(text, NOTICE))
    story.append(_p(t("solar.units_note"), SMALL))
    return story


def _load(ctx):
    t, n = ctx["t"], ctx["n"]
    story = [_heading(3, t("report.section.load"))]
    if ctx["kind"] == "offgrid":
        rows = [[t("form.col.name"), t("form.col.power"), t("form.col.hours"),
                 t("form.col.qty"), t("form.col.surge"), t("report.load.col.energy")]]
        for a in ctx["requirements"]["appliances"]:
            rows.append([a["name"], _fmt(n, a["watts"]), _fmt(n, a["hours"]), a["quantity"],
                         _fmt(n, a["surge_factor"]),
                         n(appliance_daily_wh(a["watts"], a["hours"], a["quantity"]))])
        rows.append([t("report.load.total"), "", "", "", "",
                     n(ctx["result"]["load"]["daily_wh"])])
        story.append(_table(rows, [58, 22, 22, 14, 22, 36]))
    else:
        consumption = ctx["requirements"]["monthly_consumption_kwh"]
        story.append(_month_table(ctx, consumption, 0))
        story.append(_p(f"{t('grid_results.annual_consumption')}: "
                        f"{n(sum(consumption))} kWh", SUBHEADING))
    return story


def _design(ctx):
    t, n = ctx["t"], ctx["n"]
    r, solar = ctx["result"], ctx["solar"]
    a = r["array"]
    array_text = t("results.array_value", total=a["total"], series=a["series"],
                   parallel=a["parallel"], wp=n(a["installed_wp"]))
    story = [_heading(4, t("results.summary"))]
    if ctx["kind"] == "offgrid":
        b, needs = r["battery"], r["inverter_required"]
        rows = [
            [t("results.daily_energy"), t("results.daily_energy_value", value=n(r["load"]["daily_wh"]))],
            [t("results.design_basis"), t("solar.worst", month=t("month." + MONTHS[solar["design_month"]]),
                                          psh=n(solar["design_psh"], 2))],
            [t("form.autonomy"), _fmt(n, ctx["requirements"]["autonomy_days"])],
            [t("form.voltage"), str(r["system_voltage_v"])],
            [t("form.dod"), n(ctx["selection"]["dod_used"] * 100)],
            [t("results.required_pv"), f"{n(r['pv']['required_wp'])} Wp"],
            [t("results.pv_array"), array_text],
            [t("results.battery_bank"), t("results.battery_value", total=b["total"],
                                          series=b["series"], parallel=b["parallel"],
                                          ah=n(b["capacity_ah"]))],
            [t("results.inverter"), t("results.inverter_value", cont=n(needs["continuous_w"]),
                                      surge=n(needs["surge_w"]))],
            [t("results.controller"), f"{n(r['controller_required_current_a'], 1)} A"],
        ]
        story.append(_table(rows, [70, 104], header=False))
    else:
        an = r["balance"]["annual"]
        rows = [
            [t("grid_results.annual_consumption"), f"{n(r['consumption']['annual_kwh'])} kWh"],
            [t("grid_results.specific_yield"), t("grid_results.specific_yield_value",
                                                 value=n(r["specific_yield_kwh_per_kwp"]))],
            [t("results.required_pv"), f"{n(r['pv']['required_wp'])} Wp"],
            [t("results.pv_array"), array_text],
            [t("grid_results.dc_ac_ratio"), n(r["dc_ac_ratio"], 2)],
            [t("grid_results.annual_production"), t("grid_results.production_value",
                                                    kwh=n(an["production_kwh"]),
                                                    pct=n(an["production_ratio"] * 100))],
            [t("grid_results.self_consumed"), f"{n(an['self_consumed_kwh'])} kWh"],
            [t("grid_results.imported"), f"{n(an['imported_kwh'])} kWh"],
            [t("grid_results.exported"), f"{n(an['exported_kwh'])} kWh"],
            [t("grid_results.self_sufficiency"), f"{n(an['self_sufficiency'] * 100)} %"],
        ]
        story.append(_table(rows, [70, 104], header=False))
        story.append(_p(t("grid_results.monthly"), SUBHEADING))
        monthly = [[t("grid.col.month"), t("grid_results.col.production"),
                    t("grid_results.col.consumption"), t("grid_results.col.used"),
                    t("grid_results.col.imported"), t("grid_results.col.exported")]]
        bal = r["balance"]
        for i, month in enumerate(MONTHS):
            monthly.append([t("month." + month), n(r["production_kwh"][i]),
                            n(bal["consumption_kwh"][i]), n(bal["self_consumed_kwh"][i]),
                            n(bal["imported_kwh"][i]), n(bal["exported_kwh"][i])])
        story.append(_table(monthly, [24, 30, 30, 30, 30, 30]))
    story.append(_p(t("results.overall_line", status=t("status." + r["overall"])), SUBHEADING))
    return story


def _equipment(ctx):
    t = ctx["t"]
    selection = ctx["selection"]
    rows = [[t("report.equip.col.type"), t("report.equip.col.name"),
             t("report.equip.col.maker"), t("report.equip.col.status"),
             t("equip.panel.datasheet")]]
    for item in selection["items"]:
        name = item["name"]
        if item.get("chemistry"):
            name += " (" + t("equip.chemistry." + item["chemistry"]) + ")"
        maker = " ".join(x for x in (item.get("manufacturer"), item.get("model")) if x) or "-"
        rows.append([t("equip.category." + item["category"]), name, maker,
                     t("equip.status." + item["data_status"]), item.get("datasheet") or "-"])
    mode_text = (t("equip.panel.chosen_auto", count=selection["qualifying"])
                 if selection["mode"] == "auto" else t("equip.panel.chosen_manual"))
    story = [_heading(5, t("equip.panel.title")), _table(rows, [30, 40, 40, 34, 30]),
             _p(mode_text, SMALL)]
    if "illustrative" in selection["statuses"]:
        story.append(_p(t("equip.warning.illustrative"), NOTICE))
    if "user_entered" in selection["statuses"]:
        story.append(_p(t("equip.warning.user_entered"), NOTICE))
    return story


def _method(ctx):
    t, n, g = ctx["t"], ctx["n"], ctx["g"]
    result = ctx["result"]
    keys = (["load", "pv", "modules", "battery", "inverter", "controller"]
            if ctx["kind"] == "offgrid" else ["yield", "required", "production"])
    keys += ["losses", "cables", "protection"]
    story = [_heading(6, t("report.section.method")), _p(t("report.method.intro"))]
    story += [_bullet(t("report.method." + key)) for key in keys]
    assumptions = result["assumptions"]
    losses = assumptions.get("losses")
    if losses:
        rows = [[t("losses.title"), "%"]]
        rows += [[t("loss." + name), n(value * 100, 1)] for name, value in losses.items()]
        rows.append([t("losses.pr"), n(assumptions["performance_ratio"], 3)])
        story += [Spacer(1, 2 * mm), _table(rows, [100, 74])]
    rows = [[t("results.assumptions"), ""]]
    for key, value in assumptions.items():
        if key == "losses":
            continue
        shown = (t("yes") if value else t("no")) if isinstance(value, bool) else g(value)
        rows.append([t("assumption." + key), shown])
    story += [Spacer(1, 2 * mm), _table(rows, [100, 74])]
    return story


def _checks(ctx):
    t = ctx["t"]
    checks = ctx["result"]["checks"]
    rows = [[t("protection.col.status"), t("results.checks")]]
    rows += [[t("status." + c["status"]), t(c["key"], **c["params"])] for c in checks]
    fail_rows = [i for i, c in enumerate(checks, start=1) if c["status"] == "fail"]
    return [_heading(7, t("results.checks")), _table(rows, [28, 146], fail_rows=fail_rows)]


def _cables(ctx):
    t, n, g = ctx["t"], ctx["n"], ctx["g"]
    cables = ctx["cables"]
    rows = [[t("cables.col.circuit"), t("cables.col.design"), t("cables.col.length"),
             t("cables.col.section"), t("cables.col.drop"), t("cables.col.loss"),
             t("cables.col.limit")]]
    for c in cables["circuits"]:
        section = g(c["section_mm2"]) if c["section_mm2"] else t("cables.none")
        drop = (f"{n(c['drop_percent'], 2)} / {n(c['max_drop_percent'], 1)}"
                if c["drop_percent"] is not None else "-")
        loss = n(c["loss_w"], 1) if c["loss_w"] is not None else "-"
        rows.append([_cap(t("cable.circuit." + c["name"])), n(c["design_current_a"], 1),
                     n(c["length_m"], 1), section, drop, loss,
                     t("cables.limited." + c["limited_by"])])
    fail_rows = [i for i, c in enumerate(cables["circuits"], start=1) if c["status"] == "fail"]
    story = [_heading(8, t("cables.title")),
             _p(t("cables.ampacity", density=n(cables["settings"]["current_density_a_mm2"], 1)), NOTICE),
             _p(t("cables.coupling"), SMALL)]
    story += [_p(t(note["key"], **note["params"]), NOTICE) for note in ctx["cable_notes"]]
    story.append(_table(rows, [44, 20, 18, 22, 28, 18, 24], fail_rows=fail_rows))
    if cables["overall"] == "fail":
        story.append(_p(t("cables.too_large"), NOTICE))
    story.append(_p(t("cables.total_loss", value=n(cables["total_loss_w"], 1)), SMALL))
    story.append(_p(t("cables.note.strings"), SMALL))
    return story


def _protection(ctx):
    t, n = ctx["t"], ctx["n"]
    devices = ctx["protection"]["devices"]
    rows = [[t("protection.col.device"), t("protection.col.min"), t("protection.col.max"),
             t("protection.col.rating"), t("protection.col.voltage"),
             t("protection.col.status")]]
    for d in devices:
        label = _cap(t("device." + d["name"])) + (f" x {d['count']}" if d["count"] > 1 else "")
        skip = d["status"] == "not_required"
        status = (t("protection.status.not_required") if skip else t("status." + d["status"]))
        rows.append([label,
                     "-" if skip else n(d["min_rating_a"], 1),
                     "-" if skip or d["max_rating_a"] is None else n(d["max_rating_a"], 1),
                     str(d["suggested_rating_a"]) if d["suggested_rating_a"] else "-",
                     "-" if skip else n(d["voltage_min_v"]), status])
    fail_rows = [i for i, d in enumerate(devices, start=1) if d["status"] == "fail"]
    story = [_heading(9, t("protection.title")), _p(t("protection.warning"), NOTICE),
             _table(rows, [48, 22, 22, 24, 30, 28], fail_rows=fail_rows)]
    for d in devices:
        notes = " ".join(t(note["key"], **note["params"]) for note in d["notes"])
        story.append(_p(f"{_cap(t('device.' + d['name']))}: {notes}", SMALL))
    return story


def _warnings(ctx):
    t = ctx["t"]
    solar, resource = ctx["solar"], ctx["solar"]["resource"]
    items = []
    for warning in solar["warnings"]:
        items.append(t("solar.warning.fallback", provider=resource["provider"])
                     if warning == "fallback" else t("solar.warning." + warning))
    statuses = ctx["selection"]["statuses"]
    if "illustrative" in statuses:
        items.append(t("equip.warning.illustrative"))
    if "user_entered" in statuses:
        items.append(t("equip.warning.user_entered"))
    for c in ctx["result"]["checks"]:
        if c["status"] != "pass":
            items.append(f"{t('status.' + c['status'])}: {t(c['key'], **c['params'])}")
    items += [t(note["key"], **note["params"]) for note in ctx["cable_notes"]]
    if ctx["cables"]["overall"] == "fail":
        items.append(t("cables.too_large"))
    for d in ctx["protection"]["devices"]:
        if d["status"] == "fail":
            notes = " ".join(t(x["key"], **x["params"]) for x in d["notes"])
            items.append(f"{_cap(t('device.' + d['name']))}: {notes}")
    story = [_heading(10, t("report.section.warnings"))]
    story += [_bullet(item) for item in items] or [_p(t("report.warnings.none"))]
    story.append(_p(t("report.section.limits"), SUBHEADING))
    story += [_bullet(t(f"report.limit.{i}")) for i in range(1, 7)]
    return story


def _references(ctx):
    t = ctx["t"]
    provider = ctx["solar"]["resource"]["provider"]
    keys = []
    if provider == "PVGIS":
        keys.append("pvgis")
    elif provider == "NASA POWER":
        keys.append("nasa")
    keys += ["iec_712", "iec_552", "iec_228", "iec_61730", "iec_60269"]
    story = [_heading(11, t("report.section.references"))]
    story += [_bullet(t("report.ref." + key)) for key in keys]
    story.append(_p(t("report.ref.note"), SMALL))
    return story


def _footer_drawer(text):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(SLATE)
        canvas.drawString(PAGE_MARGIN, 10 * mm, pdf_text(text))
        canvas.drawRightString(A4[0] - PAGE_MARGIN, 10 * mm, str(doc.page))
        canvas.restoreState()
    return draw


def build_report(ctx):
    """The PDF report (bytes) of an analysed project.

    ctx: the analysis (kind, values, requirements, solar, result, selection, cables,
    cable_notes, protection) plus t, n, g (language tools) and generated_at.
    """
    t = ctx["t"]
    story = []
    for section in (_header, _solar, _load, _design, _equipment, _method, _checks,
                    _cables, _protection, _warnings, _references):
        story += section(ctx)
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=PAGE_MARGIN, rightMargin=PAGE_MARGIN,
        topMargin=16 * mm, bottomMargin=18 * mm, title=pdf_text(t("report.title")),
        author=PRODUCT_NAME, subject=pdf_text(t("report.type." + ctx["kind"])))
    footer = _footer_drawer(t("report.footer"))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()