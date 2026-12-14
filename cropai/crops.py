"""Crop knowledge: the NDVI a healthy crop should show at each age, and its water use.

NDVI (Normalized Difference Vegetation Index, -1..1) measures how green and dense a canopy is.
A healthy crop follows a known seasonal curve: low at sowing, rising to a peak, falling as it ripens.
The curve parameters below are typical values; tune them to local varieties when you can.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Crop:
    name: str
    season_days: int      # sowing to harvest
    peak_day: int         # days after sowing when NDVI peaks
    ndvi_base: float      # bare soil / just sown
    ndvi_peak: float      # healthy full canopy
    heat_limit_c: float   # daily maximum above which heat stress is likely
    flooded: bool = False  # grown in standing water (paddy rice)


CROPS: dict[str, Crop] = {
    "rice": Crop("rice", 120, 75, 0.20, 0.80, 35, flooded=True),
    "wheat": Crop("wheat", 130, 85, 0.18, 0.78, 32),
    "maize": Crop("maize", 110, 65, 0.18, 0.82, 35),
    "cotton": Crop("cotton", 165, 100, 0.18, 0.75, 38),
    "sugarcane": Crop("sugarcane", 330, 210, 0.22, 0.85, 38),
    "soybean": Crop("soybean", 100, 60, 0.18, 0.80, 35),
    "sorghum": Crop("sorghum", 115, 70, 0.18, 0.75, 38),
}


def get_crop(name: str) -> Crop:
    key = name.strip().lower()
    if key not in CROPS:
        raise ValueError(f"Unknown crop {name!r}. Known crops: {', '.join(CROPS)}")
    return CROPS[key]


def _shape(crop: Crop, das: float) -> float:
    green_mid = crop.peak_day * 0.5            # half-way through green-up
    senesce_mid = crop.peak_day + (crop.season_days - crop.peak_day) * 0.75
    k_up, k_down = 9 / crop.peak_day, 10 / max(crop.season_days - crop.peak_day, 1)
    rise = 1 / (1 + math.exp(-k_up * (das - green_mid)))
    fall = 1 / (1 + math.exp(-k_down * (das - senesce_mid)))
    return max(rise - fall, 0.0)


@lru_cache(maxsize=None)
def _peak_shape(crop: Crop) -> float:
    return max(_shape(crop, d) for d in range(0, crop.season_days + 1))


def expected_ndvi(crop: Crop, das: float) -> float:
    """Healthy-crop NDVI at ``das`` days after sowing (a double-logistic season curve)."""
    if das < 0:
        return crop.ndvi_base
    # normalised so the curve reaches ndvi_peak at its maximum
    return round(crop.ndvi_base + (crop.ndvi_peak - crop.ndvi_base) * _shape(crop, das) / _peak_shape(crop), 4)


def crop_coefficient(ndvi: float) -> float:
    """Kc from canopy NDVI (a widely used linear approximation), so crop water use = Kc x ET0."""
    return min(max(1.25 * ndvi + 0.1, 0.3), 1.25)
