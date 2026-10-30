import copy
import json
import pytest
from web.forms import DEFAULT_VALUES, DEFAULT_GRID_VALUES, BLANK_ROW
from web.projects import (dump_project, load_project, project_filename,
                          FORMAT, VERSION, MAX_BYTES, MAX_ROWS)


def make(kind, values):
    return json.dumps({"format": FORMAT, "version": VERSION,
                       "type": kind, "values": values}).encode("utf-8")


def test_offgrid_round_trip():
    values = {**DEFAULT_VALUES, "project_name": "Village clinic"}
    project = load_project(dump_project("offgrid", values).encode("utf-8"))
    assert project["type"] == "offgrid"
    assert project["values"] == values


def test_grid_round_trip():
    values = {**DEFAULT_GRID_VALUES, "export_allowed": "yes"}
    project = load_project(dump_project("grid", values).encode("utf-8"))
    assert project["type"] == "grid"
    assert project["values"] == values


def test_rejects_text_that_is_not_json():
    with pytest.raises(ValueError, match="not a valid"):
        load_project(b"hello")


def test_rejects_wrong_format():
    with pytest.raises(ValueError, match="not a valid"):
        load_project(json.dumps({"format": "other"}).encode("utf-8"))


def test_rejects_wrong_number_of_months():
    values = {**DEFAULT_GRID_VALUES, "consumption": ["300"] * 11}
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("grid", values))


def test_rejects_unknown_export_value():
    values = {**DEFAULT_GRID_VALUES, "export_allowed": "maybe"}
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("grid", values))


def test_rejects_non_text_values():
    rows = copy.deepcopy(DEFAULT_VALUES["rows"])
    rows[0]["watts"] = 60   # a number, not a string
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("offgrid", {**DEFAULT_VALUES, "rows": rows}))


def test_rejects_too_many_rows():
    rows = [dict(BLANK_ROW)] * (MAX_ROWS + 1)
    with pytest.raises(ValueError, match="not a valid"):
        load_project(make("offgrid", {**DEFAULT_VALUES, "rows": rows}))


def test_rejects_huge_file():
    with pytest.raises(ValueError, match="too large"):
        load_project(b" " * (MAX_BYTES + 1))


def test_filename_is_made_safe():
    assert project_filename("Village clinic!") == "Village-clinic"
    assert project_filename("") == "pv-project"
    assert "/" not in project_filename("../../etc")