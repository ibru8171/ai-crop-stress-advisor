from datetime import date, timedelta

import pandas as pd
import pytest

from cropai import (CROPS, assess, compose, crop_coefficient, demo_farms, expected_ndvi, get_crop, load_farms,
                    load_ndvi, parse_open_meteo, run, summary_table, synthetic, synthetic_ndvi)

TODAY = date(2026, 12, 14)


def test_growth_curves_peak_on_time_and_stay_in_range():
    for crop in CROPS.values():
        values = [expected_ndvi(crop, d) for d in range(0, crop.season_days + 1)]
        assert values[crop.peak_day] >= crop.ndvi_peak - 0.02  # at (or on the plateau of) the peak
        assert abs(max(values) - crop.ndvi_peak) < 0.01
        assert min(values) >= crop.ndvi_base - 0.01
    assert crop_coefficient(0.0) == 0.3 and crop_coefficient(0.9) == 1.225
    with pytest.raises(ValueError):
        get_crop("banana")


def test_demo_plots_get_the_right_diagnosis():
    farms = demo_farms(TODAY)
    results = run(farms, synthetic_ndvi(farms, TODAY), live_weather=False, today=TODAY)
    by_plot = {a.plot_id: a for _, a, _ in results}
    assert by_plot["PB-01"].flags == ["water_stress"] and by_plot["PB-01"].irrigate_mm > 0
    assert "sudden_drop" in by_plot["KE-03"].flags and by_plot["KE-03"].status == "Act now"
    assert by_plot["MX-04"].flags == ["below_expected"]
    assert "heavy_rain" in by_plot["TN-02"].flags
    assert by_plot["MH-05"].status == "Good" and by_plot["UP-06"].status == "Good"
    table = summary_table(results)
    assert list(table["status"])[:2] == ["Act now", "Act now"]  # most urgent first


def test_rain_on_the_way_means_wait_not_irrigate():
    farms = demo_farms(TODAY)
    ndvi = synthetic_ndvi(farms, TODAY)
    farm = farms[farms.plot_id == "PB-01"].iloc[0].to_dict()
    weather = synthetic(farm["lat"], farm["lon"], today=TODAY, dry=True, wet_forecast=True)
    a = assess(farm, ndvi, weather, TODAY)
    assert "water_stress" in a.flags and a.irrigate_mm == 0
    assert any("Wait for the rain" in x for x in a.actions)


def test_messages_in_the_farmers_language():
    farms = demo_farms(TODAY)
    results = run(farms, synthetic_ndvi(farms, TODAY), live_weather=False, today=TODAY)
    msgs = {a.plot_id: compose(farm, a) for farm, a, _ in results}
    assert msgs["PB-01"][1] == "Template" and "सिंचाई" in msgs["PB-01"][0] and "Gurpreet" in msgs["PB-01"][0]
    assert msgs["MX-04"][1] == "Template" and "maíz" in msgs["MX-04"][0]
    assert msgs["KE-03"][1].startswith("English") and "Wanjiru" in msgs["KE-03"][0]  # Swahili needs Claude
    assert "NDVI" not in " ".join(m for m, _ in msgs.values())


def test_loaders_accept_earth_engine_exports_and_validate():
    ndvi = load_ndvi("plot_id,date,mean\nP1,2026-10-01,0.41\nP1,2026-10-01,0.43\nP1,2026-10-06,\n")
    assert len(ndvi) == 1 and ndvi.iloc[0]["ndvi"] == pytest.approx(0.42)
    farms = load_farms("plot_id,lat,lon,crop,sowing_date\nP1,10,76,Rice,2026-09-01\n")
    assert farms.iloc[0]["language"] == "English"
    with pytest.raises(ValueError):
        load_farms("plot_id,lat,lon,crop,sowing_date\nP1,10,76,coffee,2026-09-01\n")
    with pytest.raises(ValueError):
        load_ndvi("plot,day,value\n")


def test_open_meteo_payload_parsing():
    days = [(TODAY + timedelta(days=i)).isoformat() for i in range(-2, 2)]
    payload = {"daily": {"time": days, "precipitation_sum": [0, 5.2, None, 12],
                         "et0_fao_evapotranspiration": [4, 4, 4, 4],
                         "temperature_2m_max": [30, 31, 29, 28], "temperature_2m_min": [20, 21, 19, 18]}}
    df = parse_open_meteo(payload, today=TODAY)
    assert list(df["forecast"]) == [False, False, True, True]
    assert df["rain_mm"].tolist() == [0, 5.2, 0, 12]
