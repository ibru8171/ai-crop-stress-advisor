"""Farm plots and NDVI time series: demo data, and loaders for real exports."""
from __future__ import annotations

import io
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from .crops import expected_ndvi, get_crop

FARM_COLUMNS = ["plot_id", "farmer", "lat", "lon", "crop", "sowing_date", "language", "area_acres"]

# Six demo plots on three continents. scenario drives the synthetic satellite data.
DEMO_FARMS = [
    # plot, farmer, lat, lon, crop, days after sowing, language, acres, scenario
    ("PB-01", "Gurpreet", 30.90, 75.85, "wheat", 70, "Hindi", 4.0, "water_stress"),
    ("TN-02", "Selvi", 10.79, 79.14, "rice", 55, "Tamil", 2.5, "healthy"),
    ("KE-03", "Wanjiru", -0.42, 36.95, "maize", 60, "Swahili", 1.5, "sudden_drop"),
    ("MX-04", "Rosa", 20.67, -103.35, "maize", 45, "Spanish", 3.0, "below_expected"),
    ("MH-05", "Sunil", 19.88, 75.34, "cotton", 90, "Marathi", 5.0, "healthy"),
    ("UP-06", "Ramesh", 26.85, 80.95, "sugarcane", 150, "Hindi", 2.0, "healthy"),
]


def demo_farms(today: Optional[date] = None) -> pd.DataFrame:
    today = today or date.today()
    rows = [dict(plot_id=p, farmer=f, lat=la, lon=lo, crop=c, sowing_date=today - timedelta(days=das),
                 language=lang, area_acres=a, scenario=s)
            for p, f, la, lo, c, das, lang, a, s in DEMO_FARMS]
    return pd.DataFrame(rows)


def synthetic_ndvi(farms: pd.DataFrame, today: Optional[date] = None, seed: int = 11) -> pd.DataFrame:
    """Sentinel-2-like NDVI every 5 days since sowing, with clouds and the plot's scenario."""
    today = today or date.today()
    rng = np.random.default_rng(seed)
    out = []
    for farm in farms.itertuples():
        crop = get_crop(farm.crop)
        sow = pd.Timestamp(farm.sowing_date).date()
        dates = [sow + timedelta(days=d) for d in range(3, (today - sow).days + 1, 5)]
        n = len(dates)
        for i, d in enumerate(dates):
            if rng.random() < 0.15 and i < n - 2:  # cloudy pass: no usable value
                continue
            das = (d - sow).days
            value = expected_ndvi(crop, das) * rng.normal(1.0, 0.025)
            scenario = getattr(farm, "scenario", "healthy")
            if scenario == "water_stress" and i >= n - 3:
                value *= (0.93, 0.85, 0.77)[i - (n - 3)]
            elif scenario == "sudden_drop" and i == n - 1:
                value *= 0.62
            elif scenario == "below_expected":
                value *= 0.72
            out.append(dict(plot_id=farm.plot_id, date=d, ndvi=round(float(np.clip(value, -0.1, 0.95)), 3)))
    return pd.DataFrame(out)


def load_farms(raw: bytes | str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw))
    df.columns = [c.strip().lower() for c in df.columns]
    missing = [c for c in ("plot_id", "lat", "lon", "crop", "sowing_date") if c not in df.columns]
    if missing:
        raise ValueError(f"Farm file is missing columns: {', '.join(missing)}")
    for col, default in (("farmer", ""), ("language", "English"), ("area_acres", 1.0)):
        if col not in df.columns:
            df[col] = default
    df["sowing_date"] = pd.to_datetime(df["sowing_date"]).dt.date
    for c in df["crop"]:
        get_crop(str(c))  # validate early with a clear message
    df["plot_id"] = df["plot_id"].astype(str)
    return df


def load_ndvi(raw: bytes | str) -> pd.DataFrame:
    """CSV with plot_id, date, ndvi. A Google Earth Engine export's 'mean' column is accepted as ndvi."""
    df = pd.read_csv(io.StringIO(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw))
    df.columns = [c.strip().lower() for c in df.columns]
    if "ndvi" not in df.columns and "mean" in df.columns:
        df = df.rename(columns={"mean": "ndvi"})
    missing = [c for c in ("plot_id", "date", "ndvi") if c not in df.columns]
    if missing:
        raise ValueError(f"NDVI file is missing columns: {', '.join(missing)}")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["plot_id"] = df["plot_id"].astype(str)
    df = df.dropna(subset=["ndvi"])
    # several images on one day (overlapping satellite tiles): average them
    return df.groupby(["plot_id", "date"], as_index=False)["ndvi"].mean()
