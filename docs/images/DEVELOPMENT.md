# Development notes

## Setup and tests

```
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py -m pytest
```

Use lowercase flags (`py -m pytest`). To see only failures in short form:
`py -m pytest -q --tb=line 2>&1 | Select-Object -Last 30`.

## Testing conventions

- Engineering tests compare with **hand-calculated** values written in the test, not with the
  implementation's own formula.
- No test uses the network. Providers are replaced by fakes (`Provider(name, fetch, uses_tilt)`)
  and fixtures are **synthetic** files in `tests/fixtures/`.
- Real provider samples (`tools/` scripts save them as `tests/fixtures/pvgis_v6_*` and
  `nasa_power_*`) are kept out of Git. Tests that use them skip when they are missing.
- Never put a very long string in a pytest parameter list: on Windows it breaks the test name.
- Pages can only show text that exists in the locale files; `tests/test_i18n.py` fails when a
  key is missing or a placeholder differs between languages.

## Adding a translation key

1. Use `t("some.key")` in the template.
2. Add the English text to a `web/locales/en*.json` file and the French text to a `fr*.json`
   file (a key must not appear in two files). Error and check messages: English in
   `engine/messages.py`.
3. Run the tests.

## Git

- Small commits with an imperative message, for example `Add cable sizing with voltage drop`.
- `git status` before `git add .`; check that no `data/cache/` or real provider sample appears.
- Backup of the whole history in one file: `git bundle create ..\pv-sizer-backup.bundle --all`.
- Keep `CHECKPOINTS.md` current: finished, slipped, moves to next week.

## Problems met and their causes

| Symptom | Cause |
|---|---|
| `IndentationError` after pasting | The pasted block kept the old indentation; replace whole lines |
| `TemplateNotFound` | A template file is missing, misspelled or in the wrong folder |
| `unexpected '%'` in a template | A `{% set %}` pasted into the middle of a multi-line `{% set %}` |
| `builtin_function_or_method is not iterable` | A dict key named `items` clashes with `dict.items` in Jinja: use `x["items"]` |
| Tests fail at the same moment everywhere | One shared file is broken: read the first traceback only |
| Server starts but the page is blank or old | File not saved: turn on Auto Save in VS Code |