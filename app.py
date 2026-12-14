"""Crop Stress Advisor: satellite + weather, turned into a weekly voice message for each farmer."""
import os
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from cropai import compose, demo_farms, expected_ndvi, get_crop, load_farms, load_ndvi, run, summary_table, synthetic_ndvi
from cropai.llm import llm_available
from cropai.messages import LANG_CODES, can_speak, voice_note

st.set_page_config(page_title="Crop Stress Advisor", page_icon="🛰️", layout="wide")
st.title("🛰️ Crop Stress Advisor")
st.caption("Free satellite images + weather forecast → which fields need attention this week → a short voice "
           "message for each farmer, in their own language.")

offline = os.getenv("AI_OFFLINE", "").lower() in ("1", "true", "yes")
with st.sidebar:
    source = st.radio("Field data", ["Demo farms (simulated satellite data)", "Upload my farms + NDVI"])
    live = st.toggle("Live weather (Open-Meteo, free)", value=not offline,
                     help="Off, or when there is no internet: simulated weather, clearly labelled.")
    st.write("Messages: " + ("✅ Claude (any language)" if llm_available() else "⚪ templates (English, Hindi, Spanish)"))
    st.write("Voice notes: " + ("✅" if can_speak() else "⚪ optional extra (gTTS)"))

today = date.today()
if source.startswith("Demo"):
    farms = demo_farms(today)
    ndvi = synthetic_ndvi(farms, today)
else:
    st.sidebar.download_button("Farm file template", (Path(__file__).resolve().parent / "samples" / "farms.csv").read_text(encoding="utf-8"), "farms.csv")
    f_file = st.sidebar.file_uploader("Farms CSV", type="csv")
    n_file = st.sidebar.file_uploader("NDVI CSV (plot_id, date, ndvi), e.g. an Earth Engine export", type="csv")
    if not (f_file and n_file):
        st.info("Upload a farms file and an NDVI file. See the README for a Google Earth Engine script that "
                "exports real Sentinel-2 NDVI for your plots.")
        st.stop()
    try:
        farms, ndvi = load_farms(f_file.getvalue()), load_ndvi(n_file.getvalue())
    except ValueError as exc:
        st.error(str(exc))
        st.stop()


@st.cache_data(ttl=3600, show_spinner="Checking satellite data and weather for every plot...")
def assess_all(farms: pd.DataFrame, ndvi: pd.DataFrame, live: bool, today: date):
    return run(farms, ndvi, live_weather=live, today=today)


results = assess_all(farms, ndvi, live, today)
table = summary_table(results)

c1, c2, c3 = st.columns(3)
c1.metric("🔴 Act now", int((table["status"] == "Act now").sum()))
c2.metric("🟠 Watch", int((table["status"] == "Watch").sum()))
c3.metric("🟢 Good", int((table["status"] == "Good").sum()))

left, right = st.columns([3, 2])
with left:
    st.dataframe(table.drop(columns=["lat", "lon"]), hide_index=True, width="stretch")
with right:
    colors = {"Act now": "#d32f2f", "Watch": "#f57c00", "Good": "#388e3c"}
    st.map(table.assign(color=table["status"].map(colors)), latitude="lat", longitude="lon", color="color", size=40000)

st.divider()
plot_id = st.selectbox("Plot", table["plot"])
farm, a, weather = next(r for r in results if r[1].plot_id == plot_id)
st.subheader(f"{plot_id} · {a.crop} · day {a.das} after sowing · {a.status}")

g1, g2 = st.columns(2)
with g1:
    crop = get_crop(a.crop)
    sow = pd.Timestamp(farm["sowing_date"]).date()
    obs = ndvi[ndvi["plot_id"] == plot_id].copy()
    curve = pd.DataFrame({"day": range(0, max(a.das, 1) + 1)})
    curve["healthy crop"] = [expected_ndvi(crop, d) for d in curve["day"]]
    obs["day"] = [(d - sow).days for d in obs["date"]]
    long = pd.concat([
        curve.rename(columns={"healthy crop": "ndvi"}).assign(series="healthy crop"),
        obs.loc[obs["day"] >= 0, ["day", "ndvi"]].assign(series="this field"),
    ])
    st.markdown("**Greenness (NDVI): this field vs a healthy crop of the same age**")
    colors = alt.Scale(domain=["healthy crop", "this field"], range=["#9bbcf2", "#d1495b"])
    base = alt.Chart(long).encode(
        x=alt.X("day:Q", title="days after sowing"),
        y=alt.Y("ndvi:Q", title="NDVI", scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("series:N", scale=colors, legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["series", "day", alt.Tooltip("ndvi:Q", format=".2f")],
    )
    st.altair_chart(base.mark_line(strokeWidth=2.5) + base.transform_filter(
        alt.datum.series == "this field").mark_point(filled=True, size=45))
with g2:
    st.markdown(f"**Weather** ({weather.source}): rain and crop water use, mm/day")
    w = weather.daily.copy()
    w["crop water use"] = w["et0_mm"]  # reference ET; the crop uses Kc x this
    st.bar_chart(w.set_index("date")[["rain_mm", "crop water use"]])
    st.caption(f"Last 14 days water deficit: {a.water_deficit_mm} mm · next 7 days rain {a.rain_next7_mm} mm, "
               f"max {a.tmax_next7_c}°C")

for action in a.actions:
    st.markdown(f"- {action}")

language = st.selectbox("Message language", list(LANG_CODES),
                        index=list(LANG_CODES).index(farm.get("language")) if farm.get("language") in LANG_CODES else 0)
message, msg_source = compose(farm, a, language)
st.text_area(f"Message for {farm.get('farmer') or 'the farmer'} ({msg_source})", message, height=140)
if can_speak() and st.button("Make voice note"):
    audio = voice_note(message, language)
    if audio:
        st.audio(audio, format="audio/mp3")
        st.download_button("Download voice note", audio, f"{plot_id}_advisory.mp3", "audio/mpeg")
    else:
        st.warning("Could not create the voice note (no internet, or the language is not supported).")

if st.button("Prepare all messages (CSV)"):
    rows = []
    for f, assessment, _ in results:
        text, src = compose(f, assessment)
        rows.append({"plot_id": assessment.plot_id, "farmer": f.get("farmer", ""), "language": f.get("language", ""),
                     "status": assessment.status, "message": text, "written_by": src})
    st.download_button("Download messages.csv", pd.DataFrame(rows).to_csv(index=False), "messages.csv", "text/csv")
st.caption("Advice is a decision aid based on satellite and weather data. Always confirm in the field; "
           "for pesticide or fertiliser doses follow your local agriculture extension service.")
