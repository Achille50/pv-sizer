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
- No test uses the network. Providers are replaced by fakes (`Provider(name, fetch, uses_tilt)`,
  `PlaceSearch(..., fetch=...)`) and fixtures are **synthetic** files in `tests/fixtures/`.
- Real provider samples (`tools/` scripts save them as `tests/fixtures/pvgis_v6_*` and
  `nasa_power_*`) are kept out of Git. Tests that use them skip when they are missing.
- Never put a very long string in a pytest parameter list: on Windows it breaks the test name.
- Pages can only show text that exists in the locale files; `tests/test_i18n.py` fails when a
  key is missing or a placeholder differs between languages.
- `tests/test_security.py` fails when a template contains an inline script, an event handler
  attribute or a style block: use a `data-` attribute and `web/static/ui.js` instead.

## Adding a translation key

1. Use `t("some.key")` in the template.
2. Add the English text to a `web/locales/en*.json` file and the French text to a `fr*.json`
   file (a key must not appear in two files). Error and check messages: English in
   `engine/messages.py`.
3. Run the tests.

## Security checks

```
py -m pip install pip-audit bandit
py -m pip_audit
py -m bandit -r engine catalog solar places reports web -q
```

Install them without re-freezing `requirements.txt`: the file keeps only what the project needs.
When a finding is a false positive, put the explanation on its own comment line and keep the
suppression comment to the test id alone, for example `# nosec B105`. Bandit reads every word
after `nosec` as a test name.

## Git

- Small commits with an imperative message, for example `Add cable sizing with voltage drop`.
- `git status --short` before `git add .`; check that no `data/cache/`, `__pycache__` or real
  provider sample appears.
- Commit identity: use the GitHub no-reply address, not a personal e-mail
  (`git config user.email "<id>+<user>@users.noreply.github.com"`).
- Backup of the whole history in one file, stored outside the repository:
  `git bundle create ..\pv-sizer-backup.bundle --all`.
- Never force-push. Check the remote with `git ls-remote origin` before the first push, and create
  the GitHub repository empty (no README, licence or ignore file).
- Keep `CHECKPOINTS.md` current: finished, slipped, moves to next week.

## Problems met and their causes

| Symptom | Cause |
|---|---|
| `IndentationError` after pasting | The pasted block kept the old indentation; replace whole lines |
| `TemplateNotFound` | A template file is missing, misspelled or in the wrong folder |
| `unexpected '%'` in a template | A `{% set %}` pasted into the middle of a multi-line `{% set %}` |
| `builtin_function_or_method is not iterable` | A dict key named `items` clashes with `dict.items` in Jinja: use `x["items"]` |
| Tests fail at the same moment everywhere | One shared file is broken: read the first traceback only |
| Server starts but the page is blank or old | File not saved (turn on Auto Save in VS Code), or the style sheet is cached (Ctrl+F5) |
| Text such as `âœ•` when printing a template | `Get-Content` read a UTF-8 file as Windows-1252; the file is fine (add `-Encoding utf8`) |
| Red error and lost output in the terminal | PSReadLine bug with long wrapped lines and held Backspace; press Esc instead |
| Map or place search does nothing | No internet; typing the coordinates always works |
| Documentation files saved in `docs/images/` | The files were created from the wrong folder; move them with `git mv` |
