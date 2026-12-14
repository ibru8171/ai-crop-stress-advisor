"""Assess every plot: weather per plot, NDVI analysis, status and actions."""
from __future__ import annotations

from datetime import date
from typing import Optional

import pandas as pd

from .advisor import Assessment, assess
from .weather import Weather, get_weather

# Demo plots get offline weather that matches their story (used only when live weather is off or fails).
DEMO_WEATHER = {"water_stress": {"dry": True}, "healthy_wet": {"wet_forecast": True}}


def run(farms: pd.DataFrame, ndvi: pd.DataFrame, live_weather: bool = True,
        today: Optional[date] = None) -> list[tuple[dict, Assessment, Weather]]:
    today = today or date.today()
    results = []
    for farm in farms.to_dict("records"):
        kwargs = dict(DEMO_WEATHER.get(farm.get("scenario", ""), {}))
        if farm.get("plot_id") == "TN-02":
            kwargs["wet_forecast"] = True  # demo: monsoon downpour on the rice plot
        weather = get_weather(farm["lat"], farm["lon"], live=live_weather, today=today, **kwargs)
        results.append((farm, assess(farm, ndvi, weather, today), weather))
    return results


def summary_table(results) -> pd.DataFrame:
    rows = []
    for farm, a, w in results:
        rows.append({"plot": a.plot_id, "farmer": farm.get("farmer", ""), "crop": a.crop, "days": a.das,
                     "status": a.status, "health": a.health_index, "trend/10d": a.trend_per_10d,
                     "water deficit mm": a.water_deficit_mm, "rain next 7d mm": a.rain_next7_mm,
                     "flags": ", ".join(a.flags) or "-", "lat": farm["lat"], "lon": farm["lon"],
                     "weather": w.source})
    order = {"Act now": 0, "Watch": 1, "Good": 2}
    return pd.DataFrame(rows).sort_values("status", key=lambda s: s.map(order)).reset_index(drop=True)
