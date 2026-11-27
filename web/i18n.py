import json
import string
from pathlib import Path

from engine.errors import UserError
from engine.messages import MESSAGES

LOCALES_DIR = Path(__file__).parent / "locales"
LANGUAGES = ("en", "fr")
DEFAULT_LANGUAGE = "en"


def _load_language(code):
    """Merge en.json with en.*.json (same for every language)."""
    files = [LOCALES_DIR / f"{code}.json", *sorted(LOCALES_DIR.glob(f"{code}.*.json"))]
    table = {}
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        duplicates = table.keys() & data.keys()
        if duplicates:
            raise ValueError(f"{path.name}: keys defined twice: {sorted(duplicates)}")
        table.update(data)
    return table


TRANSLATIONS = {code: _load_language(code) for code in LANGUAGES}

# The English texts for errors and check messages live in the engine.
_clash = TRANSLATIONS["en"].keys() & MESSAGES.keys()
if _clash:
    raise ValueError(f"English keys defined in locale files and engine: {sorted(_clash)}")
TRANSLATIONS["en"].update(MESSAGES)


class _Formatter(string.Formatter):
    """Like str.format, but floats use a decimal comma in French."""

    def __init__(self, lang):
        self.lang = lang

    def format_field(self, value, format_spec):
        if isinstance(value, float) and not format_spec and value.is_integer():
            value = int(value)      # 100.0 is shown as 100
        text = super().format_field(value, format_spec)
        if self.lang == "fr" and isinstance(value, float):
            text = text.replace(".", ",")
        return text


def translate(lang, key, **params):
    """Text for a key; falls back to English, then to the key itself."""
    text = TRANSLATIONS.get(lang, {}).get(key) or TRANSLATIONS[DEFAULT_LANGUAGE].get(key)
    if text is None:
        return key   # a missing key is visible on the page instead of crashing
    return _Formatter(lang).format(text, **params) if params else text


def translate_error(lang, exc):
    """Translated text for an exception raised while processing user input."""
    if isinstance(exc, UserError):
        params = dict(exc.params)
        if "month" in params:   # month names are translated too
            params["month"] = translate(lang, "month." + params["month"].lower())
        label_key = "custom.field." + str(params.get("field", ""))
        if "circuit" in params:   # circuit names are translated too
            label = translate(lang, "cable.circuit." + str(params["circuit"]))
            params["circuit"] = label[:1].lower() + label[1:]
        if "loss" in params:   # loss names are translated too
            label = translate(lang, "loss." + str(params["loss"]))
            params["loss"] = label[:1].lower() + label[1:]
        if "field" in params and label_key in TRANSLATIONS["en"]:
            label = translate(lang, label_key)   # specification names too
            params["field"] = label[:1].lower() + label[1:]
        return translate(lang, exc.key, **params)
    return translate(lang, "err.unexpected", detail=str(exc))


def translator(lang):
    def t(key, **params):
        return translate(lang, key, **params)
    return t


def format_number(value, lang, digits=0):
    text = f"{value:.{digits}f}"
    return text.replace(".", ",") if lang == "fr" else text


def number_formatter(lang):
    def n(value, digits=0):
        return format_number(value, lang, digits)
    return n


def format_value(value, lang):
    """Any value as text; floats use a decimal comma in French."""
    text = str(value)
    return text.replace(".", ",") if lang == "fr" and isinstance(value, float) else text


def value_formatter(lang):
    def g(value):
        return format_value(value, lang)
    return g