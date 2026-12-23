from web.forms import FORM_DEFAULTS, GRID_FORM_DEFAULTS
from web.projects import dump_project
from fastapi.testclient import TestClient
from web.main import app
import json
from pathlib import Path
from engine.errors import UserError
from solar.nasa_power import parse_climatology
from solar.resource import parse_pvgis_performance 
from solar.service import Provider
from catalog.custom import build_item, dump_custom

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

MANUAL_FORM = {"equipment_mode": "manual", "eq_module": "mod-100",
               "eq_battery": "bat-lead-12-100", "eq_controller": "mppt-100-30",
               "eq_inverter": "inv-off-1500-24"}


def test_automatic_equipment_is_shown_with_status_badges(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert "Selected equipment" in r.text and "Illustrative sample data" in r.text
    assert "400 Wp" in r.text and "Next best combinations that pass the checks" in r.text


def test_manual_selection_controls_are_for_engineering_mode_only():
    assert "Choose from the catalog" not in TestClient(app).get("/").text
    engineering = TestClient(app)
    engineering.get("/mode/engineering", follow_redirects=True)
    assert "Choose from the catalog" in engineering.get("/").text


def test_manual_equipment_in_engineering_mode(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    engineering = TestClient(app)
    engineering.get("/mode/engineering", follow_redirects=True)
    r = engineering.post("/offgrid", data={**LOCATION, **MANUAL_FORM})
    assert r.status_code == 200
    assert "Equipment chosen by the user" in r.text
    assert "Next best combinations that pass the checks" not in r.text


def test_manual_mode_without_choices_shows_a_clear_error(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data={**LOCATION, "equipment_mode": "manual"})
    assert r.status_code == 400
    assert "Select a PV module from the catalog" in r.text


def test_french_equipment_panel(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data=LOCATION)
    assert "Équipement retenu" in r.text and "Données illustratives (exemple)" in r.text


def test_grid_results_show_the_equipment_too(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/grid", data={**GRID_VALID, "latitude": "6.37", "longitude": "2.43"})
    assert r.status_code == 200
    assert "Selected equipment" in r.text and "100 Wp" in r.text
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
    assert "3679" in r.text    # 2500 Wp (25 x 100 Wp, the best catalog match) x 1460 kWh/kWp
    assert "2500" in r.text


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

def test_default_language_is_english():
    r = TestClient(app).get("/")
    assert 'lang="en"' in r.text
    assert "Size the system" in r.text


def test_switching_to_french():
    french = TestClient(app)
    r = french.get("/lang/fr?next=/", follow_redirects=True)
    assert r.status_code == 200
    assert 'lang="fr"' in r.text
    assert "Dimensionner le système" in r.text


def test_french_results_use_decimal_comma():
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data=VALID)
    assert "20,8 A" in r.text
    assert "CONFORME" in r.text


def test_unknown_language_is_404():
    assert TestClient(app).get("/lang/xx", follow_redirects=False).status_code == 404


def test_language_switch_ignores_unsafe_redirect_target():
    r = TestClient(app).get("/lang/fr?next=https://other.example", follow_redirects=False)
    assert r.headers["location"] == "/"

def test_french_grid_page_is_translated():
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.get("/grid")
    assert "Système raccordé au réseau" in r.text
    assert "Données mensuelles" in r.text


def test_french_grid_results_and_checks():
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/grid", data=GRID_VALID)
    assert "Résultat : système raccordé au réseau" in r.text
    assert "CONFORME" in r.text
    assert "Autosuffisance" in r.text


def test_french_error_message():
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data={**VALID, "row_hours": ["25", "6", "8", "", "", ""]})
    assert r.status_code == 400
    assert "comprises entre 0 et 24" in r.text

def test_french_grid_sun_hours_error():
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    data = {**GRID_VALID, "psh": ["5"] * 5 + ["13"] + ["5"] * 6}
    r = french.post("/grid", data=data)
    assert r.status_code == 400
    assert "doivent être supérieures à 0" in r.text

FIXTURES = Path(__file__).parent / "fixtures"
LOCATION = {**{k: v for k, v in VALID.items() if k != "peak_sun_hours"},
            "latitude": "6.37", "longitude": "2.43"}


def synthetic_pvgis():
    data = json.loads((FIXTURES / "synthetic_pvgis_v6_response.json").read_text(encoding="utf-8"))
    return parse_pvgis_performance(
        data, latitude=6.37, longitude=2.43, tilt=10, orientation=180,
        database="SARAH-3", retrieved_at="2026-11-05T12:00:00+00:00")


def synthetic_nasa():
    data = json.loads(
        (FIXTURES / "synthetic_nasa_power_climatology.json").read_text(encoding="utf-8"))
    return parse_climatology(data, latitude=6.37, longitude=2.43,
                             retrieved_at="2026-11-05T12:00:00+00:00")


def fake_provider(name, result, uses_tilt=True):
    def fetch(latitude, longitude, tilt, orientation):
        if isinstance(result, Exception):
            raise result
        return result
    return Provider(name, fetch, uses_tilt)


def use_providers(monkeypatch, *providers):
    monkeypatch.setattr("web.main.SOLAR_PROVIDERS", providers)
    monkeypatch.setattr("web.main.SOLAR_CACHE", None)


def down(name):
    return UserError("err.solar_unreachable", provider=name, detail="timed out")


def test_location_fetches_solar_data_and_shows_the_source(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert "1316" in r.text and "PVGIS" in r.text and "SARAH-3" in r.text
    assert "2021" in r.text                      # the data period


def test_fallback_provider_is_named_with_warnings(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", down("PVGIS")),
                  fake_provider("NASA POWER", synthetic_nasa(), False))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert "NASA POWER" in r.text and "was used instead" in r.text
    assert "horizontal plane" in r.text.lower() and "CC BY 4.0" in r.text


def test_all_providers_failing_shows_a_clear_error_and_keeps_the_form(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", down("PVGIS")),
                  fake_provider("NASA POWER", down("NASA POWER"), False))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 400
    assert "No solar data could be retrieved" in r.text
    assert "Fridge" in r.text


def test_preview_shows_the_data_source_without_sizing(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/solar/preview", data={"latitude": "6.37", "longitude": "2.43"})
    assert r.status_code == 200
    assert "SARAH-3" in r.text and "1316" not in r.text


def test_preview_without_a_location_explains_what_is_missing(monkeypatch):
    use_providers(monkeypatch)
    r = TestClient(app).post("/solar/preview", data={})
    assert r.status_code == 200 and "latitude and longitude" in r.text


def test_guided_mode_hides_the_manual_override_and_engineering_shows_it():
    assert "Manual solar data" not in TestClient(app).get("/").text
    engineering = TestClient(app)
    engineering.get("/mode/engineering", follow_redirects=True)
    assert "Manual solar data" in engineering.get("/").text


def test_manual_override_is_labelled_in_the_results():
    r = TestClient(app).post("/offgrid", data={**VALID, "manual_solar": "on", "psh": ["4.5"] * 12})
    assert r.status_code == 200
    assert "Manual data" in r.text and "User-provided" in r.text


def test_french_solar_box(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data=LOCATION)
    assert "Ressource solaire" in r.text and "Fournisseur de données" in r.text


def test_mode_switch_rejects_unknown_modes_and_unsafe_targets():
    assert TestClient(app).get("/mode/expert", follow_redirects=False).status_code == 404
    r = TestClient(app).get("/mode/guided?next=https://other.example", follow_redirects=False)
    assert r.headers["location"] == "/"

CUSTOM_100 = {"name": "Test 100 Wp", "spec_wp": "100", "spec_voc": "22", "spec_vmp": "18",
              "spec_isc": "6", "spec_imp": "5.55", "spec_temp_coeff_voc": "-0.3"}
ADD_MODULE = {"equipment_kind": "offgrid", "custom_equipment": "", "equipment_mode": "auto",
              "new_category": "pv_module", "new_name": "My 250 Wp panel", "spec_wp": "250",
              "spec_voc": "37.8", "spec_vmp": "31", "spec_isc": "8.9", "spec_imp": "8.1",
              "spec_temp_coeff_voc": "-0.29"}


def engineering_client():
    client = TestClient(app)
    client.get("/mode/engineering", follow_redirects=True)
    return client


def custom_100_json():
    return dump_custom([build_item("pv_module", CUSTOM_100, set())])


def test_adding_custom_equipment_updates_the_equipment_block():
    r = engineering_client().post("/equipment/add", data=ADD_MODULE)
    assert r.status_code == 200
    assert 'id="equipment-block"' in r.text
    assert "My 250 Wp panel" in r.text and "User-entered data" in r.text
    assert "custom-1" in r.text


def test_an_invalid_custom_entry_shows_a_translated_error_and_keeps_the_typing():
    r = engineering_client().post("/equipment/add", data={**ADD_MODULE, "spec_wp": ""})
    assert r.status_code == 200
    assert "Specification rated power is missing" in r.text
    assert "My 250 Wp panel" in r.text
    assert "custom-1" not in r.text


def test_removing_custom_equipment():
    data = {"equipment_kind": "offgrid", "custom_equipment": custom_100_json(),
            "equipment_mode": "auto", "remove_id": "custom-1"}
    r = engineering_client().post("/equipment/remove", data=data)
    assert r.status_code == 200
    assert "Test 100 Wp" not in r.text
    assert 'name="custom_equipment" value=""' in r.text


def test_the_entry_fields_follow_the_chosen_category():
    client = engineering_client()
    assert "spec_chemistry" in client.get("/equipment/fields?new_category=battery").text
    assert "spec_pvpower_24" in client.get(
        "/equipment/fields?new_category=charge_controller").text
    assert "spec_" not in client.get("/equipment/fields?new_category=nonsense").text


def test_guided_mode_hides_the_custom_controls_but_keeps_the_data():
    home = TestClient(app).get("/").text
    assert "Add this equipment" not in home and 'name="custom_equipment"' in home
    assert "Add this equipment" in engineering_client().get("/").text


def test_sizing_with_custom_equipment(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    data = {**LOCATION, **MANUAL_FORM, "eq_module": "custom-1",
            "custom_equipment": custom_100_json()}
    r = engineering_client().post("/offgrid", data=data)
    assert r.status_code == 200
    assert "Test 100 Wp" in r.text
    assert "Some equipment values were entered by the user" in r.text


def test_tampered_custom_data_is_rejected_when_sizing(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data={**LOCATION, "custom_equipment": "{ not json"})
    assert r.status_code == 400
    assert "custom equipment data is not valid" in r.text

def test_default_loss_budget_is_shown_in_the_results(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert "Performance losses" in r.text and "Soiling" in r.text
    assert "0.831" in r.text    # Array-side losses only; conversion stages are modeled separately.


def test_edited_losses_change_the_result(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = engineering_client().post("/offgrid", data={**LOCATION, "loss_soiling": "10"})
    assert r.status_code == 200
    assert "0.771" in r.text    # 0.831349 x 0.90 / 0.97


def test_bad_loss_input_shows_translated_errors(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data={**LOCATION, "loss_soiling": "abc"})
    assert r.status_code == 400 and "The soiling loss must be a number" in r.text
    r = TestClient(app).post("/offgrid", data={**LOCATION, "loss_soiling": "60"})
    assert r.status_code == 400
    assert "The soiling loss must be between 0 and 50 %" in r.text


def test_loss_fields_follow_the_mode_and_the_system_type():
    guided = TestClient(app).get("/").text
    assert 'name="loss_soiling"' in guided and "Performance losses" not in guided
    engineering = engineering_client().get("/").text
    assert 'name="loss_soiling"' in engineering and "Performance losses" in engineering
    grid = TestClient(app).get("/grid").text
    assert 'name="loss_temperature"' in grid and 'name="loss_battery"' not in grid


def test_french_loss_budget(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data=LOCATION)
    assert "Pertes de performance" in r.text and "0,831" in r.text

def test_cable_sizing_is_shown_in_the_offgrid_results(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert "Cable sizing" in r.text and "Battery to inverter wiring" in r.text
    assert "current-carrying capacity" in r.text          # the warning about ampacity


def test_cable_sizing_is_shown_in_the_grid_results(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/grid", data={**GRID_VALID, "latitude": "6.37", "longitude": "2.43"})
    assert r.status_code == 200
    assert "Cable sizing" in r.text and "Inverter AC output wiring" in r.text
    assert "Battery to inverter wiring" not in r.text


def test_a_run_beyond_the_largest_size_is_reported(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    data = {**LOCATION, "cable_length_battery_inverter": "30"}
    r = TestClient(app).post("/offgrid", data=data)
    assert r.status_code == 200
    assert "needs more than the largest standard cross-section" in r.text


def test_the_dc_wiring_note_links_cables_and_loss_budget(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    tight = TestClient(app).post("/offgrid", data={**LOCATION, "loss_dc_wiring": "1"})
    assert "DC wiring line of the loss budget" in tight.text
    default = TestClient(app).post("/offgrid", data=LOCATION)
    assert "DC wiring line of the loss budget" not in default.text


def test_bad_cable_input_shows_a_translated_error(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data={**LOCATION, "cable_length_pv_array": "abc"})
    assert r.status_code == 400
    assert "Cable length (solar array wiring) must be a number" in r.text


def test_cable_fields_follow_the_mode():
    guided = TestClient(app).get("/").text
    assert 'name="cable_length_pv_array"' in guided and 'name="cable_drop_pv_array"' in guided
    assert "Allowed voltage drop" not in guided
    engineering = engineering_client().get("/").text
    assert "Allowed voltage drop for solar array wiring" in engineering


def test_french_cable_sizing(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data=LOCATION)
    assert "Dimensionnement des câbles" in r.text and "Câblage de la batterie" in r.text

def test_protection_devices_are_shown_in_the_offgrid_results(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert "Protection devices" in r.text and "Battery protection" in r.text
    assert "Not required" in r.text                       # one string: no string fuses
    assert "rating of the protection device on each circuit" in r.text


def test_protection_devices_are_shown_in_the_grid_results(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/grid", data={**GRID_VALID, "latitude": "6.37", "longitude": "2.43"})
    assert r.status_code == 200
    assert "Protection devices" in r.text and "AC output breaker" in r.text
    assert "Battery protection" not in r.text


def test_french_protection_devices(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/offgrid", data=LOCATION)
    assert "Dispositifs de protection" in r.text and "Protection de la batterie" in r.text

def project_text(kind="offgrid", **changes):
    base = FORM_DEFAULTS if kind == "offgrid" else {**GRID_FORM_DEFAULTS, "export_allowed": "yes"}
    values = {**base, "latitude": "6.37", "longitude": "2.43", "project_name": "Clinic", **changes}
    return dump_project(kind, values)


def test_results_offer_the_downloads(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    for expected in ('formaction="/report/pdf"', 'formaction="/export/csv"',
                     'formaction="/export/json"', 'name="project_json"'):
        assert expected in r.text, expected


def test_pdf_report_download(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/report/pdf", data={"project_json": project_text()})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="Clinic-report.pdf"' in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF")


def test_pdf_report_for_a_grid_project_in_french(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/report/pdf", data={"project_json": project_text("grid")})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_report_rejects_missing_or_damaged_project_data():
    client = TestClient(app)
    for data in ({}, {"project_json": "{ nope"}):
        r = client.post("/report/pdf", data=data)
        assert r.status_code == 400
        assert "not a valid project file" in r.text
 

def test_json_and_csv_exports(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    client = TestClient(app)
    r = client.post("/export/json", data={"project_json": project_text()})
    assert r.status_code == 200 and r.json()["result"]["load"]["daily_wh"] == 1316
    assert 'filename="Clinic-results.json"' in r.headers["content-disposition"]
    r = client.post("/export/csv", data={"project_json": project_text()})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith(b"\xef\xbb\xbfsection,item,value,unit")
    assert b"summary,daily_energy_wh,1316,Wh/day" in r.content


def test_unknown_export_format_is_404():
    assert TestClient(app).post("/export/xml", data={}).status_code == 404

def test_sample_appliance_names_follow_the_language():
    assert "Fan" in TestClient(app).get("/").text
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    assert "Ventilateur" in french.get("/").text

def test_wide_result_tables_can_stack_on_phones(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    for path, data in (("/offgrid", LOCATION),
                       ("/grid", {**GRID_VALID, "latitude": "6.37", "longitude": "2.43"})):
        r = TestClient(app).post(path, data=data)
        assert r.status_code == 200
        assert 'class="stack"' in r.text
        assert r.text.count("data-label=") >= 10
    assert 'class="sticky-first"' in r.text        # the grid page's monthly table

def test_monthly_sun_hours_are_a_wrapping_grid_not_a_wide_table(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/solar/preview", data={"latitude": "6.37", "longitude": "2.43"})
    assert r.status_code == 200
    assert 'class="month-grid"' in r.text
    assert r.text.count('<div class="month') == 13        # the grid itself and 12 months

def test_header_shows_the_product_identity_in_both_languages():
    english = TestClient(app).get("/").text
    assert "Solvion" in english and "Intelligent Solar Engineering" in english
    assert "PV Sizer" not in english
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    assert "Ingénierie solaire intelligente" in french.get("/").text


def test_results_put_the_checks_first_and_secondary_sections_in_folds(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert r.status_code == 200
    assert r.text.index("Compatibility checks") < r.text.index("Solar resource")
    assert r.text.count('<details class="fold') >= 5      # alternatives, losses, cables, protection, assumptions
    assert 'class="fold cables-box" open' not in r.text   # passing sections stay folded


def test_a_failing_section_opens_by_itself(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    data = {**LOCATION, "cable_length_battery_inverter": "30"}
    r = TestClient(app).post("/offgrid", data=data)
    assert '<details class="fold cables-box" open>' in r.text

def test_fonts_are_self_hosted_and_served():
    client = TestClient(app)
    for name in ("inter-latin-wght-normal.woff2", "manrope-latin-wght-normal.woff2"):
        r = client.get(f"/static/fonts/{name}")
        assert r.status_code == 200 and r.content[:4] == b"wOF2"
    for name in ("LICENSE-Inter.txt", "LICENSE-Manrope.txt"):
        assert client.get(f"/static/fonts/{name}").status_code == 200
    css = client.get("/static/style.css").text
    assert "@font-face" in css and '"Inter"' in css and '"Manrope"' in css


def test_pages_load_nothing_from_other_sites():
    import re
    html = TestClient(app).get("/").text
    assert re.search(r'<(?:link|script|img)\b[^>]*\b(?:href|src)="https?:', html) is None
    assert "fonts.googleapis.com" not in html


def test_favicon_is_served():
    assert TestClient(app).get("/static/favicon.svg").status_code == 200


def test_summary_tables_and_month_bars(monkeypatch):
    use_providers(monkeypatch, fake_provider("PVGIS", synthetic_pvgis()))
    r = TestClient(app).post("/offgrid", data=LOCATION)
    assert '<table class="summary">' in r.text
    assert r.text.count('<i class="bar"') == 12

import re

from engine.errors import UserError
from places.nominatim import PlaceSearch


class FakePlaces:
    def __init__(self, places=None, error=None):
        self.places, self.error, self.calls = places or [], error, []

    def search(self, query, lang):
        self.calls.append((query, lang))
        if self.error:
            raise self.error
        return self.places


COTONOU = [{"name": "Cotonou, Benin", "latitude": 6.36536, "longitude": 2.41833}]


def test_place_search_lists_the_results_with_attribution(monkeypatch):
    fake = FakePlaces(COTONOU)
    monkeypatch.setattr("web.main.PLACE_SEARCH", fake)
    r = TestClient(app).post("/place/search", data={"place_query": "Cotonou"})
    assert r.status_code == 200
    for expected in ('data-lat="6.36536"', 'data-lon="2.41833"', "Cotonou, Benin",
                     "OpenStreetMap contributors"):
        assert expected in r.text, expected
    assert fake.calls == [("Cotonou", "en")]


def test_place_search_follows_the_language(monkeypatch):
    fake = FakePlaces(COTONOU)
    monkeypatch.setattr("web.main.PLACE_SEARCH", fake)
    french = TestClient(app)
    french.get("/lang/fr", follow_redirects=True)
    r = french.post("/place/search", data={"place_query": "Cotonou"})
    assert fake.calls == [("Cotonou", "fr")] and "contributeurs d" in r.text


def test_place_search_without_a_result(monkeypatch):
    monkeypatch.setattr("web.main.PLACE_SEARCH", FakePlaces([]))
    r = TestClient(app).post("/place/search", data={"place_query": "zzzz"})
    assert r.status_code == 200 and "No place found" in r.text


def test_place_search_errors_are_shown_as_messages(monkeypatch):
    monkeypatch.setattr("web.main.PLACE_SEARCH", FakePlaces(error=UserError("err.place_unavailable")))
    r = TestClient(app).post("/place/search", data={"place_query": "Cotonou"})
    assert r.status_code == 200 and "not available right now" in r.text


def test_an_empty_search_is_refused_by_the_real_search(monkeypatch, tmp_path):
    def never(url, agent):
        raise AssertionError("no request expected")
    monkeypatch.setattr("web.main.PLACE_SEARCH", PlaceSearch(tmp_path, fetch=never))
    r = TestClient(app).post("/place/search", data={"place_query": ""})
    assert r.status_code == 200 and "between 2 and 120 characters" in r.text
    assert TestClient(app).post("/place/search", data={}).status_code == 200


def test_place_names_cannot_inject_html(monkeypatch):
    evil = [{"name": "<script>alert(1)</script>", "latitude": 1.0, "longitude": 2.0}]
    monkeypatch.setattr("web.main.PLACE_SEARCH", FakePlaces(evil))
    r = TestClient(app).post("/place/search", data={"place_query": "x y"})
    assert "<script>alert(1)</script>" not in r.text and "&lt;script&gt;" in r.text


def test_both_forms_have_the_map_picker():
    for path in ("/", "/grid"):
        html = TestClient(app).get(path).text
        for expected in ('id="place-map"', "/static/vendor/leaflet/leaflet.js", "/static/place.js",
                         'data-tile-url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"',
                         'hx-post="/place/search"', "OpenStreetMap"):
            assert expected in html, (path, expected)


def test_the_tile_provider_can_be_changed_by_setting(monkeypatch):
    monkeypatch.setattr("web.config.TILE_URL", "https://tiles.example.org/{z}/{x}/{y}.png")
    assert 'data-tile-url="https://tiles.example.org/{z}/{x}/{y}.png"' in TestClient(app).get("/").text


def test_map_files_are_served_from_the_app():
    client = TestClient(app)
    js = client.get("/static/vendor/leaflet/leaflet.js")
    assert js.status_code == 200 and len(js.content) > 100_000
    assert client.get("/static/vendor/leaflet/leaflet.css").status_code == 200
    for name in ("marker-icon.png", "marker-icon-2x.png", "marker-shadow.png", "layers.png"):
        r = client.get(f"/static/vendor/leaflet/images/{name}")
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG", name
    assert client.get("/static/vendor/leaflet/LICENSE").status_code == 200
    assert client.get("/static/place.js").status_code == 200


def test_the_map_script_never_inserts_html():
    script = TestClient(app).get("/static/place.js").text
    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert forbidden not in script, forbidden

def test_form_behaviours_use_data_attributes_not_inline_code():
    default = TestClient(app).get("/").text
    assert "data-remove-row" in default and "onclick" not in default
    engineering = engineering_client().get("/").text
    for expected in ("data-toggle-manual-solar", 'data-fill-column="psh"',
                     "data-toggle-manual-equipment", "/static/ui.js"):
        assert expected in engineering, expected
    grid = TestClient(app).get("/grid").text
    assert 'data-fill-column="consumption"' in grid and "onclick" not in grid


def test_the_form_script_is_served_and_never_inserts_html():
    r = TestClient(app).get("/static/ui.js")
    assert r.status_code == 200
    for token in ("data-fill-column", "data-remove-row", "data-toggle-manual-solar",
                  "data-toggle-manual-equipment"):
        assert token in r.text, token
    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert forbidden not in r.text, forbidden

from html.parser import HTMLParser

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "source", "track", "wbr"}


class PageInspector(HTMLParser):
    """Follows the open tags of a page: reports tags closed out of order and submit buttons
    that sit inside a hidden container, with the place in the page."""
    def __init__(self, source):
        super().__init__()
        self.source = source.splitlines()
        self.stack = []
        self.problems = []
        self.hidden_buttons = 0

    def _where(self):
        line = self.getpos()[0]
        text = self.source[line - 1].strip()[:90] if 0 < line <= len(self.source) else ""
        return f"line {line}: {text}"

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            return
        attrs = dict(attrs)
        if tag == "button" and attrs.get("type") == "submit" and any(h for _, h in self.stack):
            self.hidden_buttons += 1
        self.stack.append((tag, "hidden" in attrs))

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if i != len(self.stack) - 1:
                    self.problems.append(
                        f"</{tag}> while <{self.stack[-1][0]}> is still open, at {self._where()}")
                del self.stack[i:]
                return
        self.problems.append(f"unexpected </{tag}> at {self._where()}")


def test_form_pages_are_well_formed_and_their_buttons_are_never_hidden():
    pages = {
        "off-grid, guided": TestClient(app).get("/").text,
        "off-grid, engineering": engineering_client().get("/").text,
        "grid, guided": TestClient(app).get("/grid").text,
        "grid, engineering": engineering_client().get("/grid").text,
    }
    for name, html in pages.items():
        inspector = PageInspector(html)
        inspector.feed(html)
        inspector.close()
        assert inspector.problems == [], (name, inspector.problems[:4])
        assert inspector.stack == [], (name, [tag for tag, _ in inspector.stack])
        assert inspector.hidden_buttons == 0, name
        assert html.count('type="submit"') >= 2, name

def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if i != len(self.stack) - 1:
                    self.problems.append(f"</{tag}> while <{self.stack[-1][0]}> is still open")
                del self.stack[i:]
                return
        self.problems.append(f"unexpected </{tag}>")


def test_form_pages_are_well_formed_and_their_buttons_are_never_hidden():
    pages = {
        "off-grid, guided": TestClient(app).get("/").text,
        "off-grid, engineering": engineering_client().get("/").text,
        "grid, guided": TestClient(app).get("/grid").text,
        "grid, engineering": engineering_client().get("/grid").text,
    }
    for name, html in pages.items():
        inspector = PageInspector(html)
        inspector.feed(html)
        inspector.close()
        assert inspector.problems == [], (name, inspector.problems[:3])
        assert inspector.stack == [], (name, [tag for tag, _ in inspector.stack])
        assert inspector.hidden_buttons == 0, name
        assert html.count('type="submit"') >= 2, name

def test_validation_error_points_to_the_invalid_grid_field():
    r = TestClient(app).post("/grid", data={**GRID_VALID, "export_allowed": ""})
    assert r.status_code == 400
    assert 'class="error error-summary"' in r.text
    assert 'data-error-target="export_allowed"' in r.text


def test_validation_error_points_to_the_correct_appliance_row():
    data = {**VALID, "row_hours": ["5", "25", "8", "", "", ""]}
    r = TestClient(app).post("/offgrid", data=data)
    assert r.status_code == 400
    assert 'data-error-target="row_hours"' in r.text
    assert 'data-error-index="1"' in r.text
