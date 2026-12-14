"""cropai: satellite + weather crop stress advisories, delivered in the farmer's language."""
from .advisor import Assessment, assess
from .crops import CROPS, crop_coefficient, expected_ndvi, get_crop
from .data import demo_farms, load_farms, load_ndvi, synthetic_ndvi
from .messages import compose, voice_note
from .pipeline import run, summary_table
from .weather import Weather, get_weather, parse_open_meteo, synthetic

__all__ = ["Assessment", "assess", "CROPS", "crop_coefficient", "expected_ndvi", "get_crop", "demo_farms",
           "load_farms", "load_ndvi", "synthetic_ndvi", "compose", "voice_note", "run", "summary_table",
           "Weather", "get_weather", "parse_open_meteo", "synthetic"]
