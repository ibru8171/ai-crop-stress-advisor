"""Daily weather: the last 14 days and the next 7, from Open-Meteo (free, no API key).

If the internet is not available, a clearly labelled synthetic series is used instead.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd

API = "https://api.open-meteo.com/v1/forecast"
DAILY = ["precipitation_sum", "et0_fao_evapotranspiration", "temperature_2m_max", "temperature_2m_min"]


@dataclass
class Weather:
    daily: pd.DataFrame   # date, rain_mm, et0_mm, tmax_c, tmin_c, forecast (bool)
    source: str           # "Open-Meteo" or "Synthetic (offline)"

    def past(self, days: int = 14) -> pd.DataFrame:
        return self.daily[~self.daily["forecast"]].tail(days)

    def next(self, days: int = 7) -> pd.DataFrame:
        return self.daily[self.daily["forecast"]].head(days)


def parse_open_meteo(payload: dict, today: Optional[date] = None) -> pd.DataFrame:
    d = payload["daily"]
    df = pd.DataFrame({
        "date": pd.to_datetime(d["time"]).date,
        "rain_mm": d["precipitation_sum"],
        "et0_mm": d["et0_fao_evapotranspiration"],
        "tmax_c": d["temperature_2m_max"],
        "tmin_c": d["temperature_2m_min"],
    }).fillna(0.0)
    today = today or date.today()
    df["forecast"] = [x >= today for x in df["date"]]
    return df


def fetch(lat: float, lon: float, timeout: float = 15) -> Weather:
    params = {"latitude": lat, "longitude": lon, "daily": ",".join(DAILY), "past_days": 14,
              "forecast_days": 7, "timezone": "auto"}
    url = f"{API}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return Weather(parse_open_meteo(payload), "Open-Meteo")


def synthetic(lat: float, lon: float, today: Optional[date] = None, dry: bool = False,
              wet_forecast: bool = False) -> Weather:
    """Plausible weather for demos and tests (seeded by location)."""
    today = today or date.today()
    rng = np.random.default_rng(int(abs(lat * 1000 + lon * 10)) % 2**32)
    days = [today + timedelta(days=i) for i in range(-14, 7)]
    rain = rng.gamma(0.5, 6.0, len(days)) * (rng.random(len(days)) < (0.1 if dry else 0.35))
    if wet_forecast:
        rain[-7:-4] += (45, 70, 30)
    tmax = 24 + 6 * np.cos(np.radians(lat)) + rng.normal(0, 1.5, len(days))
    df = pd.DataFrame({
        "date": days, "rain_mm": rain.round(1), "et0_mm": rng.uniform(3.5, 6.0, len(days)).round(1),
        "tmax_c": tmax.round(1), "tmin_c": (tmax - rng.uniform(8, 12, len(days))).round(1),
    })
    df["forecast"] = [d >= today for d in days]
    return Weather(df, "Synthetic (offline)")


def get_weather(lat: float, lon: float, live: bool = True, **synthetic_kwargs) -> Weather:
    if live:
        try:
            return fetch(lat, lon)
        except Exception:
            pass
    return synthetic(lat, lon, **synthetic_kwargs)
