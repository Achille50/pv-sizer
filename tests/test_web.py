from fastapi.testclient import TestClient
from web.main import app

client = TestClient(app)

VALID = {
    "peak_sun_hours": "5", "autonomy_days": "2",
    "depth_of_discharge": "50", "system_voltage_v": "24",
    "row_name": ["Fan", "LED lamp", "Fridge", "", "", ""],
    "row_watts": ["60", "9", "100", "", "", ""],
    "row_hours": ["5", "6", "8", "", "", ""],
    "row_quantity": ["1", "4", "1", "", "", ""],
    "row_surge": ["1", "1", "4", "", "", ""],
}

GRID_VALID = {
    "consumption": ["300"] * 12, "psh": ["5"] * 12,
    "self_consumption": "50", "export_allowed": "yes",
}
def test_home_page_loads():
    r = client.get("/")
    assert r.status_code == 200
    assert "Off-grid system" in r.text


def test_valid_submission_shows_results():
    r = client.post("/offgrid", data=VALID)
    assert r.status_code == 200
    assert "1316" in r.text


def test_bad_number_shows_error_and_keeps_form():
    r = client.post("/offgrid", data={**VALID, "row_watts": ["abc", "9", "100", "", "", ""]})
    assert r.status_code == 400
    assert "must be a number" in r.text
    assert "Fridge" in r.text


def test_engine_error_is_shown():
    r = client.post("/offgrid", data={**VALID, "row_hours": ["25", "6", "8", "", "", ""]})
    assert r.status_code == 400
    assert "between 0 and 24" in r.text

def test_new_row_endpoint_returns_a_table_row():
    r = client.get("/offgrid/row")
    assert r.status_code == 200
    assert "<tr>" in r.text
    assert 'name="row_watts"' in r.text


def test_variable_number_of_rows():
    data = {
        **VALID,
        "row_name": ["Fan", "LED lamp", "Fridge", "Radio"],
        "row_watts": ["60", "9", "100", "10"],
        "row_hours": ["5", "6", "8", "2"],
        "row_quantity": ["1", "4", "1", "1"],
        "row_surge": ["1", "1", "4", "1"],
    }
    r = client.post("/offgrid", data=data)
    assert r.status_code == 200
    assert "1336" in r.text   # 1316 + 10 W x 2 h
    GRID_VALID = {
    "consumption": ["300"] * 12, "psh": ["5"] * 12,
    "self_consumption": "50", "export_allowed": "yes",
}


def test_grid_page_loads():
    r = client.get("/grid")
    assert r.status_code == 200
    assert "Grid-connected system" in r.text


def test_grid_submission_shows_results():
    r = client.post("/grid", data=GRID_VALID)
    assert r.status_code == 200
    assert "4088" in r.text
    assert "2800" in r.text


def test_grid_export_choice_required_shows_error():
    r = client.post("/grid", data={**GRID_VALID, "export_allowed": ""})
    assert r.status_code == 400
    assert "Choose whether" in r.text

def test_save_offgrid_downloads_a_project_file():
    r = client.post("/save/offgrid", data={**VALID, "project_name": "Clinic"})
    assert r.status_code == 200
    assert 'filename="Clinic.json"' in r.headers["content-disposition"]
    assert r.json()["type"] == "offgrid"
    assert r.json()["values"]["project_name"] == "Clinic"


def test_save_unknown_kind_is_404():
    assert client.post("/save/other", data={}).status_code == 404


def test_open_page_loads():
    assert client.get("/open").status_code == 200


def test_open_project_fills_the_form():
    saved = client.post("/save/offgrid", data={**VALID, "project_name": "Clinic"})
    files = {"project_file": ("clinic.json", saved.content, "application/json")}
    r = client.post("/open", files=files)
    assert r.status_code == 200
    assert "Clinic" in r.text
    assert "Project loaded" in r.text


def test_open_invalid_file_shows_error():
    files = {"project_file": ("x.json", b"not json", "application/json")}
    r = client.post("/open", files=files)
    assert r.status_code == 400
    assert "not a valid" in r.text