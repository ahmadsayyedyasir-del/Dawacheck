# DawaCheck Rx: SPEC (single source of truth)

**Event:** Haripur Builders Hack Day (Revnix, powered by MLH), 5 December 2026. Team of 3.
**Plan A:** Revnix gave written permission to build before the event (see section 13).
**Golden rule:** *Gemini reads. Python decides.*

This file overrides the docs wherever they differ. In particular, section 6 replaces the thinner database diagram in `docs/HIGH_LEVEL_ARCHITECTURE.md`. Source documents: `docs/FINAL_PROJECT_REPORT.md`, `docs/HIGH_LEVEL_ARCHITECTURE.md`, `docs/visual_workflows/01..13`.

Milestone names: the docs call the prescription and audio milestones "P2" and "P3". This SPEC uses the roadmap in section 12, where those become **P4** and **P5**.

---

## 1. Goal and safety rules

### Goal

The user photographs a handwritten prescription and the medicine packs they received. Gemini **extracts** fields only. Python **decides** everything:

- it pairs prescription lines with packs and compares strengths,
- it matches batch numbers against DRAP alerts,
- it checks expiry dates.

The output is result cards plus a medicine schedule in Urdu, with a simple English line under it. Urdu audio is optional.

### Features

1. Upload 1 to 4 medicine pack photos.
2. Read a handwritten prescription (Gemini).
3. Extract medicine names and strengths from both the prescription and the packs.
4. Compare prescribed and received medicines: match, strength differs, missing, extra (Python).
5. Check batch numbers against the saved DRAP alerts (Python).
6. Check expiry dates: expired, expiring soon, OK, unknown (Python).
7. Build an Urdu + simple English schedule from a fixed table, with no AI (Python).
8. Speak the Urdu schedule with Gemini TTS (optional; text only if it fails).
9. Demo cache, so the demo still works offline.

### Non-negotiable safety rules

1. **Never output or display the word "safe".** The overall verdict is only RED, AMBER or GREY, never a green "safe".
   GREY text: **"No problems found in what we could read. Confirm with your pharmacist."**
   The one allowed use of the word is the required sentence in rule 2 (decision 5).
2. **NO_ALERT_FOUND always shows:** "This does not mean the medicine is safe."
   *Chat exception (5 Dec):* the chat assistant's replies do not repeat this sentence; its header carries the "Not medical advice" note instead. The result cards, the Results page and the printed slip keep this rule unchanged. The chat still never says "safe" (or "محفوظ" / "mehfooz") and always words NO_ALERT_FOUND as "no alert found in our verified list", never as proof of safety.
3. **Unreadable or low-confidence data is never guessed.** Return UNREADABLE, RETAKE or CHECK_WITH_PHARMACIST.
4. **The user must confirm or edit the extracted prescription lines before comparison.** Comparing before that returns 422.
5. **Every result screen shows this disclaimer, in English and Urdu:**
   "Not medical advice. Confirm every medicine with a pharmacist."
   "یہ ایپ طبی مشورہ نہیں ہے۔ ہر دوا کی تصدیق فارماسسٹ سے کریں۔"
6. **Never extract patient names.** Use no real patient data anywhere: tests, seed data or the demo. Demo prescriptions are written by teammates with fake names, because free-tier Gemini data may be used by Google.
7. **The LLM never compares dates, strengths or batches.** Only Python does.

---

## 2. Stack and dependencies

**Fixed stack. Do not add other tools.**

- Windows 11 + PowerShell
- Python **3.12**
- Node LTS

| Layer    | Packages                                                                                                                                                                    |
| -------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Backend  | `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2`, `pydantic>=2`, `pydantic-settings`, `python-multipart`, `google-genai`, `pytest`, `httpx`                |
| Frontend | `react`, `react-dom`; dev: `vite`, `@vitejs/plugin-react`, `tailwindcss`, `@tailwindcss/vite`                                                                   |
| Database | SQLite through SQLAlchemy 2.0 with portable column types only, so moving to Postgres later only means changing `DATABASE_URL`. No Alembic: run `create_all` on startup. |

- **Forbidden:** PostgreSQL, Docker, LangChain, LangGraph, auth, deployment, extra UI libraries, a router library.
- **Version pins:** pinned in P2 to the versions installed on Python 3.12.10: fastapi 0.165.0, uvicorn 0.55.0, SQLAlchemy 2.1.9, pydantic 2.14.4, pydantic-settings 2.16.4, python-multipart 0.0.34, google-genai 3.7.0, pytest 9.2.0, httpx 0.29.0.
- **Tailwind v4:** no `tailwind.config.js`. Use the `@tailwindcss/vite` plugin and `@import "tailwindcss";` in `index.css`.

### Windows 11 run commands (copy these into README in P5)

The venv lives at the **repo root** (`dawacheck\.venv`), not in `backend\`.

```powershell
# one-time setup (from the repo root)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
copy backend\.env.example backend\.env

# backend (venv active)
cd backend
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend
npm install
npm run dev

# tests (from backend, venv active)
pytest -q
# or without activating:  cd backend; ..\.venv\Scripts\python -m pytest -q
```

---

## 3. Folders and responsibilities

```
dawacheck/
  SPEC.md  README.md  .gitignore  docs/
  backend/
    requirements.txt  .env.example  pytest.ini
    app/
      main.py         FastAPI app, CORS, error handlers, startup (create_all + seed)         Dev 2
      config.py       pydantic-settings Settings read from .env                               Dev 2
      db.py           engine, session, SQLite PRAGMAs                                         Dev 2
      models.py       SQLAlchemy tables (section 6)                                           Dev 2
      schemas.py      Gemini schemas (section 7) + API request/response models (section 9)   Dev 1 + Dev 2
      routers/        HTTP only, thin: health.py checks.py alerts.py                          Dev 2
      services/
        gemini_client.py  the only place that calls Gemini (retries, fallback, timeout)       Dev 1
        extract.py        extract_packs(), extract_prescription()                             Dev 1
        tts.py            speak_urdu() -> WAV bytes                                           Dev 1
        demo_cache.py     read/write data/cache/<key>.json                                    Dev 1
        matcher.py        batch_norm, confusable, alert_status (pure, no I/O)                 Dev 2
        expiry.py         parse_expiry, expiry_status (pure, takes `today`)                   Dev 2
        compare.py        name score, strength, pairing, line status, overall (pure)          Dev 2
        schedule_ur.py    Urdu + English schedule and warnings (pure, fixed table)            Dev 2
      prompts/        packs.txt prescription.txt (plain-text Gemini instructions)             Dev 1
    seed/alerts.json  DRAP alerts, each with source_url                                       Dev 2
    data/             dawacheck.db + cache/ (git-ignored)
    tests/            test_matcher.py test_expiry.py test_compare.py test_schedule.py test_api.py   Dev 2
  frontend/                                                                                     Dev 3
    index.html  package.json  vite.config.js
    src/
      main.jsx  App.jsx (page switching with useState)  api.js (all fetch calls)  index.css
      pages/       NewCheck.jsx ConfirmRx.jsx Results.jsx Alerts.jsx
      components/  UploadZone.jsx RxTable.jsx ResultCard.jsx StatusBadge.jsx Disclaimer.jsx AudioButton.jsx
```

**Rules:**

- Routers stay thin.
- Rules stay pure: no database, network or clock inside `matcher`, `expiry`, `compare` or `schedule_ur`. Expiry functions take `today` as an argument.
- Gemini code lives only in `gemini_client.py`, `extract.py` and `tts.py`.
- Every input is validated, and Gemini JSON is never trusted without Pydantic validation.

`.gitignore` must cover `.env`, `backend/data/`, `.venv/`, `node_modules/` and `dist/`.

---

## 4. Workflows (one per image in `docs/visual_workflows/`)

**01 Complete system workflow:**

1. React starts a new check (`POST /api/checks`, which creates a `check_id`).
2. The user uploads the prescription photo (`POST /prescription`) and Gemini reads the handwriting into medicine lines.
3. The user confirms and fixes the lines; unclear words show in amber (`PUT /prescription`).
4. The user uploads 1–4 pack photos (`POST /packs`). Gemini reads each pack's brand, strength, batch and expiry, and Python checks each pack's DRAP alert and expiry.
5. `POST /compare`: Python compares the prescription with the packs (match, strength, missing, extra) and builds the Urdu + English schedule from the fixed table.
6. SQLite saves checks, packs and rx_lines, and React shows RED/AMBER/GREY cards plus the schedule.
7. Play audio is optional: Gemini TTS speaks the schedule, or the screen shows Urdu text only if TTS fails.
8. Every result says to confirm with a pharmacist.

**02 Medicine pack scanning:**

1. The user takes 1–4 pack photos (tip: avoid glare) and React sends them to `POST /api/checks/{id}/packs`.
2. FastAPI validates the files: jpeg, png or webp, at most 5 MB each. A bad file returns **400** with a clear message.
3. Gemini returns PackScan JSON. If the photo has blur, glare or cropping, the response carries **RETAKE** advice.
4. Python runs the DRAP alert check on every batch and the expiry check on every expiry date, then the packs are saved.
5. React shows pack cards with alert, expiry and the 2D-barcode hint "Also scan in Mehfooz Dawa".

**03 Gemini information extraction:**

1. FastAPI takes the image bytes plus `prompts/packs.txt`.
2. If `DEMO_CACHE=1` and a saved answer exists, it returns the **cached answer**, and the screen shows a "cached" badge.
3. Otherwise it calls Gemini with the model from `GEMINI_MODEL`, a JSON schema and low thinking. Gemini reads only visible text: one item per pack, an unsure batch left empty with legibility "partial", expiry copied exactly, and whether a 2D barcode is visible.
4. FastAPI validates the JSON with Pydantic. If it's invalid, it retries once with the validation error added; if it's still invalid, it returns **502**.
5. On success the answer is saved to the demo cache, and the fields go to Python, where every decision is made.

**04 Prescription image reading:**

1. The user uploads a teammate-written prescription with fake names. React sends it to `POST /api/checks/{id}/prescription`, and FastAPI checks the file type and size.
2. Gemini reads the handwriting with `prompts/prescription.txt`:
   - one line per medicine
   - names copied as written
   - frequency copied exactly (1+0+1, BD, HS)
   - Urdu kept in Urdu script
   - no patient names
   - an unsure word set to "partial"
3. If the photo is unclear, the response asks for a **RETAKE**. Otherwise the RxScan lines (drug, strength, form, frequency, duration, legibility, confidence) are saved as a draft (`rx_lines.confirmed = false`) and the Confirm Prescription screen opens.

**05 User confirmation and editing:**

1. ConfirmRx shows an editable table and highlights a cell in amber when confidence < 0.7 or legibility ≠ clear.
2. The user edits any wrong cell, which marks the line "edited", then clicks **"Looks right"**.
3. `PUT /api/checks/{id}/prescription` saves the lines with `confirmed = true` and the edited flags, and the check is ready for comparison.
4. Later, an **unreadable line left unedited** becomes CHECK_WITH_PHARMACIST.

**06 Prescription vs medicine comparison:**

1. `POST /api/checks/{id}/compare`. Python cleans the names: it drops tab, cap, syp, inj, numbers and units.
2. It scores each line against each pack's brand and generic name and keeps the best score.
3. The score decides the pairing:
   - **≥ 0.8:** pair the line and pack, then compare strength (g→mg, mcg→mg).
     - Same strength gives **MATCHES_READING**, or **SAME_GENERIC_DIFFERENT_BRAND** if only the generic matches.
     - Different strength gives **STRENGTH_DIFFERS**.
   - **0.6–0.8:** **CHECK_WITH_PHARMACIST** (unsure pairing).
   - **< 0.6:** **NOT_FOUND_IN_PACKS**.
4. A leftover pack becomes **NOT_ON_PRESCRIPTION**.
5. Overall colour, never "safe": RED for a DRAP alert, expired medicine or a strength difference; AMBER for anything that needs checking; GREY for "no problems found in what we could read".

**07 DRAP alert and batch checking:**

1. DRAP alerts are loaded at startup from `seed/alerts.json` into `alerts` and `alert_batches`.
2. Gemini provides the batch number with a confidence. If the batch is missing or confidence < 0.6, the result is **UNREADABLE**: no verdict, retake or ask a pharmacist.
3. Otherwise Python cleans the batch: uppercase, remove "BATCH NO / B.NO / LOT" and remove symbols. It then looks it up in alert batches.
4. An exact match gives **ALERT_MATCH**, shown with the alert number, type and DRAP link.
5. Otherwise Python runs a look-alike check (O→0, I/L→1, S→5, B→8, Z→2), or similarity ≥ 0.85 plus the same brand. A hit gives **POSSIBLE_MATCH** (recheck the batch).
6. Anything else gives **NO_ALERT_FOUND**, which does NOT mean the medicine is safe.

**08 Medicine expiry checking:**

1. Gemini copies the expiry text as printed, for example "EXP 03/2027". Python tries the known formats: MM/YYYY, MM-YY, MON YYYY, MON-YY, YYYY-MM, DD/MM/YYYY.
2. No date found gives **UNKNOWN**.
3. Otherwise Python completes the date (month only → last day of the month; YY → 20YY) and compares it with today:
   - already past: **EXPIRED**
   - ≤ 90 days away: **EXPIRES_SOON**
   - > 90 days away: **OK**
     >
4. The AI never compares dates.

**09 Urdu dosage schedule generation:**

1. Python starts from the confirmed frequency (1+0+1, BD, HS) and picks the pattern:
   - **a+b+c** → morning, noon and night, skipping zeros (1+0+1 → صبح ایک، رات ایک; ½ → آدھی).
   - **a code** → a fixed phrase (OD, BD, TDS, QID, HS, SOS).
   - **unknown** → ask the pharmacist.
2. It adds the duration (۵ دن تک, 5 days).
3. It adds warnings for STRENGTH, ALERT and EXPIRED.
4. It adds the simple English line ("Morning: 1, Night: 1").
5. The result is saved in `checks.urdu_summary` and shown right-to-left, with the English line under it.

**10 Urdu text-to-speech:**

1. The user presses play on the Results screen, and React calls `POST /api/checks/{id}/speak`.
2. Gemini TTS (`GEMINI_TTS_MODEL`) turns the Urdu text into speech.
3. If it works, FastAPI wraps the audio as WAV with Python's `wave` module and React plays it.
4. If not, the response is **501, text only**, and the Urdu schedule stays on screen. Audio is optional; the text is always shown.

**11 Error handling and fallback:**

1. An upload arrives. A bad type or size returns **400**.
2. FastAPI calls Gemini, and the outcome decides the next step:
   - **Reply with valid JSON:** use the data and save it to the demo cache.
   - **Reply with invalid JSON:** retry once with the error.
   - **429 busy:** wait 1 s and retry once, then switch to the fallback model (at most 3 calls). Both models 429 → **quota_exhausted**.
   - **403 free tier:** show a **setup message** (use a key from another Google project).
   - **More than 25 s:** **TRY AGAIN** (timeout).
   - **No internet:** if `DEMO_CACHE=1`, **REPLAY CACHED** with a "cached" badge; otherwise show a clear **ERROR** message.
3. Also covered:
   - **RETAKE** for a blurry or glare photo
   - **TEXT ONLY** when TTS fails
   - **BACKUPS**: phone hotspot, 2 Gemini keys, backup video, printed screenshots

**12 Two-minute demo workflow:**

1. **0:00** Hook: hold up a box.
2. **0:15** Problem: hard-to-read prescriptions and DRAP alerts.
3. **0:30** Solution: "Gemini reads, Python decides, Urdu schedule".
4. If the internet is down, turn on `DEMO_CACHE=1` (saved answers, "cached" badge), with the backup video, hotspot and screenshots as further fallback.
5. **0:40** Upload the prescription, the lines appear, and fix one amber word.
6. Upload 3 packs:
   - pack 1 **MATCHES_READING**
   - pack 2 **STRENGTH_DIFFERS**
   - pack 3, the prop box, **ALERT_MATCH**
7. Play the Urdu schedule.
8. **1:30** Why Gemini and safety: we never say "safe", and the app works alongside Mehfooz Dawa.
9. **1:50** Close: "Before you take it, DawaCheck it."

**13 Team integration workflow:**

1. **10:30** Everyone reads SPEC.md, so the data formats and endpoints are fixed.
2. **10:45–12:15** Work in parallel:
   - Dev 1 builds the Gemini functions that return checked data.
   - Dev 2 builds the endpoints and logic against a mock Gemini.
   - Dev 3 builds the four screens on sample JSON.
3. **12:15** Join up: the real Gemini replaces the mock, and `api.js` points at the real backend.
4. Test one full run (upload packs → result cards).
5. Commit to Git after every working step.
6. Repeat for prescription + comparison (roadmap **P4**), then Urdu audio (roadmap **P5**).
7. **14:35** Feature freeze, then testing, README, backup video and submission.

---

## 5. Config (`backend/.env`, loaded with pydantic-settings)

`.env.example` ships with no secret values. The real `.env` is never committed.

| Variable                  | Default                           | Meaning                                                                                                       |
| ------------------------- | --------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `GEMINI_API_KEY`        | *(empty)*                       | Gemini key. **Never print, log or return it.** `/health` reports only `gemini_key_set: true/false`. |
| `GEMINI_MODEL`          | `gemini-3.6-flash` (in .env.example) | Extraction model. Verified with `client.models.list()`.                                         |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash`              | Used after repeated 429s. If empty, there is no fallback. Verified with `client.models.list()`.  |
| `GEMINI_TTS_MODEL`      | `gemini-3.8-flash-tts`          | Speech model, available on our key (P5). If empty or failing, `/speak` returns 501 with text. |
| `DATABASE_URL`          | `sqlite:///./data/dawacheck.db` | Relative to `backend/`. Changing it is enough to move to Postgres later.                                    |
| `DEMO_CACHE`            | `0`                             | `1` = replay saved Gemini answers when the key exists.                                                      |
| `GEMINI_TIMEOUT_S`      | `25`                            | Per-call timeout in seconds.                                                                                  |

---

## 6. Database (overrides the diagram in the docs)

Engine settings:

- `connect_args={"check_same_thread": False}`.
- On every connect, run `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL`.
- Portable types only: Integer, String, Text, Float, Boolean, Date, DateTime, JSON.
- `create_all` runs on startup.

**alerts**

| Column         | Type         | Notes                                                              |
| -------------- | ------------ | ------------------------------------------------------------------ |
| id             | Integer PK   |                                                                    |
| alert_no       | String       | DRAP alert number                                                  |
| alert_date     | Date, null   |                                                                    |
| product_name   | String       | brand + strength as in the alert                                   |
| generic_name   | String, null |                                                                    |
| manufacturer   | String, null |                                                                    |
| classification | String       | `falsified` \| `substandard` \| `unregistered` \| `recall` |
| reason         | Text         |                                                                    |
| source_url     | String       | link to the DRAP page (required)                                   |
| created_at     | DateTime     | default now (UTC)                                                  |

**alert_batches**

| Column     | Type                    | Notes                                  |
| ---------- | ----------------------- | -------------------------------------- |
| id         | Integer PK              |                                        |
| alert_id   | Integer FK → alerts.id |                                        |
| batch_no   | String                  | exactly as printed in the alert        |
| batch_norm | String, **INDEX** | `batch_norm(batch_no)` (section 8.1) |

**checks**

| Column       | Type          | Notes                                                                      |
| ------------ | ------------- | -------------------------------------------------------------------------- |
| id           | Integer PK    | the `check_id`                                                           |
| created_at   | DateTime      | default now (UTC)                                                          |
| status       | String        | `new` → `rx_draft` → `rx_confirmed` → `compared`                |
| model_id     | String, null  | model that answered the last Gemini call (from the cache file when cached) |
| latency_ms   | Integer, null | latency of the last Gemini call                                            |
| overall      | String, null  | `RED` \| `AMBER` \| `GREY`, set by compare                           |
| urdu_summary | Text, null    | spoken by `/speak` (section 8.9)                                         |
| compare_json | JSON, null    | the full `/compare` response                                             |

**packs**

| Column                                          | Type                          | Notes                                                                                 |
| ----------------------------------------------- | ----------------------------- | ------------------------------------------------------------------------------------- |
| id                                              | Integer PK                    |                                                                                       |
| check_id                                        | Integer FK → checks.id       |                                                                                       |
| image_index                                     | Integer                       | 0-based position of the photo in the upload                                           |
| brand_name, generic_name, strength, dosage_form | String, null                  | from Gemini                                                                           |
| batch_no                                        | String, null                  | from Gemini, as printed                                                               |
| batch_norm                                      | String, null                  | Python                                                                                |
| exp_raw                                         | String, null                  | from Gemini, as printed                                                               |
| exp_date                                        | Date, null                    | Python (parsed)                                                                       |
| reg_no                                          | String, null                  | from Gemini                                                                           |
| has_2d_barcode                                  | Boolean                       | from Gemini                                                                           |
| legibility                                      | String                        | `clear` \| `partial` \| `unreadable`                                            |
| confidence                                      | Float                         | 0–1                                                                                  |
| alert_status                                    | String                        | `ALERT_MATCH` \| `POSSIBLE_MATCH` \| `NO_ALERT_FOUND` \| `UNREADABLE`         |
| alert_id                                        | Integer FK → alerts.id, null | set for ALERT_MATCH and POSSIBLE_MATCH                                                |
| expiry_status                                   | String                        | `EXPIRED` \| `EXPIRES_SOON` \| `OK` \| `UNKNOWN`                              |
| raw_json                                        | JSON                          | the validated PackItem (keeps `mfg_raw` and `manufacturer`, which have no column) |

**rx_lines**

| Column                                                    | Type                    | Notes                                                          |
| --------------------------------------------------------- | ----------------------- | -------------------------------------------------------------- |
| id                                                        | Integer PK              |                                                                |
| check_id                                                  | Integer FK → checks.id |                                                                |
| line_no                                                   | Integer                 |                                                                |
| drug_text                                                 | String                  | as written, or as edited by the user                           |
| strength, dosage_form, frequency_raw, duration_raw, notes | String, null            |                                                                |
| legibility                                                | String                  | `clear` \| `partial` \| `unreadable` (as Gemini read it) |
| confidence                                                | Float                   | 0–1                                                           |
| confirmed                                                 | Boolean                 | false while a draft, true after PUT                            |
| edited                                                    | Boolean                 | true if the user changed any editable field                    |
| raw_json                                                  | JSON                    | the validated RxLine as Gemini returned it                     |

**Seed:** on **every** startup, `seed/alerts.json` is synced into `alerts`: each entry is added, or updated in place, keyed by (alert_no, product_name), and alerts added in the app are never removed (section 14). Each entry in `batch_nos` becomes an `alert_batches` row with `batch_norm`. The seed holds 15 products from alerts 53, 59, 62–67, 69 and 70, each copied from its dra.gov.pk page with `verified_on`. Alert 68 is listed in `_pending_review`.

---

## 7. Gemini: schemas, prompts, reliability, demo cache, TTS

### 7.1 Call shape (google-genai SDK, direct calls, no frameworks)

```python
client = genai.Client(api_key=settings.GEMINI_API_KEY)
resp = client.models.generate_content(
    model=model,
    contents=[types.Part.from_bytes(data=img, mime_type=mime), ..., prompt_text],
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=PackScan,          # or RxScan
        thinking_config=types.ThinkingConfig(thinking_level="low"),
    ),
)
parsed = resp.parsed   # then validate again with Pydantic
```

**Verified in P2 (google-genai 3.7.0):** these signatures match. `ThinkingConfig(thinking_level="low")` is accepted. The per-call timeout is `GenerateContentConfig(http_options=types.HttpOptions(timeout=<milliseconds>))`. API errors are `google.genai.errors.APIError` with `.code`; timeouts and connection failures surface as `httpx.TimeoutException` / `httpx.TransportError`.

### 7.2 Schemas (Pydantic, in `schemas.py`)

```text
Legibility  = "clear" | "partial" | "unreadable"
ImageIssue  = "none" | "blur" | "glare" | "cropped" | "not_medicine"

PackItem  { brand_name?, generic_name?, strength?, dosage_form?, batch_no?, exp_raw?, mfg_raw?,
            reg_no?, manufacturer?, has_2d_barcode: bool, legibility: Legibility,
            confidence: float 0..1, image_index: int }
PackScan  { items: list[PackItem], image_issue: ImageIssue, retake_advice? }

RxLine    { line_no: int, drug_text: str, strength?, dosage_form?, frequency_raw?, duration_raw?,
            notes?, legibility: Legibility, confidence: float 0..1 }
RxScan    { lines: list[RxLine], image_issue: ImageIssue }
```

- `?` means the field is optional (`str | None`, default None).
- Fields are explained to Gemini through the schema (field names, plus `Field(description=...)` if needed), not by expanding the prompt.
- After parsing, Python also checks that `0 ≤ image_index < number of images` and that `0 ≤ confidence ≤ 1`. Any failure counts as invalid JSON and goes to the retry path.

### 7.3 Prompts

- `prompts/packs.txt` and `prompts/prescription.txt` hold the exact text agreed in the plan. They are read from disk on every call, so editing a prompt needs no code change.
- The prompt goes last in `contents`, after the image parts.

### 7.4 Reliability (all inside `gemini_client.py`)

| Situation                            | Behaviour                                                                                  | HTTP to the frontend                                                                                           |
| ------------------------------------ | ------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
| 429 / 503 busy                       | Retry the main model once after 1 s, then try `GEMINI_FALLBACK_MODEL` once (if set). **At most 3 Gemini calls per request**, JSON retry included | 429 `quota_exhausted` if the last answer from both models was 429 ("Gemini free quota is used up. Wait, use another API key, or use saved demo photos."); otherwise 502 `gemini_busy` |
| 403 "free tier not available"        | No retry                                                                                   | 502 `gemini_setup`: "Gemini free tier is not available for this key. Use a key from another Google project." |
| Invalid JSON or validation failure   | Retry once with the validation error appended to the prompt                                | 502 `gemini_bad_json` if still invalid                                                                       |
| No reply within `GEMINI_TIMEOUT_S` | No retry                                                                                   | 504 `gemini_timeout` ("Try again")                                                                           |
| No internet or connection error      | If `DEMO_CACHE=1`, the cache was already checked before the call (7.5)                   | 502 `gemini_unreachable`                                                                                     |

Every call stores `model_id` and `latency_ms` on the check.

### 7.5 Demo cache (`demo_cache.py`)

- **Key:** `sha256(call_name + image bytes)`. `call_name` is `packs` or `prescription`; with several images, their bytes are concatenated in upload order.
- **File:** `data/cache/<key>.json`, containing `{call, model, created_at, data}`.
- **Always write** the cache after a successful, validated answer.
- **Before calling Gemini:** if `DEMO_CACHE=1` and the key exists, return the cached `data` with `cached=true`. The UI shows a **"cached"** badge.
- **When Gemini fails** (quota, busy, timeout, no internet), even with `DEMO_CACHE=0`: if a saved answer exists, return it with `cached=true` instead of the error.
- **Per image:** a multi-image upload with no saved answer of its own is built from one saved answer per image (`image_index` renumbered). A successful multi-image answer with `image_issue=none` is also saved per image.

### 7.6 Text-to-speech (`tts.py`)

- Call `generate_content(model=GEMINI_TTS_MODEL, contents=text, config=GenerateContentConfig(response_modalities=["AUDIO"], speech_config=<prebuilt voice from the speech-generation docs>))`.
- Voice: prebuilt **`Kore`**. One call, limited by `GEMINI_TIMEOUT_S`.
- The returned PCM is wrapped into WAV with the stdlib `wave` module: mono, 16-bit, 24 kHz (speech-generation docs). The rate is read from the audio part's `mime_type` (`audio/L16;codec=pcm;rate=24000`), with 24000 when it isn't given.
- **What is spoken:** only the Urdu schedule, built from `compare_json`: "<drug_text>: <schedule_ur>" per line, e.g. "Panadol: صبح ایک، رات ایک". `drug_text` is the name the user confirmed (URLs removed; "دوا ۱" if empty). From `schedule_ur` (which carries its Urdu warnings), English, status codes, Latin alert numbers and URLs are removed. No English summary line is spoken.
- **Cache:** key `sha256("tts" + model + voice + text)`, audio in `data/cache/<key>.wav` with metadata in `<key>.json`. Same rules as 7.5: always written after success, read first when `DEMO_CACHE=1`, replayed when Gemini fails.
- On any failure, including an empty `GEMINI_TTS_MODEL`, return **501** with the text, and the screen keeps the Urdu text.

---

## 8. Deterministic Python rules (pure functions, fully unit-tested)

### 8.1 Batch normalisation (`matcher.py`)

`batch_norm(s)`:

1. Return None if `s` is null or blank.
2. Uppercase and trim.
3. Strip a leading prefix, longest first: `BATCH NO`, `BATCH`, `B.NO`, `B NO`, `LOT`.
4. Remove every non-alphanumeric character.
5. Return None if the result is empty.

Example: `"B.No. 380531"` → `"380531"`.

`confusable(s)`: replace `O→0`, `I→1`, `L→1`, `S→5`, `B→8`, `Z→2` in an already normalised string.

### 8.2 Alert status (first rule that applies)

1. Batch missing (`batch_norm` is None) **or** pack `confidence < 0.6` → **UNREADABLE**
2. Exact `batch_norm` equal to any `alert_batches.batch_norm` → **ALERT_MATCH** (with `alert_id`)
3. For any alert batch: `confusable(pack) == confusable(batch)`, **or** `difflib.SequenceMatcher(None, pack, batch).ratio() ≥ 0.85` **and** a brand token overlaps the alert's `product_name` → **POSSIBLE_MATCH** (with `alert_id`)
4. Otherwise → **NO_ALERT_FOUND**

- **Brand tokens:** lowercase alphanumeric words of 3 or more characters in the pack's `brand_name`, matched against the same kind of words in `product_name`. No brand means no overlap.
- **Ties:** when several alerts match, the lowest `alert_id` wins.
- **Product check on an exact match (section 15):** the status stays `ALERT_MATCH`, but the note says whether the pack's name agrees with the alert product (same brand; same generic but other brand; different medicine; name not readable). Short batches such as `042` can repeat between companies.
- Only the `alerts` table is matched. Discovered DRAP notices are not, until a person approves them (section 15).
- **Bad photo (decision 8):** decided per pack. A pack whose batch is empty, or that the reading marked `unreadable`, is saved as **UNREADABLE**; a pack whose batch was read is always checked against the DRAP alerts (low confidence still makes it UNREADABLE in 8.2). `image_issue` is one flag for the whole upload: it only adds the retake banner and `retake_advice`, and never blocks another pack's check.

### 8.3 Expiry (`expiry.py`)

- **Formats:** `MM/YYYY` (also `MM-YYYY`, `MM.YYYY`), `MM-YY`, `MON YYYY`, `MON-YY`, `YYYY-MM`, `DD/MM/YYYY`.
  - A leading `EXP`, `EXP.`, `EXPIRY` or `EXP DATE`, and an optional `:`, are allowed.
  - `MON` is a 3-letter English month, in any case.
  - Matching is case-insensitive.
- **Month only** → the last day of that month. **2-digit year** → `20YY`. A full date (`DD/MM/YYYY`) → that day.
- **Status** (`today` is passed in):
  - `exp_date < today` → **EXPIRED**
  - `exp_date − today ≤ 90 days` → **EXPIRES_SOON**
  - otherwise → **OK**
  - unparseable or empty → **UNKNOWN**

Examples: `"EXP 03/2027"` → 2027-03-31. `"MAR-25"` → 2025-03-31, which is EXPIRED. `""` → UNKNOWN.

### 8.4 Strength (`compare.py`)

1. Lowercase and remove spaces. Units: `g → mg ×1000`, `mcg → mg ÷1000`, `mg` unchanged.
2. A **single number with a unit** (e.g. `500mg`, `0.5g`) is compared numerically in mg.
3. A **combination** (contains `/` or `+`, e.g. `500/125mg`) is compared as normalised strings.
4. Result: `SAME`, `DIFFERS` or `UNCLEAR`.
   - **UNCLEAR:** unparseable, a bare number with no unit, or a single number on one side and a combination on the other.
   - **Missing** on either side → UNCLEAR (decision 7).

UNCLEAR becomes **CHECK_WITH_PHARMACIST**.

Examples: `"0.5 g"` equals `"500mg"`. `"250mg"` vs `"500 mg"` → DIFFERS.

### 8.5 Name score

- **`name_norm`:**
  1. Lowercase and remove punctuation.
  2. Drop the words `tab`, `tablet`, `cap`, `capsule`, `syp`, `syrup`, `inj`, `susp`.
  3. Drop numbers and units (`mg`, `g`, `mcg`, `ml`).
  4. Collapse spaces.
- **Scores:** `brand_score = ratio(name_norm(line.drug_text), name_norm(pack.brand_name))` and `generic_score = ratio(..., name_norm(pack.generic_name))`, using difflib.
  - A missing name scores 0.
  - `name_score = max(brand_score, generic_score)`.

### 8.6 Pairing (greedy, best score first)

1. Score every (confirmed line × pack) pair.
2. Sort by score, descending. Ties go to the lower `line_no`, then the lower `image_index`.
3. Walk the list and take a pair when neither the line nor the pack is used yet and the score is ≥ 0.6.
4. The score decides the result:
   - **≥ 0.8** → paired (status from 8.7)
   - **0.6–0.8** → paired, status **CHECK_WITH_PHARMACIST**
   - **< 0.6** (line never paired) → **NOT_FOUND_IN_PACKS**, `pack_id = null`
5. A pack that was never paired → **NOT_ON_PRESCRIPTION** (in `extra_packs`).

### 8.7 Line status (paired with a score ≥ 0.8)

1. Strength `DIFFERS` → **STRENGTH_DIFFERS**
2. Strength `UNCLEAR` or missing → **CHECK_WITH_PHARMACIST**
3. `generic_score ≥ 0.8` and `brand_score < 0.8` → **SAME_GENERIC_DIFFERENT_BRAND** (decision 6)
4. Otherwise → **MATCHES_READING**

This keeps the priority STRENGTH_DIFFERS > SAME_GENERIC_DIFFERENT_BRAND > MATCHES_READING.

**Override:** a line that was **not edited** and whose legibility is `unreadable` → **CHECK_WITH_PHARMACIST**, whatever it paired with. It still uses its pack, so that pack is not counted as extra.

### 8.8 Overall colour

Evaluated over every line status, every `NOT_ON_PRESCRIPTION`, and every pack's `alert_status` and `expiry_status`:

- **RED** if any `ALERT_MATCH`, `EXPIRED` or `STRENGTH_DIFFERS`.
- **AMBER** if any `POSSIBLE_MATCH`, `UNREADABLE`, `EXPIRES_SOON`, expiry `UNKNOWN`, `CHECK_WITH_PHARMACIST`, `NOT_FOUND_IN_PACKS`, `NOT_ON_PRESCRIPTION` or `SAME_GENERIC_DIFFERENT_BRAND`.
- Otherwise **GREY**.

> Decision (P2): an expiry `UNKNOWN` counts as **AMBER**, so a pack whose expiry could not be read never gives GREY.

All statuses:

- **Pack alert:** `ALERT_MATCH`, `POSSIBLE_MATCH`, `NO_ALERT_FOUND`, `UNREADABLE`
- **Pack expiry:** `EXPIRED`, `EXPIRES_SOON`, `OK`, `UNKNOWN`
- **Line:** `MATCHES_READING`, `SAME_GENERIC_DIFFERENT_BRAND`, `STRENGTH_DIFFERS`, `CHECK_WITH_PHARMACIST`, `NOT_FOUND_IN_PACKS`
- **Extra pack:** `NOT_ON_PRESCRIPTION`
- **Overall:** `RED`, `AMBER`, `GREY`

### 8.9 Urdu + English schedule (`schedule_ur.py`, fixed table, NO AI)

**Frequency input:** trim it. For codes, uppercase and remove dots and spaces, so `b.d.` becomes `BD`.

**Pattern `a+b+c` (also `a-b-c`):**

- Each value is `0`, `1`, `2`, `3`, or a half written as `½`, `1/2` or `0.5` (decision 11).
- Zeros are skipped. All zeros, or any other value, → unknown.

| Value          | Urdu     | English |
| -------------- | -------- | ------- |
| 1              | ایک   | 1       |
| 2              | دو     | 2       |
| 3              | تین   | 3       |
| ½ / 1/2 / 0.5 | آدھی | ½      |

| Slot | Urdu       | English |
| ---- | ---------- | ------- |
| a    | صبح     | Morning |
| b    | دوپہر | Noon    |
| c    | رات     | Night   |

- Urdu joins the parts with `، `: `صبح {a}، دوپہر {b}، رات {c}`. English: `Morning: {a}, Noon: {b}, Night: {c}`.
- Example: `1+0+1` → **"صبح ایک، رات ایک"** / **"Morning: 1, Night: 1"**

**Codes:**

| Code                   | Urdu                                                              | English                           |
| ---------------------- | ----------------------------------------------------------------- | --------------------------------- |
| OD                     | دن میں ایک بار                                         | Once a day                        |
| BD                     | دن میں دو بار                                           | Two times a day                   |
| TDS                    | دن میں تین بار                                         | Three times a day                 |
| QID                    | دن میں چار بار                                         | Four times a day                  |
| HS                     | رات سونے سے پہلے                                     | At bedtime                        |
| SOS / PRN              | ضرورت کے وقت                                            | When needed                       |
| *(unknown or empty)* | خوراک واضح نہیں، فارماسسٹ سے پوچھیں | Dose unclear, ask your pharmacist |

**Duration:**

- `N day(s) | week(s) | month(s)` (case-insensitive) → Urdu `N دن تک` / `N ہفتے تک` / `N مہینے تک`, and English `for N days|weeks|months` (singular when N = 1).
- `N` is written with Urdu digits in the Urdu line (۵ دن تک), as in image 09.
- A missing or unparseable duration adds nothing; the raw text still shows on the card.
- The duration is joined with `، ` in Urdu and `, ` in English. Example: `صبح ایک، رات ایک، ۵ دن تک` / `Morning: 1, Night: 1, for 5 days`.

**Warnings** are appended to that line's `schedule_ur` / `schedule_en`, each on a new line:

| Trigger                 | Urdu                                                                                                                                   | English                                                                  |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Line STRENGTH_DIFFERS   | طاقت نسخے سے مختلف ہے، فارماسسٹ سے تصدیق کریں                                                     | Strength differs from the prescription. Confirm with your pharmacist.    |
| Paired pack ALERT_MATCH | یہ بیچ ڈریپ الرٹ {alert_no} میں شامل ہے۔ استعمال سے پہلے فارماسسٹ سے رابطہ کریں | This batch is in DRAP alert {alert_no}. Contact a pharmacist before use. |
| Paired pack EXPIRED     | یہ دوا زائد المیعاد ہے                                                                                               | This medicine has expired.                                               |

**Summaries (fixed template, decision 10):** each summary is the overall sentence plus one line per Rx line, in the form `{drug_text}: {schedule}`, with warnings included. The Urdu summary is stored in `checks.urdu_summary`; the English summary is kept in `compare_json`.

| Overall | Urdu                                                                                                                           | English                                                                |
| ------- | ------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------- |
| RED     | مسئلہ ملا ہے۔ دوا استعمال کرنے سے پہلے فارماسسٹ سے رابطہ کریں۔              | Problem found. Contact a pharmacist before using this medicine.        |
| AMBER   | کچھ چیزوں کی جانچ ضروری ہے۔ فارماسسٹ سے پوچھیں۔                                         | Some things need checking. Ask your pharmacist.                        |
| GREY    | جو ہم پڑھ سکے اس میں کوئی مسئلہ نہیں ملا۔ اپنے فارماسسٹ سے تصدیق کریں۔ | No problems found in what we could read. Confirm with your pharmacist. |

> A teammate who writes Urdu should proofread the three overall sentences above before the demo. They are the only Urdu strings written for this SPEC; every other Urdu string comes from the agreed plan.

---

## 9. API contracts (prefix `/api`, JSON)

- **Base URL:** `http://localhost:8000/api`. Interactive docs are at `http://localhost:8000/docs`.
- **CORS:** allow `http://localhost:5173` only.
- **Error body, always:** `{"error": "<code>", "detail": "<human message>"}`. A custom handler converts FastAPI's 422 into this shape.

| HTTP | `error` codes                                                                | When                                                                                     |
| ---- | ------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------- |
| 400  | `bad_file`                                                                   | no file, too many files, wrong type, empty file, over 5 MB                               |
| 404  | `not_found`                                                                  | unknown `check_id`                                                                     |
| 422  | `validation`                                                                 | invalid body, compare before confirmation, PUT with wrong line ids, speak before compare |
| 501  | `tts_unavailable`                                                            | TTS failed or is not configured (body also has `text`)                                 |
| 429  | `quota_exhausted`                                                            | both Gemini models answered 429 and no saved answer exists (7.4, 7.5)                    |
| 502  | `gemini_busy`, `gemini_setup`, `gemini_bad_json`, `gemini_unreachable` | Gemini errors (7.4)                                                                      |
| 504  | `gemini_timeout`                                                             | Gemini timeout                                                                           |

**File rules:**

- Allowed types are `image/jpeg`, `image/png` and `image/webp`. Both the declared MIME type **and** the file's leading bytes must match.
- Each file must be ≤ 5 MB and non-empty.
- Packs take 1–4 files; the prescription takes exactly 1.

### GET `/api/health` → 200

```json
{ "db": "ok", "gemini_key_set": true, "model": "gemini-3.6-flash", "demo_cache": false }
```

`db` is `"ok"` or `"error"`. The key itself is never returned.

### POST `/api/checks` → 200

```json
{ "check_id": 1 }
```

### POST `/api/checks/{id}/packs` (multipart, field `images`, 1–4 files) → 200

Each call **replaces** the check's existing packs, so a retake starts fresh.

```json
{
  "packs": [
    { "id": 7, "image_index": 0,
      "brand_name": "Panadol", "generic_name": "paracetamol", "strength": "500mg", "dosage_form": "tablet",
      "batch_no": "PX2611", "exp_raw": "EXP 03/2027", "mfg_raw": null, "reg_no": null, "manufacturer": null,
      "has_2d_barcode": true, "legibility": "clear", "confidence": 0.93,
      "alert_status": "NO_ALERT_FOUND", "alert": null,
      "expiry_status": "OK", "exp_date": "2027-03-31" }
  ],
  "image_issue": "none",
  "retake_advice": null,
  "cached": false
}
```

`alert` is `{alert_no, classification, source_url}` for ALERT_MATCH or POSSIBLE_MATCH, and `null` otherwise.
Errors: 400, 404, 502, 504.

### POST `/api/checks/{id}/prescription` (multipart, field `image`, 1 file) → 200

- Lines are saved as a **draft** (`confirmed=false`), and the check status becomes `rx_draft`.
- Re-posting replaces the draft lines. This is not allowed after compare (422).
- If `image_issue ≠ none` (RETAKE, workflow 04), no draft is saved: the response has `lines: []` and the status does not change.

```json
{
  "lines": [
    { "id": 3, "line_no": 1, "drug_text": "Augmentin", "strength": "625mg", "dosage_form": "tab",
      "frequency_raw": "1+0+1", "duration_raw": "5 days", "notes": null,
      "legibility": "partial", "confidence": 0.62, "confirmed": false, "edited": false }
  ],
  "image_issue": "none",
  "cached": false
}
```

Errors: 400, 404, 422, 502, 504.

### PUT `/api/checks/{id}/prescription` → 200

- The request must list **every** line of the check exactly once. An unknown or missing id → 422.
- PUT edits existing lines only; it cannot add or delete them (decision 9).
- Every line is set to `confirmed=true`. `edited=true` if any of the four fields differs from what Gemini read (`raw_json`). The status becomes `rx_confirmed`.
- PUT, and a new `POST /packs`, clear an earlier compare (`overall`, `urdu_summary`, `compare_json`); compare must run again.

```json
{ "lines": [ { "id": 3, "drug_text": "Augmentin", "strength": "625mg", "frequency_raw": "1+0+1", "duration_raw": "5 days" } ] }
```

Response: `{ "lines": [ ...same shape as POST, with confirmed/edited updated ] }`.
Errors: 404, 422.

### POST `/api/checks/{id}/compare` → 200

- Requires status `rx_confirmed` or `compared`; otherwise 422.
- Zero packs is allowed: every line becomes NOT_FOUND_IN_PACKS.
- Saves `overall`, `urdu_summary` and `compare_json`, and the status becomes `compared`.

```json
{
  "results": [
    { "line_id": 3, "pack_id": 7, "status": "MATCHES_READING", "name_score": 0.94,
      "schedule_ur": "صبح ایک، رات ایک، ۵ دن تک", "schedule_en": "Morning: 1, Night: 1, for 5 days" }
  ],
  "extra_packs": [ { "pack_id": 9, "status": "NOT_ON_PRESCRIPTION" } ],
  "overall": "AMBER",
  "urdu_summary": "…",
  "english_summary": "…"
}
```

Errors: 404, 422.

### POST `/api/checks/{id}/speak` → 200 `audio/wav`

On failure:

```json
// 501
{ "error": "tts_unavailable", "detail": "Audio is not available. Showing text only.", "text": "<urdu_summary>" }
```

Errors: 404, 422 (before compare), 501.

### GET `/api/checks/{id}` → 200

```json
{ "check_id": 1, "created_at": "2026-12-05T11:02:00Z", "status": "compared", "overall": "AMBER",
  "model_id": "gemini-3.6-flash", "urdu_summary": "…",
  "lines": [ ... ], "packs": [ ... ], "compare": { ...compare response... } }
```

`compare` is `null` before compare. Errors: 404.

### GET `/api/alerts` → 200

```json
{ "alerts": [ { "id": 1, "alert_no": "59", "alert_date": null, "product_name": "Sandostatin LAR 20mg",
                "generic_name": "octreotide", "manufacturer": null, "classification": "falsified",
                "reason": "…", "source_url": "https://www.dra.gov.pk/category/safety_info/product_recalls",
                "batch_nos": ["380531"] } ] }
```

### POST `/api/alerts` → 200

- The body has the same fields as one alert, without `id`, plus `batch_nos` (at least 1).
- `classification` must be one of the four allowed values, and `source_url` is required.
- Each batch gets a `batch_norm`.

Response: the created alert. Errors: 422.

### P6 stretch only: POST `/api/checks/{id}/ask`

Not built unless the team asks for it (section 12).

---

## 10. Frontend screens (Tailwind only)

- `api.js` wraps `fetch` with the base URL `http://localhost:8000`. All endpoint calls live in this one file.
- `App.jsx` switches pages with `useState`, because no router library is allowed (decision 12).
- Show friendly error banners, including **"Can't reach the backend at localhost:8000. Is it running?"** when fetch fails.
- Keep components small and readable for beginners.

**Flow:**

1. NewCheck → `POST /checks` → `POST /prescription` → ConfirmRx.
2. "Looks right" → `PUT /prescription` → `POST /packs` → `POST /compare` → Results.
3. If no prescription photo is chosen, the app only uploads packs and shows pack cards (the P3 behaviour). There is no overall banner then, because only Python decides overall, and it does so in compare.

**NewCheck**

- Two UploadZones: **Prescription** (1 photo) and **Medicines** (1–4 photos).
- Inputs use `accept="image/*" capture="environment"`.
- Show a glare tip ("Tilt the pack so the light doesn't shine on the batch and expiry.").
- Show a RETAKE banner with `retake_advice` when `image_issue ≠ none`.

**ConfirmRx**

- An editable RxTable with columns drug_text, strength, frequency_raw and duration_raw.
- A cell is **amber** when `confidence < 0.7` or `legibility ≠ clear`.
- A **"Looks right"** button sends the PUT.

**Results**

- Overall banner in red, amber or grey (never green), with the overall sentence.
- One ResultCard per Rx line, plus one card per NOT_ON_PRESCRIPTION pack.
- Each card shows:
  - the StatusBadge
  - the DRAP alert (alert number + source link) for ALERT_MATCH or POSSIBLE_MATCH
  - "This does not mean the medicine is safe." for NO_ALERT_FOUND
  - the expiry status
- When `has_2d_barcode` is true, the card shows the hint **"Also scan in Mehfooz Dawa"** (decision 11).
- The Urdu schedule is shown `dir="rtl"`, with the English line under it.
- AudioButton: plays the WAV. On 501 (or any failure) the button is hidden and a small grey note says "Audio not available" (no red error banner); the Urdu text stays.
- The Disclaimer appears in English and Urdu.
- A **"cached"** badge shows when `cached=true`.

**Alerts**

- A list of the saved DRAP alerts: number, product, classification, batch numbers, and the source link.

---

## 11. Tests that must pass

Rules for every test:

- Run from `backend/` with `pytest -q <files>`.
- No network: Gemini is always mocked.
- The API tests use a temporary SQLite database.
- The expiry tests pass a fixed `today = 2026-12-03`.

| File             | Case                                 | Expected                                                         |
| ---------------- | ------------------------------------ | ---------------------------------------------------------------- |
| test_matcher.py  | `"B.No. 380531"` (alert 59 seeded) | ALERT_MATCH                                                      |
| test_matcher.py  | `"38O531"`                         | POSSIBLE_MATCH                                                   |
| test_matcher.py  | `"999999"`                         | NO_ALERT_FOUND                                                   |
| test_matcher.py  | `null` batch                       | UNREADABLE                                                       |
| test_expiry.py   | `"EXP 03/2027"`                    | 2027-03-31                                                       |
| test_expiry.py   | `"MAR-25"`                         | EXPIRED                                                          |
| test_expiry.py   | `""`                               | UNKNOWN                                                          |
| test_compare.py  | `"0.5 g"` vs `"500mg"`           | same strength                                                    |
| test_compare.py  | `"250mg"` vs `"500 mg"`          | STRENGTH_DIFFERS                                                 |
| test_compare.py  | pack with no matching line           | NOT_ON_PRESCRIPTION                                              |
| test_compare.py  | line with no matching pack           | NOT_FOUND_IN_PACKS                                               |
| test_schedule.py | `"1+0+1"`                          | `"صبح ایک، رات ایک"` + `"Morning: 1, Night: 1"` |
| test_schedule.py | `"BD"`                             | `"دن میں دو بار"`                                    |
| test_api.py      | `GET /api/health`                  | 200                                                              |
| test_api.py      | pack upload with a mocked extractor  | response contains `alert_status`                               |

---

## 12. Roadmap (one phase at a time; stop after each)

| Phase                                           | Scope                                                                                                                                                                                                                                                                                                    | Test                                                                                       | Done when                                                | Status      |
| ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ | -------------------------------------------------------- | ----------- |
| **P0** Plan                               | Read docs, plan, questions                                                                                                                                                                                                                                                                               | none                                                                                       | Plan approved                                            | Done        |
| **P1** Spec + skeleton                    | SPEC.md, folder tree with empty modules, requirements.txt, .env.example, .gitignore, pytest.ini, seed/alerts.json, both prompt files                                                                                                                                                                     | none                                                                                       | The tree exists and SPEC.md matches the agreed plan      | Done        |
| **P2** Backend core                       | config, db, models, schemas, seed loading, matcher, expiry, gemini_client + extract_packs, demo_cache, routers: health, checks (create, packs, get), alerts. Verify model names and SDK signatures; pin deps.                                                                                            | `pytest -q tests/test_matcher.py tests/test_expiry.py tests/test_api.py` (Gemini mocked) | Those tests pass and `/docs` works                     | Done        |
| **P3** Frontend core                      | Vite + Tailwind app, api.js, App, NewCheck (medicines), Results (pack cards), Alerts, UploadZone, ResultCard, StatusBadge, Disclaimer                                                                                                                                                                    | `npm run build`                                                                          | Uploading packs shows cards                              | Done |
| **P4** Prescription + compare             | extract_prescription, POST/PUT prescription, compare.py, schedule_ur.py, /compare, ConfirmRx + RxTable, full Results                                                                                                                                                                                     | `pytest -q tests/test_compare.py tests/test_schedule.py`                                 | The full flow works end to end                           | Done (also run end to end with real Gemini, 4 Dec) |
| **P5** Audio + README                     | tts.py, /speak with 501 fallback, AudioButton. README: Windows 11 setup and run commands, env vars, AI tools used (Claude Code, Gemini model IDs), built before vs at the event, DRAP source links, disclaimer                                                                                           | one `Invoke-WebRequest` to `/speak`                                                    | WAV plays, or 501 with text and the text stays on screen | Done |
| **P6** Stretch (only if the team says so) | `POST /checks/{id}/ask` (text or audio) with function calling: `lookup_alerts(batch_no, brand)` and `check_expiry(exp_raw)`, wired to the existing Python functions. Answers in Urdu (Arabic script) only, cite the alert number, never say "safe". If the output contains Devanagari, retry once. | manual                                                                                     | Urdu answer cites the alert number                       | Not planned |

Working rules:

- Keep the app runnable after every phase.
- Run only the tests named for the current phase.
- Claude never runs `git commit` or `git push`; it prints the commands for the team to run.

---

## 13. Built before the event (Revnix permission) / Built at the event

Revnix gave **written permission** to build before the event (Plan A). Update this table at the end of every phase and copy it into README in P5.

| Item                                                                                   | When                  | Notes                                                                |
| -------------------------------------------------------------------------------------- | --------------------- | -------------------------------------------------------------------- |
| docs/FINAL_PROJECT_REPORT.md, docs/HIGH_LEVEL_ARCHITECTURE.md                          | Before the event      | Design notes                                                         |
| docs/visual_workflows/01–13 + README                                                  | Before the event      | Workflow infographics                                                |
| SPEC.md                                                                                | Before the event (P1) | This file                                                            |
| Folder tree with empty modules, requirements.txt, .env.example, .gitignore, pytest.ini | Before the event (P1) | Skeleton only, no logic                                              |
| backend/seed/alerts.json                                                               | Before the event (P1) | 2 sample DRAP alerts (59, 53); verified and extended in B2           |
| backend/app/prompts/packs.txt, prescription.txt                                        | Before the event (P1) | Agreed prompt text                                                   |
| P2 backend core (config, db, models, schemas, seed, matcher, expiry, Gemini client, extract_packs, demo cache, health/checks/alerts routers, tests) | Before the event (P2) | Pinned deps; Gemini mocked in tests |
| P3 frontend core, P4 prescription + compare (extract_prescription, POST/PUT prescription, compare.py, schedule_ur.py, /compare, ConfirmRx, RxTable, full Results) | Before the event (P3, P4) | Gemini mocked in tests |
| A2 mobile layout, B1 extra rule tests, B2 verified DRAP seed (8 alerts)                 | Before the event (3–4 Dec) | Seed copied from the dra.gov.pk alert pages                          |
| P5: tts.py, /speak (501 fallback), AudioButton, README                                | Before the event (4 Dec) | Gemini mocked in tests                                               |
| Test photos                                                                            |                       | Teammate-written prescriptions with fake names; no real patient data |

AI tools used: **Claude Code** for planning and code, and **Gemini** at runtime. Model IDs: `gemini-3.6-flash` (extraction), `gemini-3.5-flash` (fallback), `gemini-3.8-flash-tts` (speech, P5).


---

## 14. Extensions (4 Dec): explanations, formats, DRAP update workflow

These additions keep every rule above. Gemini still only reads, and Python still decides.

**New columns** (added to an existing database on startup by `db.add_missing_columns`, a forward-only "add nullable column" step; there is still no Alembic):

| Table  | Column        | Type          | Notes |
| ------ | ------------- | ------------- | ----- |
| alerts | verified_on   | Date, null    | the day a person checked the record against `source_url` |
| alerts | source        | String, null  | `seed` \| `import` \| `manual` |
| alerts | updated_at    | DateTime, null | |
| packs  | alert_note    | Text, null    | Python's plain-English reason for `alert_status` |
| packs  | expiry_note   | Text, null    | Python's plain-English reason for `expiry_status` |

**Explanations:** `matcher.check_batch`, `expiry.check_expiry` and `compare` return a reason next to each status, built only from the values compared. These are `reason` on compare results and extra packs, and `alert_note` / `expiry_note` on packs. `AlertRef` also carries `product_name`, `reason` and `alert_date`.

**Batch labels (8.1):** the label in front of a batch is removed with one pattern: `BATCH [NO|NUMBER|#]`, `LOT [NO|NUMBER|#]`, `B.NO`, `B. NO`, `B/N`, `B NO`. A bare leading `B` is kept (alert 62 lists `BCL32`).

**Expiry (8.3):** also accepts `MM/YY` (team decision), full month names, `DD MON YYYY`, `YYYY-MM-DD`, `DD.MM.YYYY` and the prefixes `Use by` / `Exp. Date`. Years outside 2000–2099 are rejected. `27/03` (could be YY/MM) is rejected, not guessed. If the manufacturing date parses and the expiry is not after it, the result is `UNKNOWN` (probably misread).

**Strength (8.4):** both sides as liquid concentrations (`2.5mg/5ml`) are compared numerically in mg/ml. A concentration on one side only is `UNCLEAR`. **Names (8.5):** the salt words `hcl`, `2hcl`, `hydrochloride` and `dihydrochloride` are dropped.

**Schedule (8.9):**
- Code aliases `QD→OD`, `BID→BD`, `TID→TDS`, `QDS→QID`, `QHS→HS`.
- A 4-slot `a+b+c+d` adds `شام` / Evening.
- Durations also accept `x 5d`, `for 2 weeks`, `wk`, `mo`, and `N/7`, `N/52`, `N/12`.
- `notes` (instructions) is user-editable (PUT). It maps through a fixed table: after meals → `کھانے کے بعد`, before meals → `کھانے سے پہلے`, with meals → `کھانے کے ساتھ`, empty stomach → `خالی پیٹ`. Urdu written by the doctor is kept as written. Any text not fully covered is shown in English as "Note as written: …", never translated or dropped.
- Proofread the new Urdu words (`شام` and the four instruction phrases).

**DRAP alerts:**
- `AlertIn.source_url` must be on dra.gov.pk.
- Duplicates of (alert_no, product) return 409 `duplicate`.
- New endpoints:
  - `POST /alerts/import` (upsert, all or nothing)
  - `DELETE /alerts/{id}` (not for seed alerts: 422)
  - `GET /alerts/drap-updates`. It reads DRAP's official recall RSS feed, lists notices whose alert number is not saved, and writes nothing. Offline it returns 502 `drap_unreachable`.
- CLI: `scripts/import_alerts.py FILE [--dry-run]`.
- (Superseded by section 15: batch numbers are now read automatically from the DRAP pages and PDFs, but only *trusted* after a person approves them.)

**TTS fixes (found in the live test):** the `genai.Client` is kept referenced for the whole call (a temporary client was garbage-collected and closed). TTS calls use `api_version="v1beta"`, because `speech_config` is not in v1.


---

## 15. DRAP discovery with human-verified batches (4 Dec)

Goal: find new DRAP alerts automatically, read what they print, and let a person verify the batches before they are used. **Automated discovery is not automatic verification.** No Gemini anywhere in this pipeline.

```
dra.gov.pk ──▶ discover ──▶ extract (HTML + PDF) ──▶ drap_discoveries (pending) ──▶ person: approve / edit / reject / keep pending
                                                                                        │ approve only
                                                                                        ▼
                                                     packs ──▶ matcher.check_batch ◀── alerts (trusted)
```

**Sources (official, read-only):** RSS feed `/category/safety_info/product_recalls/feed/` (feedparser); Recall Alerts `/category/safety_info/product_recalls/recall_alerts/[page/N/]` (full alert content, 10 per page); All Updates `/all-updates/`; Safety Alerts `/category/safety_info/safety_communication/safety_updates/` (no batches: information only); each alert's PDF (pdfplumber). httpx + BeautifulSoup.

**Politeness (`drap_discovery.PoliteFetcher`):** robots.txt read first and obeyed (unavailable robots.txt = fetch nothing); only `https://dra.gov.pk` / `www.dra.gov.pk`, redirects off-site refused; `DRAP_REQUEST_DELAY_S` (1.5 s) between requests; `DRAP_MAX_REQUESTS` (30) per run; 20 s timeout; 8 MB cap; at most 12 PDFs and 3 single alert pages per run (the rest next run); `POST /drap/discover` refused with 429 within `DRAP_MIN_INTERVAL_S` (60 s) of the last run. A failing source is recorded in the run's `errors`; the others still count (`partial`). All sources failing → 502.

**Extraction (`drap_extract.py`, pure):** title → alert number and kind (`recall` / `rapid_alert` / `safety` / `other`); info table → DRAP reference, action date, problem; product table (header with *Product* and *Batch*) → product name, generic (only from brackets or after "contains:"), manufacturer, batches, reason, classification (from the row's remarks, else the page). Batch cells split on spaces, commas, `&`, `and` and line breaks. **Issues** (never silently fixed): Batch/Manufacturer columns swapped in a row (read the other way round, flagged); product not named in the title; reference number ≠ alert number; non-ASCII or U+FFFD character in a batch (kept out of `batch_nos`, shown as unreadable); non-batch text in the batch column; batch of ≤ 3 characters; no batch; no product table. **PDF cross-check:** the Batch column's x-range from its header cell, read down to the "Risk Statement" heading; the page's batches must equal the PDF's, else both differences are issues. `extraction_status`: `complete` (no issues), `needs_review`, `no_batches` (safety), `not_extracted` (page not read yet).

**Tables** (created by `create_all`; `alerts.discovery_id` added by `add_missing_columns`):

| Table | Key columns |
| ----- | ----------- |
| drap_discoveries | `source_url` (unique), alert_no, title, kind, published_on, action_date, drap_ref, classification, pdf_url, found_via (JSON), discovered_at, last_seen_at, content_hash, extraction_status, extracted (JSON: products, issues, problem), pdf_check (JSON), draft (JSON: reviewer edits), review_status (`pending` \| `deferred` \| `approved` \| `rejected` \| `already_saved` \| `not_applicable`), reviewed_at, review_note, approved_payload (JSON), changed_after_review |
| drap_events | at, discovery_id, alert_id, event, detail (JSON). Events: discovered, extracted, pdf_checked, content_changed, url_changed, matches_saved_alert, edited, approved, rejected, kept_pending, alert_added / alert_updated, seed_added / seed_updated, import_added / import_updated, manual_added, deleted |
| drap_runs | started_at, finished_at, status (`ok` \| `partial` \| `failed`), requests_made, summary (JSON counts), errors (JSON) |
| alerts | + `discovery_id` (null), `source` may be `drap_review` |

**Duplicates and changes:** one discovery per page URL (fallback: same alert number for recall/rapid alerts, which records `url_changed`). Unchanged content (same `content_hash`) is skipped; a PDF that could not be fetched is retried next run. Changed content of an approved / already-saved / rejected notice → `pending` + `changed_after_review`; the approved `alerts` rows stay in use until a person re-approves. A pending notice whose every product is already saved (same alert number, same brand word) with exactly the same batch set → `already_saved`.

**Approval rules (`drap_discovery.approve`):** recall / rapid alerts only; `source_checked` must be true; at least one included product; each included product needs a name and ≥ 1 batch, batches ASCII without U+FFFD and not repeated; the alert number must be known. Each product is upserted into `alerts` (same alert number + same name, else same brand word → update, else add) with `source = drap_review`, `verified_on = today`, `source_url` = the DRAP page, `discovery_id`. An approved notice cannot be rejected (409; delete the alert instead). Reject needs a reason; *keep pending* (`deferred`) also undoes a rejection.

**Seed sync change:** `alerts_store.upsert(..., "seed")` no longer overwrites an alert whose `source` is `manual`, `import` or `drap_review` (counted as `kept`). The seed fix: alert 67 Ferris batches are `26G041`, `25M032` (were glued as `26G04125M032`).

**API:** `POST /api/drap/discover?pages=1..5&pdfs=true` → `{run, counts}`; `GET /api/drap/discoveries?status=a,b&kind=…` → `{discoveries, counts, last_run}`; `GET /api/drap/discoveries/{id}` (with `events`); `PUT …/{id}/draft` `{products, note}`; `POST …/{id}/approve` `{products, source_checked, note, alert_no?, alert_date?}`; `POST …/{id}/reject` `{reason}`; `POST …/{id}/defer` `{note}`; `GET /api/drap/runs`; `GET /api/drap/history?alert_id=`. `AlertRef` (on packs) adds `verified_on` and `source`; `AlertOut` adds `discovery_id`.

**Frontend:** `DrapReview.jsx` (Check DRAP now, "also read older alerts", run summary and errors, tabs To review / Approved / Already saved / Rejected / Safety information) and `DiscoveryCard.jsx` (links to page and PDF, PDF check, every issue, editable products, saved-alert comparison, confirmation box, Approve / Save edits / Keep pending / Reject, history). Replaces `DrapUpdates.jsx`.

**Tests:** `tests/test_drap_discovery.py` (45, on real pages and PDFs saved 4 Dec 2026 in `tests/fixtures/drap/`, served through the real `PoliteFetcher`), `frontend/src/components/DrapReview.test.jsx` (8, Vitest + Testing Library, API mocked), live: `scripts/e2e_drap_review.py` (real dra.gov.pk + browser). CLI: `scripts/drap_discover.py [--pages N] [--no-pdfs]`.
