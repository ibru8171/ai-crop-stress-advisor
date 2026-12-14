"""Short, voice-friendly advisories in the farmer's language (text + optional voice note)."""
from __future__ import annotations

import importlib.util
import io
from typing import Optional

from .advisor import Assessment
from .llm import generate_text

LANG_CODES = {"English": "en", "Hindi": "hi", "Spanish": "es", "Tamil": "ta", "Marathi": "mr", "Telugu": "te",
              "Bengali": "bn", "Swahili": "sw", "French": "fr", "Portuguese": "pt", "Indonesian": "id"}

CROP_NAMES = {
    "Hindi": {"wheat": "गेहूँ", "rice": "धान", "maize": "मक्का", "cotton": "कपास", "sugarcane": "गन्ना",
              "soybean": "सोयाबीन", "sorghum": "ज्वार"},
    "Spanish": {"wheat": "trigo", "rice": "arroz", "maize": "maíz", "cotton": "algodón", "sugarcane": "caña de azúcar",
                "soybean": "soya", "sorghum": "sorgo"},
}
TEMPLATES = {
    "Hindi": {
        "greeting": "नमस्ते {farmer} जी। आपके {crop} खेत ({plot}) की इस हफ़्ते की जानकारी:",
        "ok": "फसल अपनी उम्र के हिसाब से अच्छी है। इस हफ़्ते कोई ख़ास काम नहीं है।",
        "irrigate": "खेत में पानी की कमी के संकेत हैं। अगले 2 दिनों में लगभग {mm} मिलीमीटर सिंचाई करें, शाम या सुबह के समय।",
        "wait_rain": "पानी की कमी के संकेत हैं, लेकिन इस हफ़्ते लगभग {rain} मिलीमीटर बारिश की संभावना है। बारिश का इंतज़ार करें, फिर मिट्टी देखें।",
        "paddy": "धान के खेत में पानी की कमी के संकेत हैं। खेत में 2 से 5 सेंटीमीटर पानी भरा रखें।",
        "sudden_drop": "पिछली तस्वीर के बाद फसल की हरियाली अचानक कम हुई है। खेत में जाकर कीड़े, बीमारी, पानी भराव या गिरे हुए पौधों की जाँच करें।",
        "below_expected": "कई हफ़्तों से फसल उम्मीद से कमज़ोर है। खाली जगह और नाइट्रोजन की कमी (पीली पत्तियाँ) देखें, और अपने कृषि अधिकारी से सलाह लें।",
        "heat": "इस हफ़्ते {t}°C तक गर्मी रहेगी। शाम को सिंचाई करें और दोपहर में छिड़काव न करें।",
        "heavy_rain": "इस हफ़्ते भारी बारिश ({rain} मिलीमीटर) की संभावना है। नालियाँ साफ़ रखें, सिंचाई न करें, और बारिश से ठीक पहले छिड़काव या खाद न डालें।",
    },
    "Spanish": {
        "greeting": "Hola {farmer}. Información de esta semana para su parcela de {crop} ({plot}):",
        "ok": "El cultivo se ve tan sano como se espera para su edad. No hace falta nada especial esta semana.",
        "irrigate": "Hay señales de falta de agua. Riegue unos {mm} milímetros en los próximos 2 días, por la tarde o temprano en la mañana.",
        "wait_rain": "Hay señales de falta de agua, pero se pronostican unos {rain} milímetros de lluvia esta semana. Espere la lluvia y luego revise el suelo.",
        "paddy": "Hay señales de falta de agua en el arrozal. Mantenga de 2 a 5 centímetros de agua en la parcela.",
        "sudden_drop": "El verdor bajó de golpe desde la última imagen. Recorra la parcela: busque plagas, enfermedades, encharcamiento o plantas caídas.",
        "below_expected": "El cultivo lleva varias semanas más débil de lo esperado. Revise huecos en la siembra y falta de nitrógeno (hojas pálidas), y consulte a su técnico agrícola.",
        "heat": "Se pronostica calor de hasta {t}°C. Riegue por la tarde y no fumigue en las horas de calor.",
        "heavy_rain": "Se pronostica lluvia fuerte ({rain} mm) esta semana. Limpie los canales de drenaje, no riegue y no fumigue ni abone justo antes de la lluvia.",
    },
}

_SYSTEM = (
    "You write weekly WhatsApp voice-note scripts for smallholder farmers. Write in the requested language, "
    "in simple everyday words a farmer with little schooling understands when it is read aloud. At most 90 "
    "words. Greet the farmer by name, say the most important action first, keep every number and unit, and "
    "never use technical terms like NDVI, satellite index or evapotranspiration. Use only the facts given; "
    "do not add new advice, chemicals or doses. Reply with the script only."
)


def english_message(farm: dict, a: Assessment) -> str:
    name = farm.get("farmer") or "farmer"
    return f"Hello {name}. This week's update for your {a.crop} field ({a.plot_id}): " + " ".join(a.actions)


def template_message(farm: dict, a: Assessment, language: str) -> Optional[str]:
    t = TEMPLATES.get(language)
    if t is None:
        return None
    crop = CROP_NAMES[language].get(a.crop, a.crop)
    parts = [t["greeting"].format(farmer=farm.get("farmer") or "", crop=crop, plot=a.plot_id)]
    for flag in a.flags:
        if flag == "water_stress":
            key = "paddy" if a.crop == "rice" else ("irrigate" if a.irrigate_mm else "wait_rain")
            parts.append(t[key].format(mm=f"{a.irrigate_mm:.0f}", rain=f"{a.rain_next7_mm:.0f}"))
        else:
            parts.append(t[flag].format(t=f"{a.tmax_next7_c:.0f}", rain=f"{a.rain_next7_mm:.0f}"))
    if not a.flags:
        parts.append(t["ok"])
    return " ".join(parts)


def compose(farm: dict, a: Assessment, language: Optional[str] = None) -> tuple[str, str]:
    """Return (message, source): Claude, Template or English fallback."""
    language = language or farm.get("language") or "English"
    english = english_message(farm, a)
    if language != "English":
        facts = (f"Language: {language}\nFarmer: {farm.get('farmer')}\nCrop: {a.crop}\nField: {a.plot_id}\n"
                 f"Status: {a.status}\nActions (English):\n- " + "\n- ".join(a.actions))
        text = generate_text(_SYSTEM, facts, max_tokens=2000)
        if text:
            return text, "Claude"
        templated = template_message(farm, a, language)
        if templated:
            return templated, "Template"
        return english, f"English (enable Claude for {language})"
    return english, "Template"


def can_speak() -> bool:
    return importlib.util.find_spec("gtts") is not None


def voice_note(text: str, language: str) -> Optional[bytes]:
    """MP3 voice note via gTTS (optional extra; sends the text to Google's speech service)."""
    if not can_speak():
        return None
    from gtts import gTTS

    buf = io.BytesIO()
    try:
        gTTS(text=text, lang=LANG_CODES.get(language, "en")).write_to_fp(buf)
    except Exception:
        return None
    return buf.getvalue()
