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