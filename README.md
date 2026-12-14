# 🛰️ Crop Stress Advisor

> Free satellite images + weather forecast → which fields need attention this week → a short voice message for each smallholder farmer, in their own language.

[![tests](https://github.com/ibru8171/ai-crop-stress-advisor/actions/workflows/tests.yml/badge.svg)](https://github.com/ibru8171/ai-crop-stress-advisor/actions/workflows/tests.yml) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![Streamlit](https://img.shields.io/badge/UI-Streamlit-red) ![Claude](https://img.shields.io/badge/LLM-Claude-orange) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

![🛰️ Crop Stress Advisor screenshot](docs/screenshot.png)

## The problem it solves

About 500 million smallholder farms produce a large share of the world's food, yet most farmers never
see an agronomist. Problems like water stress, pests or a failing crop stand are noticed late, when
the yield is already lost. Meanwhile the European Sentinel-2 satellites photograph every field on
Earth every five days, for free.

This tool connects the two. Extension workers, NGOs, cooperatives, agri-input companies and insurers
can monitor hundreds of plots and send each farmer one short, practical message a week, as a voice
note in their own language, which works for farmers who cannot read.

## Features

- **Compares each field with a healthy crop of the same age**: crop-specific NDVI growth curves for
  rice, wheat, maize, cotton, sugarcane, soybean and sorghum.
- **Judges each field against its own baseline**, which avoids false alarms from a field that is
  simply different:
  - **Water stress**: a recent decline while the field's water balance is short.
  - **Sudden drop**: a collapse between two images, so walk the field for pests, disease or lodging.
  - **Weak crop**: below the expected curve for weeks, so check for gaps or nitrogen shortage.
- **Water balance from real weather**: Open-Meteo (free, no key) gives the last 14 days and the next 7.
  Crop water use is reference evapotranspiration × a crop coefficient estimated from the canopy.
- **Concrete actions**: irrigate about N mm (and litres for the farm's area), or wait because rain is
  coming. Also heat warnings and heavy-rain drainage and no-spray advice. Paddy rice gets
  standing-water advice instead.
- **Messages in the farmer's language**:
  - built-in Hindi and Spanish templates;
  - any language with Claude (Tamil, Swahili, Marathi, Bengali, ...), kept under 90 words with no jargon;
  - optional **voice notes** (gTTS);
  - a CSV of all messages for bulk sending through any WhatsApp or SMS provider.
- **Dashboard**: status map, urgent fields first, field-vs-healthy curve, weather chart.

## How it works

```
 Sentinel-2 NDVI per plot (Earth Engine export, or simulated demo data)
        │
        ├─ expected NDVI for this crop at this age (double-logistic season curve)
        │     → health index = observed / expected, compared with the plot's own baseline
        │
 Open-Meteo: rain, ET0, temperature (14 days back, 7 ahead)
        │     → water deficit = Σ(ET0 × Kc) − rain;  Kc ≈ 1.25·NDVI + 0.1
        ▼
 rules → flags (water_stress, sudden_drop, below_expected, heat, heavy_rain) → status + actions
        ▼
 message in the farmer's language (Claude, or templates) → text / voice note / CSV for bulk send
```

### Use real satellite data

1. Open [Google Earth Engine](https://code.earthengine.google.com) (free for research, education and non-profits).
2. Paste [examples/gee_export_ndvi.js](examples/gee_export_ndvi.js), list your plots, press Run, and start the export.
3. Upload the exported CSV and your farms file ([samples/farms.csv](samples/farms.csv) is the template).

The script uses Sentinel-2 surface reflectance with the scene-classification cloud mask. Any other
source works if it produces `plot_id, date, ndvi`.

## Quick start

```bash
git clone https://github.com/ibru8171/ai-crop-stress-advisor.git
cd ai-crop-stress-advisor
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. **It works without any API key**: the machine-learning
and rule-based parts run fully offline.

### Turn on the Claude features (optional)

With Claude enabled, the weekly advisory is written in any language (Tamil, Swahili, Marathi, and so on) in simple, voice-friendly words, using only the computed facts. Without it, Hindi and Spanish templates are used, and English otherwise.

Sign in once with the Anthropic CLI (`ant auth login`), **or** set an API key from
https://console.anthropic.com:

```bash
# macOS/Linux
export ANTHROPIC_API_KEY=sk-ant-...
# Windows PowerShell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

| Variable | Default | Purpose |
|---|---|---|
| `CLAUDE_MODEL` | `claude-opus-5-5` | Claude model to use |
| `CLAUDE_EFFORT` | `medium` | Reasoning effort: `low`, `medium`, `high`, `xhigh`, `max` |
| `AI_OFFLINE` | unset | Set to `1` to force offline mode |

If Claude declines a request, the API retries it automatically on a fallback model (server-side
fallback). If Claude is unreachable, the app falls back to its built-in logic, so it never breaks.

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Project structure

```
cropai/
  crops.py     crop growth curves (expected NDVI by age), heat limits, crop coefficient
  data.py      demo farms, simulated Sentinel-2 series, CSV loaders (Earth Engine export accepted)
  weather.py   Open-Meteo client + offline fallback
  advisor.py   field assessment: health index, baseline comparison, water balance, actions
  messages.py  farmer messages (Claude / templates) and voice notes
  pipeline.py  assess all plots, summary table
examples/gee_export_ndvi.js   Earth Engine script for real NDVI
samples/farms.csv             farm file template
app.py                        dashboard
```

## Limitations

- Advice is a decision aid from satellite and weather data, not a field visit. Farmers should confirm
  in the field, and follow the local extension service for pesticide or fertiliser doses.
- Growth curves use typical values. Calibrate `crops.py` to local varieties and seasons for best results.
- Clouds hide fields during monsoons. The cloud mask removes them, but gaps can last for weeks.
  Sentinel-1 radar is a natural next step there.
- Small plots (under about 0.1 ha) are only a few 10 m pixels, so readings are noisier.
- Demo data is simulated. Real use needs real NDVI (see above). Voice notes via gTTS send the message
  text to Google's speech service; farmer phone numbers are not part of this tool.

## License

MIT. See [LICENSE](LICENSE).
