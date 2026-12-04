# DawaCheck Rx

Photograph a handwritten prescription and the medicine packs you received. DawaCheck checks that they match, that no batch is in a DRAP alert, and that nothing has expired, then gives you the schedule in Urdu (with a simple English line and optional Urdu audio).

**Golden rule: Gemini reads. Python decides.** Gemini only extracts fields from the photos. Python does every comparison: name and strength matching, DRAP batch matching and expiry checks. The app never says a medicine is "safe".

Built for **Haripur Builders Hack Day** (Revnix, powered by MLH), 5 December 2026, by a team of 3. Full design: [SPEC.md](SPEC.md) and [docs/](docs/).

> **Disclaimer:** Not medical advice. Confirm every medicine with a pharmacist.
> یہ ایپ طبی مشورہ نہیں ہے۔ ہر دوا کی تصدیق فارماسسٹ سے کریں۔

---

## What it does

1. Upload 1 to 4 medicine pack photos. Gemini reads brand, strength, batch and expiry.
2. Upload the prescription. Gemini reads each line, and you confirm or correct it ("Looks right").
3. Python compares prescription and packs (match, strength differs, missing, extra), checks every batch against the DRAP alerts and checks every expiry date.
4. Results: one card per medicine, an overall RED / AMBER / GREY banner, and the schedule in Urdu with English under it. **Play in Urdu** speaks the schedule (Gemini TTS). If audio isn't available, the text stays on screen.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (SQLite), Pydantic 2, `google-genai`
- **Frontend:** React 19, Vite, Tailwind CSS
- **AI:** Gemini (extraction and text-to-speech)

## Setup on Windows 11

You need Python 3.12, Node.js (tested on Node 24) and a Gemini API key. The venv lives at the **repo root** (`dawacheck\.venv`), not in `backend\`.

```powershell
# one-time setup (from the repo root)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
copy backend\.env.example backend\.env
# then open backend\.env and set GEMINI_API_KEY

# backend (venv active), http://localhost:8000
cd backend
uvicorn app.main:app --reload --port 8000

# frontend (second terminal), http://localhost:5173
cd frontend
npm install
npm run dev

# tests (from backend, venv active)
pytest -q
# or without activating:  cd backend; ..\.venv\Scripts\python -m pytest -q
```

Check the backend is running: `Invoke-WebRequest http://localhost:8000/api/health`. It reports `gemini_key_set: true/false` and never the key itself.

Try the audio for a compared check (replace `1` with the check id):

```powershell
Invoke-WebRequest -Method Post http://localhost:8000/api/checks/1/speak -OutFile speak.wav
```

You get a WAV file. If TTS isn't available, the request fails with **501** and the Urdu text in the body.

## Environment variables (`backend\.env`)

`backend\.env` is never committed. `.env.example` has no secrets.

| Variable                | Default                         | Meaning                                                                         |
| ----------------------- | ------------------------------- | ------------------------------------------------------------------------------- |
| `GEMINI_API_KEY`        | *(empty)*                       | Your Gemini key. Never printed, logged or returned.                             |
| `GEMINI_MODEL`          | `gemini-3.8-flash`              | Extraction model                                                                |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.7-flash`              | Used after repeated 429/503. If empty, there is no fallback.                    |
| `GEMINI_TTS_MODEL`      | `gemini-3.8-flash-tts`          | Speech model. If empty or failing, `/speak` returns 501 and the app shows text only. |
| `DATABASE_URL`          | `sqlite:///./data/dawacheck.db` | Relative to `backend\`                                                          |
| `DEMO_CACHE`            | `0`                             | `1` = replay saved Gemini answers (from `backend\data\cache\`) instead of calling Gemini |
| `GEMINI_TIMEOUT_S`      | `25`                            | Per-call timeout, in seconds                                                    |
| `GEMINI_TOTAL_S`        | `90`                            | Time limit for a whole request, with retries and fallback                        |

Every successful Gemini answer is saved in `backend\data\cache\`. If Gemini fails (quota, busy, no internet), a saved answer for the same photo or text is used instead and the screen shows a **cached** badge.

## DRAP alert sources

The seed alerts (`backend/seed/alerts.json`) were copied from the Drug Regulatory Authority of Pakistan's alert pages. Results always link to the alert page. More alerts can be added on the **Alerts** page.

| Alert | Product                                      | Type         | Source                                                                                                                                                                                  |
| ----- | -------------------------------------------- | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 59    | Sandostatin LAR 20mg Injection               | falsified    | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/59-rapid-alert-spurious-falsified-drug-product-i-e-sandostatin-lar-20mg-injection-batch-380531/)          |
| 53    | Hexaxim Vaccine                              | falsified    | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/53-rapid-alert-spurious-falsified-hexaxim-vaccine-batch-x3h421va/)                                       |
| 66    | Tycin-D Ophthalmic Suspension                | substandard  | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/66-recall-alert-substandard-tycin-d-ophthalmic-suspension-by-welmed-pharmaceutical-industries-pvt-ltd-swabi/) |
| 65    | Preva-28F Tablet                             | substandard  | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/65-recall-alert-substandard-preva-28f-batch-8186-8181-by-aries-pharmaceuticals-pvt-ltd-peshawar/)         |
| 64    | Advil Cold & Sinus Caplets, Epanutin 100mg   | unregistered | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/64-rapid-alert-unregistered-advil-cold-sinus-caplets-and-epanutin-capsules/)                             |
| 63    | Dexatob Ear Drops                            | recall       | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/63-recall-alert-dexatob-ear-drops-adulterated-and-alergocit-tablet-substandard/)                         |
| 62    | Lebterex Injection 50mg/10mL                 | recall       | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/62-recall-alert-adulterated-lebterex-injection-50mg-10ml-by-bajwa-pharamceuticals-pvt-ltd-sheikhupura/) |

All DRAP alerts: <https://www.dra.gov.pk/category/safety_info/product_recalls>

## AI tools used

- **Claude Code** for planning and writing code.
- **Gemini** at runtime, through the `google-genai` SDK:
  - `gemini-3.8-flash`: reads pack and prescription photos into JSON, which Pydantic validates
  - `gemini-3.7-flash`: fallback when the main model is busy
  - `gemini-3.8-flash-tts`: speaks the Urdu schedule (voice `Kore`)

## Built before the event / built at the event

Revnix gave **written permission** to build before the event.

| Item                                                                                                                  | When                         |
| --------------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| docs/ (project report, architecture, workflow infographics 01–13)                                                     | Before the event             |
| SPEC.md, folder skeleton, requirements, `.env.example`, prompts (P1)                                                  | Before the event (3 Dec)     |
| P2 backend core: config, database, matcher, expiry, Gemini client, pack extraction, demo cache, routers, tests         | Before the event (3 Dec)     |
| P3 frontend core and P4 prescription + compare + Urdu schedule                                                        | Before the event (3 Dec)     |
| DRAP alert form, mobile layout, extra rule tests, verified DRAP seed alerts                                           | Before the event (3–4 Dec)   |
| P5: Urdu text-to-speech (`/speak`, AudioButton) and this README                                                       | Before the event (4 Dec)     |
| Test photos                                                                                                           | Teammate-written prescriptions with fake names; no real patient data |

## Privacy and safety

- No patient names are extracted, and no real patient data is used in tests, seed data or the demo.
- Gemini never compares dates, strengths or batches. Only Python does, with unit tests.
- A batch with no DRAP alert is shown as "no alert found", never as "safe".
