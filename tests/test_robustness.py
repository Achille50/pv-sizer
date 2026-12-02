import pytest
from fastapi.testclient import TestClient

import web.main as main
from solar.resource import manual_resource
from solar.service import Provider

GARBAGE = ["nan", "inf", "1e999", "1e308", "-1", "abc", "", "x" * 3000]

BASE = {"latitude": "6.37", "longitude": "2.43", "autonomy_days": "2",
        "depth_of_discharge": "50", "system_voltage_v": "24",
        "row_name": ["Fan"], "row_watts": ["60"], "row_hours": ["5"],
        "row_quantity": ["1"], "row_surge": ["1"]}
GRID_BASE = {"latitude": "6.37", "longitude": "2.43", "consumption": ["300"] * 12,
             "self_consumption": "50", "export_allowed": "yes"}

OFFGRID_FIELDS = ["autonomy_days", "depth_of_discharge", "system_voltage_v", "latitude",
                  "tilt", "loss_soiling", "cable_length_pv_array", "cable_density",
                  "custom_equipment"]
ROW_FIELDS = ["row_watts", "row_hours", "row_quantity", "row_surge"]


@pytest.fixture
def client(monkeypatch):
    # the solar provider is faked: no test touches the network or the real cache
    provider = Provider("PVGIS", lambda lat, lon, tilt, orientation: manual_resource([5.0] * 12), True)
    monkeypatch.setattr(main, "SOLAR_PROVIDERS", (provider,))
    monkeypatch.setattr(main, "SOLAR_CACHE", None)
    return TestClient(main.app)   # an unhandled error would raise and fail the test


def answered(response):
    return response.status_code in (200, 400)


@pytest.mark.parametrize("payload", GARBAGE)
@pytest.mark.parametrize("field", OFFGRID_FIELDS)
def test_offgrid_fields_never_crash_the_server(client, field, payload):
    assert answered(client.post("/offgrid", data={**BASE, field: payload}))


@pytest.mark.parametrize("payload", GARBAGE)
@pytest.mark.parametrize("field", ROW_FIELDS)
def test_appliance_rows_never_crash_the_server(client, field, payload):
    assert answered(client.post("/offgrid", data={**BASE, field: [payload]}))


@pytest.mark.parametrize("payload", GARBAGE)
@pytest.mark.parametrize("field", ["self_consumption", "latitude", "export_allowed"])
def test_grid_fields_never_crash_the_server(client, field, payload):
    assert answered(client.post("/grid", data={**GRID_BASE, field: payload}))


@pytest.mark.parametrize("payload", GARBAGE)
def test_grid_months_never_crash_the_server(client, payload):
    data = {**GRID_BASE, "consumption": [payload] + ["300"] * 11}
    assert answered(client.post("/grid", data=data))


@pytest.mark.parametrize("payload", GARBAGE)
def test_custom_equipment_fields_never_crash_the_server(client, payload):
    data = {"equipment_kind": "offgrid", "custom_equipment": "", "new_category": "pv_module",
            "new_name": payload or "x", "spec_wp": payload, "spec_voc": payload,
            "spec_vmp": "18", "spec_isc": "6", "spec_imp": "5", "spec_temp_coeff_voc": payload}
    assert client.post("/equipment/add", data=data).status_code == 200


@pytest.mark.parametrize("text", ["", "null", "[]", "{}", "42", '{"format": "pv-sizer-project"}',
                                  '{"format": "pv-sizer-project", "version": 1, "type": "x"}',
                                  "x" * 5000])
@pytest.mark.parametrize("route", ["/report/pdf", "/export/json", "/export/csv"])
def test_damaged_project_data_gives_a_clear_error(client, route, text):
    response = client.post(route, data={"project_json": text})
    assert response.status_code == 400
    assert "not a valid project file" in response.text


@pytest.mark.parametrize("content", [b"", b"\xff\xfe\x00", b"{" * 2000, b"[" * 2000])
def test_damaged_uploaded_files_give_a_clear_error(client, content):
    files = {"project_file": ("x.json", content, "application/json")}
    assert client.post("/open", files=files).status_code == 400


def test_too_many_appliance_rows_are_refused(client):
    data = {**BASE, "row_name": ["x"] * 101, "row_watts": ["5"] * 101, "row_hours": ["1"] * 101,
            "row_quantity": ["1"] * 101, "row_surge": ["1"] * 101}
    response = client.post("/offgrid", data=data)
    assert response.status_code == 400 and "At most 100 appliance rows" in response.text

@pytest.mark.parametrize("payload", GARBAGE)
def test_place_search_never_crashes_the_server(client, monkeypatch, payload):
    from tests.test_places import Fetch
    from places.nominatim import PlaceSearch
    monkeypatch.setattr("web.main.PLACE_SEARCH", PlaceSearch(Path("data/cache/test-geocode-unused"), fetch=Fetch()))
    assert answered(client.post("/place/search", data={"place_query": payload}))

@pytest.mark.parametrize("payload", GARBAGE)
def test_place_search_never_crashes_the_server(client, monkeypatch, payload):
    class Quiet:
        def search(self, query, lang):
            return []
    monkeypatch.setattr("web.main.PLACE_SEARCH", Quiet())
    assert answered(client.post("/place/search", data={"place_query": payload}))