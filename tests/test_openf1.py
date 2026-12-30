"""OpenF1 ingestion against a small synthetic race: tyres, pit laps, safety car, positions, telemetry."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import ingest_openf1 as O  # noqa: E402

T0 = pd.Timestamp("2026-03-08T05:00:00Z")
LAP = {1: 90.0, 44: 91.0}           # car 1 laps in 90 s, car 44 in 91 s


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def fake(endpoint, **p):
    if endpoint == "drivers":
        return [{"driver_number": 1, "name_acronym": "VER", "team_name": "Red Bull Racing", "full_name": "Max VERSTAPPEN", "team_colour": "3671C6"},
                {"driver_number": 44, "name_acronym": "HAM", "team_name": "Ferrari", "full_name": "Lewis HAMILTON", "team_colour": "E8002D"}]
    if endpoint == "laps":
        out = []
        for n, dur in LAP.items():
            for lap in range(1, 6):
                out.append({"driver_number": n, "lap_number": lap, "date_start": iso(T0 + pd.Timedelta(seconds=dur * (lap - 1))),
                            "lap_duration": dur + (5 if lap == 3 else 0), "duration_sector_1": 30, "duration_sector_2": 30,
                            "duration_sector_3": dur - 60, "i1_speed": 300, "i2_speed": 280, "st_speed": 320,
                            "is_pit_out_lap": lap == 4})
        return out
    if endpoint == "stints":
        return [{"driver_number": n, "stint_number": 1, "lap_start": 1, "lap_end": 3, "compound": "MEDIUM", "tyre_age_at_start": 0} for n in LAP] + \
               [{"driver_number": n, "stint_number": 2, "lap_start": 4, "lap_end": 5, "compound": "HARD", "tyre_age_at_start": 2} for n in LAP]
    if endpoint == "pit":
        return [{"driver_number": n, "lap_number": 3, "lane_duration": 22.0} for n in LAP]
    if endpoint == "race_control":
        return [{"date": iso(T0 + pd.Timedelta(seconds=190)), "message": "SAFETY CAR DEPLOYED", "category": "SafetyCar", "driver_number": None, "lap_number": 3},
                {"date": iso(T0 + pd.Timedelta(seconds=200)), "message": "SAFETY CAR IN THIS LAP", "category": "SafetyCar", "driver_number": None, "lap_number": 3},
                {"date": iso(T0 + pd.Timedelta(seconds=30)), "message": "CAR 44 (HAM) TIME 1:31.000 DELETED - TRACK LIMITS", "category": "Other",
                 "driver_number": 44, "lap_number": 1}]
    if endpoint == "session_result":
        return [{"driver_number": 1, "position": 1, "duration": 455.0, "dnf": False, "dns": False, "dsq": False},
                {"driver_number": 44, "position": 2, "duration": 460.0, "dnf": False, "dns": False, "dsq": False}]
    if endpoint == "starting_grid":
        return [{"driver_number": 1, "position": 2}, {"driver_number": 44, "position": 1}]
    if endpoint == "weather":
        return [{"air_temperature": 20, "track_temperature": t, "humidity": 50, "rainfall": 0, "wind_speed": 1} for t in (30, 34)]
    if endpoint in ("car_data", "location"):
        n = p["driver_number"]
        start = pd.Timestamp(p["date>="], tz="UTC") + pd.Timedelta(seconds=0.5)
        t = np.arange(0, LAP[n] + 0.01, 0.27)
        if endpoint == "car_data":
            return [{"date": iso(start + pd.Timedelta(seconds=float(s))), "speed": 200, "throttle": 100, "rpm": 11000, "n_gear": 7,
                     "brake": 0, "drs": 0} for s in t]
        return [{"date": iso(start + pd.Timedelta(seconds=float(s))), "x": float(s), "y": 0.0} for s in t]
    return []


def test_openf1_race_tables(monkeypatch):
    monkeypatch.setattr(O, "get", fake)
    key = {"year": 2026, "round": 1, "session": "R"}
    drivers = pd.DataFrame(fake("drivers"))
    laps, starts = O.laps_table(9999, key, drivers, T0 + pd.Timedelta(hours=3))
    ver = laps[laps.driver == "VER"].set_index("lap_number")
    assert len(laps) == 10 and ver.team.iloc[0] == "Red Bull Racing"
    assert ver.loc[2, "compound"] == "MEDIUM" and ver.loc[2, "tyre_life"] == 2
    assert ver.loc[5, "compound"] == "HARD" and ver.loc[5, "tyre_life"] == 4 and not ver.loc[5, "fresh_tyre"]
    assert ver.loc[3, "pit_in"] and ver.loc[4, "pit_out"]
    assert ver.loc[3, "track_status"] == "4" and ver.loc[1, "track_status"] == "1"     # safety car on lap 3 only
    assert laps[(laps.driver == "HAM") & (laps.lap_number == 1)].deleted.iloc[0]
    assert ver.loc[2, "position"] == 1 and laps[(laps.driver == "HAM") & (laps.lap_number == 2)].position.iloc[0] == 2

    res = O.results_table(9999, key, drivers)
    assert res.set_index("driver").loc["HAM", "grid"] == 1 and res.set_index("driver").loc["VER", "status"] == "Finished"
    w = O.weather_table(9999, key)
    assert w.track_temp_c.iloc[0] == 32 and not w.rainfall.iloc[0]

    tel = O.telemetry_table(9999, key, laps, starts)
    v = tel[tel.driver == "VER"]
    # 200 km/h for 90 s is 5,000 m: the integrated distance should land on that
    assert abs(v.distance_m.max() - 5000) < 30 and (v.speed == 200).all() and v.x.notna().all()


def test_race_events(monkeypatch, tmp_path):
    import ingest_events as E
    import ingest_fastf1 as F
    monkeypatch.setattr(E, "get", lambda ep, **p: [{"date": iso(T0 + pd.Timedelta(seconds=300)), "driver_number": 1, "lap_number": 3, "lane_duration": 22.0,
                                                    "stop_duration": 2.4, "pit_duration": 22.0}] if ep == "pit" else fake(ep, **p))
    messages, pits = E.tables(9999, {"year": 2026, "round": 1, "session": "R"})
    assert messages.t_s.tolist() == [30.0, 190.0, 200.0] and messages.message.iloc[1] == "SAFETY CAR DEPLOYED"
    assert pits[["t_s", "lane_s", "stop_s"]].iloc[0].tolist() == [300.0, 22.0, 2.4]
    monkeypatch.setattr(F, "OUT", tmp_path)
    monkeypatch.setattr(E, "get", lambda ep, **p: [] if ep in ("pit", "race_control") else fake(ep, **p))     # nothing published: still a valid, empty table
    messages, pits = E.tables(9999, {"year": 2026, "round": 1, "session": "R"})
    F.save("pits", pits, {"year": 2026, "round": 1, "session": "R"}, empty=True)
    assert len(pd.read_parquet(tmp_path / "pits" / "2026_01_R.parquet")) == 0 and list(pits.columns[:4]) == ["year", "round", "session", "t_s"]
