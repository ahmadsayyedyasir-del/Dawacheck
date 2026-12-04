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
4. Results: one card per medicine, an overall RED / AMBER / GREY banner, and the schedule in Urdu with English under it. Every card says **why** (written by Python from the values it compared: name similarity, both strengths, the matched DRAP batch, days to expiry). **Play in Urdu** speaks the schedule (Gemini TTS). If audio isn't available, the text stays on screen.
5. DRAP alerts page: **Check DRAP now** finds new alerts on dra.gov.pk, reads their products and batch numbers from the page and the PDF, and lists them for a person to **approve, edit, reject or keep pending**. Below it: the saved (trusted) alerts with their DRAP links and the date each was checked, a form to add an alert, and a JSON import.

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
| `GEMINI_MODEL`          | `gemini-3.6-flash`              | Extraction model                                                                |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash`              | Used after repeated 429/503. If empty, there is no fallback.                    |
| `GEMINI_TTS_MODEL`      | `gemini-3.8-flash-tts`          | Speech model. If empty or failing, `/speak` returns 501 and the app shows text only. |
| `DATABASE_URL`          | `sqlite:///./data/dawacheck.db` | Relative to `backend\`                                                          |
| `DEMO_CACHE`            | `0`                             | `1` = replay saved Gemini answers (from `backend\data\cache\`) instead of calling Gemini |
| `GEMINI_TIMEOUT_S`      | `25`                            | Per-call timeout, in seconds                                                    |
| `GEMINI_TOTAL_S`        | `90`                            | Time limit for a whole request, with retries and fallback                        |
| `DRAP_REQUEST_DELAY_S`  | `1.5`                           | Pause between two requests to dra.gov.pk during **Check DRAP now**              |
| `DRAP_MAX_REQUESTS`     | `30`                            | Most requests to dra.gov.pk in one run                                          |
| `DRAP_MIN_INTERVAL_S`   | `60`                            | A new run is refused (429) this soon after the last one                         |

Every successful Gemini answer is saved in `backend\data\cache\`. If Gemini fails (quota, busy, no internet), a saved answer for the same photo or text is used instead and the screen shows a **cached** badge.

## Updating DRAP alerts

**What DRAP offers (checked 4 Dec 2026):** no documented API. dra.gov.pk is a WordPress site; robots.txt only disallows `/wp-admin/` and we found no terms of use. It publishes: an RSS feed of product recalls (titles, links, dates; **no batch numbers**), the **Recall Alerts** page (the 10 newest alerts with their full tables, 10 more per page), the **All Updates** page (every post: alerts, safety alerts, tenders, news), the **Safety Alerts** page (safety communications, never batch numbers) and a **PDF** for each alert.

The batch tables are typed by hand and are not always right. On the live site we found: the Batch and Manufacturer columns swap from row to row (alerts 54, 69, 71); alert 71's web page shows a table copied from alert 69 while its PDF has the real product (Kanadex-N Cream, batch `L8-33`); alert 68's batch has a broken character in the page *and* the PDF; alert 61 prints no batch; alert 57's reference number says 56; two batches share one cell (alert 67). So reading is automatic, **trusting is not**.

**Discovery → extraction → human review → trusted alerts → matching:**

1. **Discover (automatic):** Alerts page → **Check DRAP now** (or `POST /api/drap/discover`, or `python scripts/drap_discover.py`). The backend reads robots.txt, the RSS feed (`feedparser`), Recall Alerts page 1 (more with "Also read older alerts" / `?pages=3`), All Updates and Safety Alerts (`httpx` + BeautifulSoup), then the PDF of each new or changed alert (`pdfplumber`). Older alerts listed only on All Updates are read one page at a time (3 per run); the rest wait for the next run. Politeness: robots.txt obeyed, 1.5 s between requests, at most 30 per run, one run per minute, only `https://dra.gov.pk`, timeouts and size limits. A source that fails is reported and the others are still used. DRAP's site is slow: a first run takes 2–4 minutes; later runs only re-read what changed.
2. **Extract (automatic, deterministic, no AI):** alert number, DRAP reference, action date, product, generic name, manufacturer, batch numbers, reason, classification, source URL and PDF link. The web table is cross-checked against the title and against the PDF's Batch column. Every doubt becomes an **issue** shown to the reviewer (swapped columns, product not named in the title, PDF and page disagree, unreadable or very short batch, no batch). Nothing is invented: an unreadable batch is shown but never saved.
3. **Store as pending:** one record per DRAP page (`drap_discoveries`, unique `source_url`), so running again never duplicates. Unchanged pages are skipped; a page that changes after review goes back to **pending** with a red "changed on DRAP" flag (the already-approved batches stay in use until re-approved). A notice whose every product is already saved with exactly the same batches (e.g. from the seed) is marked **already saved**. Safety communications are listed as information only.
4. **Review (person):** each card shows what was read, the issues, the PDF check, the saved alert it matches (and whether its batches are the same), and links to the DRAP page and PDF. The reviewer can edit every field, untick a product, **Save edits**, **Keep pending**, **Reject** (with a reason) or **Approve** — approval needs the box "I opened the DRAP page or PDF and compared every batch number" and refuses empty or unreadable batches.
5. **Trusted:** approval copies the products into `alerts` (source `drap_review`, `verified_on` = today, link to the discovery). Only `alerts` is used for batch matching. Every step is in the history (`drap_events`, `GET /api/drap/history`).

**Still available (manual):** the **Add a new DRAP alert** form (source `manual`), **Import an alerts file** / `python scripts/import_alerts.py my_alerts.json --dry-run` (source `import`), and `backend/seed/alerts.json` for every teammate (synced on **every** start, keyed by alert number + product). The seed sync never overwrites an alert a person entered, imported or approved in the app.

Every alert must link to a `dra.gov.pk` page (enforced by the API), and results always show that link and the date the batches were checked. Each batch is stored as printed plus a normalised form (`batch_norm`) for matching.

## DRAP alert sources

The seed alerts (`backend/seed/alerts.json`) were copied from the Drug Regulatory Authority of Pakistan's alert pages. Results always link to the alert page.

| Alert | Product                                      | Type         | Source                                                                                                                                                                                  |
| ----- | -------------------------------------------- | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 59    | Sandostatin LAR 20mg Injection               | falsified    | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/59-rapid-alert-spurious-falsified-drug-product-i-e-sandostatin-lar-20mg-injection-batch-380531/)          |
| 53    | Hexaxim Vaccine                              | falsified    | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/53-rapid-alert-spurious-falsified-hexaxim-vaccine-batch-x3h421va/)                                       |
| 66    | Tycin-D Ophthalmic Suspension                | substandard  | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/66-recall-alert-substandard-tycin-d-ophthalmic-suspension-by-welmed-pharmaceutical-industries-pvt-ltd-swabi/) |
| 65    | Preva-28F Tablet                             | substandard  | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/65-recall-alert-substandard-preva-28f-batch-8186-8181-by-aries-pharmaceuticals-pvt-ltd-peshawar/)         |
| 64    | Advil Cold & Sinus Caplets, Epanutin 100mg   | unregistered | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/64-rapid-alert-unregistered-advil-cold-sinus-caplets-and-epanutin-capsules/)                             |
| 63    | Dexatob Ear Drops                            | recall       | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/63-recall-alert-dexatob-ear-drops-adulterated-and-alergocit-tablet-substandard/)                         |
| 62    | Lebterex Injection 50mg/10mL                 | recall       | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/62-recall-alert-adulterated-lebterex-injection-50mg-10ml-by-bajwa-pharamceuticals-pvt-ltd-sheikhupura/) |

| 67    | Preva-28F Tablet (6 batches), Ferris 100mg Injection | substandard | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/auto-draft-2/) |
| 69    | Myteka 10mg, Betawis-G Cream, Promass Infusion | falsified / recall (adulterated) / substandard | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/69-recall-alert-substandard-myteka-10mg-tablet-betawis-g-cream-promass-infusion-100ml/) |
| 70    | Otrivin Nasal Spray, Euthyrox 100ug Tablets  | unregistered | [dra.gov.pk](https://www.dra.gov.pk/safety_info/product_recalls/recall_alerts/70-rapid-alert-unregistered-ortivin-nasal-spray-and-euthyrox-100ug-tablets/) |

Every entry has `verified_on: 2026-12-04`. Alert 67's Ferris batches are `26G041` and `25M032` (an earlier seed had glued them into one; found by the PDF cross-check). Alert 68 (Biowin, veterinary) is in `_pending_review`: the last character of its batch number is corrupted on the DRAP page and in its PDF, and we never guess one. Not in the seed, and found by **Check DRAP now** for review: alert 71 (Kanadex-N, batch `L8-33` in the PDF), alert 63's second product (Alergocit 5mg, batch `26D027`), alerts 60 and 61, and older ones.

All DRAP alerts: <https://www.dra.gov.pk/category/safety_info/product_recalls>

## API

Base URL `http://localhost:8000/api`, interactive docs at `http://localhost:8000/docs`. Errors are always `{"error": "<code>", "detail": "<message>"}`.

| Method | Endpoint | What it does |
| ------ | -------- | ------------ |
| GET    | `/health` | DB status, whether a Gemini key is set (never the key) |
| POST   | `/checks` | Start a check → `check_id` |
| POST   | `/checks/{id}/prescription` | 1 photo (field `image`): Gemini reads the lines, saved as a draft |
| PUT    | `/checks/{id}/prescription` | The user's confirmed lines (drug, strength, frequency, duration, instructions) |
| POST   | `/checks/{id}/packs` | 1–4 photos (field `images`): Gemini reads each pack; Python checks batch + expiry, with `alert_note` / `expiry_note` |
| POST   | `/checks/{id}/compare` | Python compares and builds the schedule; each result has a `reason` |
| POST   | `/checks/{id}/speak` | Urdu schedule as WAV, or 501 + text |
| GET    | `/checks/{id}` | The whole check |
| GET    | `/alerts` | Saved alerts + `count` + `last_verified` |
| POST   | `/alerts` | Add one alert (409 if already saved; `source_url` must be on dra.gov.pk) |
| POST   | `/alerts/import` | Add/update many alerts (`{"alerts": [...]}`), all or nothing |
| DELETE | `/alerts/{id}` | Delete an alert added in the app (seed alerts: edit the seed file) |
| GET    | `/alerts/drap-updates` | DRAP RSS notices not saved yet (writes nothing; 502 `drap_unreachable` offline). Older, kept for compatibility |
| POST   | `/drap/discover?pages=1&pdfs=true` | Check dra.gov.pk now; new/changed notices saved as pending. 429 `too_soon`, 502 `drap_unreachable` |
| GET    | `/drap/discoveries?status=&kind=` | Discovered notices + `counts` by review status + `last_run` |
| GET    | `/drap/discoveries/{id}` | One notice with its history (`events`) |
| PUT    | `/drap/discoveries/{id}/draft` | Save the reviewer's edits (stays pending) |
| POST   | `/drap/discoveries/{id}/approve` | `{products, source_checked: true, note}` → copied into `/alerts` (source `drap_review`) |
| POST   | `/drap/discoveries/{id}/reject` | `{reason}` |
| POST   | `/drap/discoveries/{id}/defer` | Keep pending `{note}` (also undoes a rejection) |
| GET    | `/drap/runs` · `/drap/history` | Past discovery runs · history of every alert change (discovery, edits, approvals, imports, form, seed) |

Statuses: pack alert `ALERT_MATCH` · `POSSIBLE_MATCH` · `NO_ALERT_FOUND` · `UNREADABLE`; expiry `EXPIRED` · `EXPIRES_SOON` (≤ 90 days) · `OK` · `UNKNOWN`; line `MATCHES_READING` · `SAME_GENERIC_DIFFERENT_BRAND` · `STRENGTH_DIFFERS` · `CHECK_WITH_PHARMACIST` · `NOT_FOUND_IN_PACKS`; extra pack `NOT_ON_PRESCRIPTION`; overall `RED` · `AMBER` · `GREY`.

## Tests

```powershell
cd backend
..\.venv\Scripts\python -m pytest -q                  # 222 tests, Gemini mocked, DRAP from saved pages, no network
..\.venv\Scripts\python scripts\smoke_test.py          # full flow against REAL Gemini (uses your key and quota)
..\.venv\Scripts\python scripts\make_test_prescription.py   # re-make the synthetic prescription photo
```

```powershell
cd frontend
npm test                                               # 8 component tests of the DRAP review dashboard (API mocked)
```

Live DRAP check (real dra.gov.pk, real browser; backend and frontend running, Playwright installed; it writes an approval, so point `DATABASE_URL` at a scratch database): `python backend\scripts\e2e_drap_review.py`. DRAP fixtures for the automated tests are real pages and PDFs saved on 4 Dec 2026 in `backend/tests/fixtures/drap/`.

The smoke test reads `tests/fixtures/packs/*` and `tests/fixtures/prescriptions/rx_synthetic.jpg` (typed in a handwriting font, no patient name). It runs checks → packs → prescription → confirm → compare → speak, on a temporary database.

## AI tools used

- **Claude Code** for planning and writing code.
- **Gemini** at runtime, through the `google-genai` SDK:
  - `gemini-3.6-flash`: reads pack and prescription photos into JSON, which Pydantic validates
  - `gemini-3.5-flash`: fallback when the main model is busy
  - `gemini-3.8-flash-tts`: speaks the Urdu schedule (voice `Kore`)

## Built before the event / built at the event

Revnix gave **written permission** to build before the event.

| Item                                                                                                                  | When                         |
| --------------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| docs/ (project report, architecture, workflow infographics 01–13)                                                     | Before the event             |
| SPEC.md, folder skeleton, requirements, `.env.example`, prompts (P1)                                                  | Before the event (3 Dec)     |
| P2 backend core: config, database, matcher, expiry, Gemini client, pack extraction, demo cache, routers, tests         | Before the event (3 Dec)     |
| P3 frontend core and P4 prescription + compare + Urdu schedule                                                        | Before the event (3 Dec)     |
| Mobile layout, extra rule tests, verified DRAP seed alerts                                                            | Before the event (3–4 Dec)   |
| P5: Urdu text-to-speech (`/speak`, AudioButton) and this README                                                       | Before the event (4 Dec)     |
| Explanations on every result, more expiry/duration/frequency formats, editable instructions, DRAP update workflow (RSS check, import, verified dates, alerts 67/69/70), TTS fixes | Before the event (4 Dec)     |
| Automated DRAP discovery (feed, Recall/All Updates/Safety pages, PDFs), human review dashboard, history, seed fixes (alert 67 Ferris) | 4 Dec (TODO: before or at the event?) |
| Test photos                                                                                                           | Teammate-written prescriptions with fake names; no real patient data |

## Privacy and safety

- No patient names are extracted, and no real patient data is used in tests, seed data or the demo.
- Gemini never compares dates, strengths or batches. Only Python does, with unit tests.
- A batch with no DRAP alert is shown as "no alert found", never as "safe".
