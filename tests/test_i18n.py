import re
from pathlib import Path

from engine.errors import UserError
from engine.gridtied import DEFAULTS as GRID_DEFAULTS
from engine.messages import MESSAGES
from engine.offgrid import DEFAULTS
from engine.validation import MONTH_NAMES
from web.i18n import (LANGUAGES, TRANSLATIONS, format_number, translate,
                      translate_error)
from catalog.schema import CATEGORIES, CHEMISTRIES, STATUSES
from catalog.custom import FORM_FIELDS
from engine.losses import LOSS_NAMES
from engine.cables import CIRCUITS
from engine.protection import DEVICES

ROOT = Path(__file__).parent.parent
TEMPLATES = ROOT / "web" / "templates"
PLACEHOLDER = re.compile(r"\{(\w+)(?::[^}]*)?\}")


def test_both_languages_have_the_same_keys():
    en, fr = set(TRANSLATIONS["en"]), set(TRANSLATIONS["fr"])
    assert en == fr, f"missing in fr: {en - fr}; missing in en: {fr - en}"


def test_no_empty_translations():
    for lang in LANGUAGES:
        assert all(text.strip() for text in TRANSLATIONS[lang].values())


def test_placeholders_match_between_languages():
    for key, text in TRANSLATIONS["en"].items():
        fr_text = TRANSLATIONS["fr"][key]
        assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(fr_text)), key


def test_every_key_used_in_templates_exists():
    used = set()
    for path in TEMPLATES.glob("*.html"):
        source = path.read_text(encoding="utf-8")
        used |= set(re.findall(r"""\bt\(\s*["']([\w.]+)["']\s*[,)]""", source))
    assert used, "no translation keys found in templates"
    assert not used - set(TRANSLATIONS["en"]), used - set(TRANSLATIONS["en"])


def test_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for status in ("pass", "warn", "fail"):
        assert f"status.{status}" in en
    names = {**DEFAULTS, **GRID_DEFAULTS}
    names.update(self_consumption_fraction=0, export_allowed=0)
    for name in names:
        assert f"assumption.{name}" in en, name
    for month in MONTH_NAMES:
        assert f"month.{month.lower()}" in en, month


def test_error_keys_used_in_code_exist():
    used = set()
    for folder in ("engine", "web", "solar", "catalog"):
        for path in (ROOT / folder).glob("*.py"):
            if path.name == "messages.py":
                continue
            used |= set(re.findall(r'"(err\.\w+)"', path.read_text(encoding="utf-8")))
    assert used
    assert not used - set(MESSAGES), used - set(MESSAGES)


def test_translate_with_placeholders():
    params = dict(total=4, series=4, parallel=1, wp=400)
    assert translate("en", "results.array_value", **params).startswith("4 modules (4 in series")
    assert "en série" in translate("fr", "results.array_value", **params)


def test_unknown_language_falls_back_to_english():
    assert translate("de", "nav.grid") == translate("en", "nav.grid")


def test_unknown_key_returns_the_key():
    assert translate("en", "does.not.exist") == "does.not.exist"


def test_french_numbers_use_a_decimal_comma():
    assert format_number(20.833, "fr", 1) == "20,8"
    assert format_number(20.833, "en", 1) == "20.8"


def test_floats_inside_french_messages_use_a_decimal_comma():
    text = translate("fr", "check.controller_current.ok", rating=40, needed=20.833)
    assert "20,8 A" in text
    assert "20,8" not in translate("en", "check.controller_current.ok", rating=40, needed=20.833)


def test_translate_error_in_french():
    exc = UserError("err.hours_range", name="Fan")
    assert translate_error("fr", exc) == "Fan : les heures par jour doivent être comprises entre 0 et 24"


def test_month_in_error_is_translated():
    assert "mars" in translate_error("fr", UserError("err.consumption_nan", month="Mar"))


def test_plain_value_error_gets_a_generic_message():
    assert "boom" in translate_error("fr", ValueError("boom"))
    assert "boom" in translate_error("en", ValueError("boom"))

def test_solar_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for origin in ("live", "cache", "stale_cache", "manual"):
        assert f"solar.origin.{origin}" in en
    for warning in ("manual", "fallback", "horizontal_plane", "stale"):
        assert f"solar.warning.{warning}" in en
    for mode in ("guided", "engineering"):
        assert f"nav.mode.{mode}" in en

def test_equipment_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for category in CATEGORIES:
        assert f"equip.category.{category}" in en
    for status in STATUSES:
        assert f"equip.status.{status}" in en
    for chemistry in CHEMISTRIES:
        assert f"equip.chemistry.{chemistry}" in en
    for reason in ("none", "string_voc_cold", "string_vmp_hot", "array_isc", "controller_power",
                   "controller_current", "inverter_dc_voltage", "inverter_continuous",
                   "inverter_surge", "no_string_layout"):
        assert f"reject.{reason}" in en

def test_custom_equipment_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for fields in FORM_FIELDS.values():
        for spec, *_ in fields:
            assert f"custom.field.{spec}" in en, spec
    for spec in ("name", "chemistry", "battery_voltages", "max_pv_power_w", "dc_voltage_v"):
        assert f"custom.field.{spec}" in en, spec


def test_specification_names_in_errors_are_translated():
    error = UserError("err.equip_field_missing", field="wp")
    assert translate_error("en", error) == "Specification rated power is missing"
    assert "puissance nominale" in translate_error("fr", error)

def test_loss_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for names in LOSS_NAMES.values():
        for name in names:
            assert f"loss.{name}" in en, name


def test_loss_names_in_errors_are_translated():
    error = UserError("err.loss_nan", loss="soiling")
    assert translate_error("en", error) == "The soiling loss must be a number"
    assert translate_error("fr", error) == "Perte salissures : la valeur doit être un nombre"


def test_cable_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for names in CIRCUITS.values():
        for name in names:
            assert f"cable.circuit.{name}" in en, name
    for limit in ("drop", "current"):
        assert f"cables.limited.{limit}" in en

def test_circuit_names_in_errors_are_translated():
    error = UserError("err.cable_length_nan", circuit="pv_array")
    assert translate_error("en", error) == "Cable length (solar array wiring) must be a number"
    assert translate_error("fr", error) == (
        "Longueur de câble (câblage du champ photovoltaïque) : la valeur doit être un nombre")

def test_protection_dynamic_keys_exist():
    en = TRANSLATIONS["en"]
    for names in DEVICES.values():
        for name in names:
            assert f"device.{name}" in en, name
    for key in ("string_not_required", "module_limit_applied", "module_limit_unknown",
                "no_rating_in_range", "above_range", "rule_string", "rule_array",
                "rule_basic", "voltage_cold", "battery_voltage"):
        assert f"prot.note.{key}" in en, key

def test_report_keys_exist():
    en = TRANSLATIONS["en"]
    for kind in ("offgrid", "grid"):
        assert f"report.type.{kind}" in en
    for i in range(1, 7):
        assert f"report.limit.{i}" in en
    for key in ("pvgis", "nasa", "iec_712", "iec_552", "iec_228", "iec_61730",
                "iec_60269", "note"):
        assert f"report.ref.{key}" in en, key
    for key in ("intro", "load", "pv", "modules", "battery", "inverter", "controller",
                "yield", "required", "production", "losses", "cables", "protection"):
        assert f"report.method.{key}" in en, key

def test_whole_numbers_have_no_trailing_zero_in_messages():
    english = translate("en", "check.string_voc_cold.ok", voc=52.1, limit=100.0)
    french = translate("fr", "check.string_voc_cold.ok", voc=52.1, limit=100.0)
    assert "(100 V)" in english and "100.0" not in english
    assert "52,1 V" in french and "(100 V)" in french
    assert "0,8-1,3" in translate("fr", "check.dc_ac_ratio.ok", ratio=0.8, low=0.8, high=1.3)