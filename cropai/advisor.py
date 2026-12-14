"""Turn satellite NDVI + weather into a field status and concrete actions for one plot."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd

from .crops import Crop, crop_coefficient, expected_ndvi, get_crop
from .weather import Weather

LITRES_PER_MM_PER_ACRE = 4047   # 1 mm of water over one acre


@dataclass
class Assessment:
    plot_id: str
    crop: str
    das: int                          # days after sowing
    latest_date: Optional[date]
    latest_ndvi: Optional[float]
    expected: float
    health_index: Optional[float]     # observed / expected NDVI (1.0 = as healthy as expected)
    trend_per_10d: Optional[float]    # NDVI change per 10 days over the last observations
    water_deficit_mm: float           # last 14 days: crop water use minus rain (positive = short of water)
    rain_next7_mm: float
    use_next7_mm: float
    tmax_next7_c: float
    status: str                       # Good | Watch | Act now
    flags: list[str] = field(default_factory=list)   # water_stress, sudden_drop, below_expected, heat, heavy_rain
    actions: list[str] = field(default_factory=list)
    irrigate_mm: float = 0.0


def _trend(obs: pd.DataFrame, sow: date) -> Optional[float]:
    tail = obs.tail(3)
    if len(tail) < 2:
        return None
    x = np.array([(d - sow).days for d in tail["date"]], dtype=float)
    if np.ptp(x) == 0:
        return None
    slope = np.polyfit(x, tail["ndvi"].to_numpy(dtype=float), 1)[0]
    return round(float(slope * 10), 3)


def assess(farm: dict, ndvi: pd.DataFrame, weather: Weather, today: Optional[date] = None) -> Assessment:
    today = today or date.today()
    crop: Crop = get_crop(farm["crop"])
    sow = pd.Timestamp(farm["sowing_date"]).date()
    das = (today - sow).days
    obs = ndvi[ndvi["plot_id"] == str(farm["plot_id"])].sort_values("date")
    obs = obs[obs["date"] <= today]
    expected_now = expected_ndvi(crop, das)

    latest = obs.iloc[-1] if len(obs) else None
    health = None
    if latest is not None:
        exp_at_obs = expected_ndvi(crop, (latest["date"] - sow).days)
        health = round(float(latest["ndvi"]) / max(exp_at_obs, 0.05), 2)
    trend = _trend(obs, sow)

    canopy = float(latest["ndvi"]) if latest is not None else expected_now
    kc = crop_coefficient(canopy)
    past, nxt = weather.past(14), weather.next(7)
    deficit = float((past["et0_mm"] * kc).sum() - past["rain_mm"].sum())
    rain7, use7 = float(nxt["rain_mm"].sum()), float((nxt["et0_mm"] * kc).sum())
    tmax7 = float(nxt["tmax_c"].max()) if len(nxt) else float("nan")

    flags, actions, irrigate = [], [], 0.0
    # Compare the plot with its own recent baseline: observed / expected NDVI for each image.
    ratios = [float(r.ndvi) / max(expected_ndvi(crop, (r.date - sow).days), 0.05) for r in obs.itertuples()]
    baseline = float(np.median(ratios[:-2])) if len(ratios) >= 4 else 1.0
    recent = float(np.mean(ratios[-2:])) if ratios else None
    decline = baseline - recent if recent is not None else 0.0
    dry = deficit > 25

    if len(obs) >= 2:
        prev, last = obs.iloc[-2], obs.iloc[-1]
        gap_days = (last["date"] - prev["date"]).days
        if float(prev["ndvi"]) > 0.25 and float(last["ndvi"]) < 0.75 * float(prev["ndvi"]) and gap_days <= 12:
            flags.append("sudden_drop")
            actions.append("Greenness fell sharply since the last image, faster than drought alone usually "
                           "causes. Walk the field: look for pests, disease, flooding or fallen (lodged) plants"
                           + (", and check soil moisture." if dry else "."))
    if dry and decline >= 0.08 and "sudden_drop" not in flags:
        flags.append("water_stress")
        need = max(deficit - rain7, 0.0)
        if crop.flooded:
            actions.append("Signs of water shortage in the paddy. Keep 2 to 5 cm of standing water in the field.")
        elif rain7 >= use7:
            actions.append(f"Signs of water shortage, but about {rain7:.0f} mm of rain is forecast this week. "
                           "Wait for the rain, then check the soil.")
        else:
            irrigate = round(min(max(need, 20.0), 60.0) / 5) * 5
            litres = irrigate * LITRES_PER_MM_PER_ACRE * float(farm.get("area_acres") or 1)
            actions.append(f"Signs of water shortage. Irrigate about {irrigate:.0f} mm in the next 2 days "
                           f"(roughly {litres / 1000:,.0f} thousand litres for your {farm.get('area_acres', 1)} acres), "
                           "in the evening or early morning.")
    if len(ratios) >= 4 and baseline < 0.82 and recent is not None and recent < 0.82 and not {"water_stress", "sudden_drop"} & set(flags):
        flags.append("below_expected")
        actions.append("The crop has been weaker than expected for its age for several weeks. Check for gaps in "
                       "the stand and nitrogen shortage (pale leaves), and ask your local agriculture officer.")
    if tmax7 >= crop.heat_limit_c:
        flags.append("heat")
        actions.append(f"Heat of up to {tmax7:.0f}°C is forecast. Water in the evening and avoid spraying in the "
                       "afternoon heat.")
    if rain7 >= 80 or (len(nxt) and float(nxt["rain_mm"].max()) >= 50):
        flags.append("heavy_rain")
        actions.append(f"Heavy rain ({rain7:.0f} mm) is forecast this week. Clear the drainage channels, do not "
                       "irrigate, and do not spray or apply fertiliser just before the rain.")
    if not flags:
        actions.append("The crop looks as healthy as expected for its age. No special action this week.")

    serious = {"water_stress", "sudden_drop"}
    status = "Act now" if serious & set(flags) else ("Watch" if flags else "Good")
    return Assessment(
        plot_id=str(farm["plot_id"]), crop=crop.name, das=das,
        latest_date=latest["date"] if latest is not None else None,
        latest_ndvi=round(float(latest["ndvi"]), 3) if latest is not None else None,
        expected=expected_now, health_index=health, trend_per_10d=trend,
        water_deficit_mm=round(deficit, 1), rain_next7_mm=round(rain7, 1), use_next7_mm=round(use7, 1),
        tmax_next7_c=round(tmax7, 1), status=status, flags=flags, actions=actions, irrigate_mm=irrigate,
    )
