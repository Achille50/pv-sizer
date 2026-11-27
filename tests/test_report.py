import asyncio
import csv
import io
import json
from pathlib import Path

import pytest

import web.main as main
from reports.export import export_rows, results_to_csv, results_to_json
from reports.pdf import build_report
from reports.text import REPLACEMENTS, pdf_text
from solar.resource import parse_pvgis_performance
from solar.service import Provider
from web.forms import DEFAULT_GRID_VALUES, DEFAULT_VALUES
from web.i18n import LANGUAGES, TRANSLATIONS, number_formatter, translator, value_formatter

FIXTURES = Path(__file__).parent / "fixtures"


def synthetic_resource():
    data = json.loads(
        (FIXTURES / "synthetic_pvgis_v6_response.json").read_text(encoding="utf-8"))
    return parse_pvgis_performance(
        data, latitude=6.37, longitude=2.43, tilt=10, orientation=180,
        database="SARAH-3", retrieved_at="2026-11-05T12:00:00+00:00")


def make_ctx(monkeypatch, kind="offgrid", lang="en", **changes):
    resource = synthetic_resource()
    provider = Provider("PVGIS", lambda lat, lon, tilt, orientation: resource, True)
    monkeypatch.setattr(main, "SOLAR_PROVIDERS", (provider,))
    monkeypatch.setattr(main, "SOLAR_CACHE", None)
    base = DEFAULT_VALUES if kind == "offgrid" else {**DEFAULT_GRID_VALUES, "export_allowed": "yes"}
    values = {**base, "latitude": "6.37", "longitude": "2.43", "project_name": "Clinic", **changes}
    analysis = asyncio.run(main.analyze(kind, values, lang))
    return {**analysis, "t": translator(lang), "n": number_formatter(lang),
            "g": value_formatter(lang), "lang": lang, "generated_at": "2026-11-25 10:00"}


def pdf_pages(data):
    pypdf = pytest.importorskip("pypdf")
    return pypdf.PdfReader(io.BytesIO(data)).pages


def pdf_text_of(data):
    return "\n".join(page.extract_text() for page in pdf_pages(data))


# --- text safety ---
def test_unsupported_symbols_are_replaced_and_accents_are_kept():
    assert pdf_text("Iz ≥ In") == "Iz >= In"
    assert pdf_text("Énergie journalière × 2 m² à 25 °C") == "Énergie journalière × 2 m2 à 25 °C"
    assert pdf_text("emoji ☀") == "emoji ?"


def test_every_translation_can_be_drawn_in_the_pdf_font():
    for lang in LANGUAGES:
        for key, text in TRANSLATIONS[lang].items():
            cleaned = text
            for old, new in REPLACEMENTS.items():
                cleaned = cleaned.replace(old, new)
            try:
                cleaned.encode("cp1252")
            except UnicodeEncodeError as error:
                pytest.fail(f"{lang} / {key}: {error}")


# --- the PDF ---
def test_offgrid_pdf_is_a_valid_multi_page_document(monkeypatch):
    data = build_report(make_ctx(monkeypatch))
    assert data.startswith(b"%PDF") and b"%%EOF" in data[-1024:]
    assert len(pdf_pages(data)) >= 2


def test_offgrid_pdf_contains_the_main_results(monkeypatch):
    text = pdf_text_of(build_report(make_ctx(monkeypatch)))
    for expected in ("Preliminary PV system sizing report", "Clinic", "PVGIS", "SARAH-3",
                     "1316", "382 Wp", "0.689", "Protection devices", "Cable sizing",
                     "Performance losses", "References", "Illustrative sample data"):
        assert expected in text, expected


def test_grid_pdf_contains_the_main_results(monkeypatch):
    text = pdf_text_of(build_report(make_ctx(monkeypatch, kind="grid")))
    for expected in ("Grid-connected system", "3679", "Protection devices", "Cable sizing"):
        assert expected in text, expected
    assert "Battery protection" not in text


def test_french_pdf_uses_french_text_and_decimal_commas(monkeypatch):
    text = pdf_text_of(build_report(make_ctx(monkeypatch, lang="fr")))
    for expected in ("Rapport préliminaire", "Dispositifs de protection", "0,689",
                     "Dimensionnement des câbles"):
        assert expected in text, expected


def test_user_text_cannot_break_the_pdf(monkeypatch):
    rows = [{"name": "R&D <fan>", "watts": "60", "hours": "5", "quantity": "1", "surge": "1"}]
    text = pdf_text_of(build_report(make_ctx(monkeypatch, rows=rows, project_name="A&B <test>")))
    assert "R&D" in text and "A&B" in text


def test_manual_solar_data_is_labelled_in_the_report(monkeypatch):
    ctx = make_ctx(monkeypatch, manual_solar="on", psh=["4.5"] * 12, latitude="", longitude="")
    text = pdf_text_of(build_report(ctx))
    assert "User-provided" in text and "Manual data" in text


# --- the exports ---
def lookup(rows):
    return {(section, item): (value, unit) for section, item, value, unit in rows}


def test_csv_rows_carry_the_key_results(monkeypatch):
    rows = export_rows(make_ctx(monkeypatch))
    data = lookup(rows)
    assert data[("summary", "daily_energy_wh")] == ("1316", "Wh/day")
    assert data[("summary", "performance_ratio")][0] == "0.689479"
    assert data[("summary", "system_voltage_v")] == ("24", "V")
    assert data[("solar", "provider")][0] == "PVGIS"
    assert data[("cables", "battery_inverter_section_mm2")] == ("25", "mm2")
    assert data[("protection", "battery_inverter_rating_a")] == ("80", "A")
    assert len([r for r in rows if r[1].startswith("monthly_psh_")]) == 12


def test_csv_text_is_valid_and_has_a_header(monkeypatch):
    text = results_to_csv(make_ctx(monkeypatch))
    parsed = list(csv.reader(io.StringIO(text)))
    assert parsed[0] == ["section", "item", "value", "unit"]
    assert all(len(row) == 4 for row in parsed)


def test_grid_csv_has_monthly_production(monkeypatch):
    data = lookup(export_rows(make_ctx(monkeypatch, kind="grid")))
    assert data[("summary", "annual_production_kwh")][0] == "3679.24"
    assert ("monthly", "production_kwh_jun") in data


def test_json_export_has_inputs_results_and_provenance(monkeypatch):
    data = json.loads(results_to_json(make_ctx(monkeypatch)))
    assert data["format"] == "pv-sizer-results" and data["system_type"] == "offgrid"
    assert data["project"]["project_name"] == "Clinic"
    assert data["result"]["load"]["daily_wh"] == 1316
    assert data["solar"]["provider"] == "PVGIS"
    assert data["solar_origin"] == "live"