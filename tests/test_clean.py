"""Cleaning collapses unit rows to incidents and drops bad rows."""
import pandas as pd

from emc.data.clean import clean_calls


def raw_rows():
    base = {"call_type_group": "Potentially Life-Threatening", "final_priority": "3",
            "original_priority": "3", "station_area": "01", "dispatch_dttm": None,
            "transport_dttm": None, "neighborhoods_analysis_boundaries": "Mission"}
    rows = [
        # incident 1: engine at 5 min, ambulance at 9 min, transported
        dict(base, incident_number="1", unit_id="E1", unit_type="ENGINE", unit_sequence_in_call_dispatch="1",
             received_dttm="2023-03-01T10:00:00", on_scene_dttm="2023-03-01T10:05:00",
             call_final_disposition="Code 2 Transport", case_location="POINT (-122.42 37.76)"),
        dict(base, incident_number="1", unit_id="M1", unit_type="MEDIC", unit_sequence_in_call_dispatch="2",
             received_dttm="2023-03-01T10:00:00", on_scene_dttm="2023-03-01T10:09:00",
             call_final_disposition="Code 2 Transport", case_location="POINT (-122.42 37.76)"),
        # incident 2: test year, no coordinates -> dropped
        dict(base, incident_number="2", unit_id="M2", unit_type="MEDIC", unit_sequence_in_call_dispatch="1",
             received_dttm="2025-03-01T10:00:00", on_scene_dttm=None,
             call_final_disposition="Patient Declined Transport", case_location=None),
        # incident 3: test year, Daly City -> outside box
        dict(base, incident_number="3", unit_id="M3", unit_type="MEDIC", unit_sequence_in_call_dispatch="1",
             received_dttm="2025-03-01T11:00:00", on_scene_dttm="2025-03-01T11:07:00",
             call_final_disposition="Code 2 Transport", case_location="POINT (-122.46 37.69)"),
        # incident 4: test year, kept
        dict(base, incident_number="4", unit_id="M4", unit_type="MEDIC", unit_sequence_in_call_dispatch="1",
             received_dttm="2025-06-01T11:00:00", on_scene_dttm="2025-06-01T11:07:00",
             call_final_disposition="No Merit", case_location="POINT (-122.40 37.79)"),
    ]
    return pd.DataFrame(rows)


def test_clean_calls():
    bbox = {"lat_min": 37.70, "lat_max": 37.84, "lon_min": -122.53, "lon_max": -122.35}
    c = clean_calls(raw_rows(), [2023, 2024], [2025], bbox=bbox, verbose=False)
    assert list(c["call_id"]) == ["1", "4"]
    one = c.iloc[0]
    assert one.n_units == 2 and one.first_unit_min == 5 and one.first_amb_min == 9
    assert one.transported and one.split == "train"
    assert c.iloc[1].split == "test" and not c.iloc[1].transported


def test_ambulance_busy_time():
    """Busy time = first ambulance's on scene -> available; missing column gives NaN."""
    bbox = {"lat_min": 37.70, "lat_max": 37.84, "lon_min": -122.53, "lon_max": -122.35}
    raw = raw_rows()
    c = clean_calls(raw, [2023, 2024], [2025], bbox=bbox, verbose=False)
    assert c["amb_busy_min"].isna().all()          # old downloads have no available_dttm
    raw["available_dttm"] = None
    raw.loc[raw["unit_id"] == "M1", "available_dttm"] = "2023-03-01T11:09:00"
    raw.loc[raw["unit_id"] == "E1", "available_dttm"] = "2023-03-01T10:20:00"   # engine: ignored
    c = clean_calls(raw, [2023, 2024], [2025], bbox=bbox, verbose=False)
    assert c.iloc[0].amb_busy_min == 60
