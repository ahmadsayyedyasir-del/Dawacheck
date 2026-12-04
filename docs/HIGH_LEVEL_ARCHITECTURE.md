# DawaCheck Rx: High-Level Architecture and Design

A beginner-friendly guide to how the whole system fits together.

---

## 1. The System in Simple Words

DawaCheck Rx runs on **one laptop**, in three parts:

1. **Frontend (React):** the website the user sees and clicks.
2. **Backend (FastAPI + Python):** the "brain" that receives photos, asks Gemini to read them, runs our checking rules and saves data.
3. **Database (SQLite):** a single file that stores DRAP alerts and the results of each check.

**Gemini** is the only part that runs in the cloud (on the internet). It has **one job: reading photos**. It turns them into neat data. It does **not** decide anything.

> **Golden rule:** Gemini reads. Python decides.

---

## 2. Architecture Diagram

The flow you suggested was close, but it needed one correction. Gemini does not pass data straight to Python logic. Gemini sends its reading **back to the FastAPI backend**, and the backend hands it to our Python logic. Python logic also **reads** DRAP alerts from SQLite. It does not only write results there.

```mermaid
flowchart TD
    U["👤 User<br/>(photos + edits)"]
    R["React Frontend<br/>localhost:5173"]
    F["FastAPI Backend<br/>localhost:8000"]
    G["Gemini API<br/>READS photos only<br/>returns JSON"]
    P["Python Logic<br/>DECIDES everything<br/>• medicine comparison<br/>• batch vs DRAP alerts<br/>• expiry check<br/>• Urdu schedule"]
    D[("SQLite Database<br/>alerts, checks,<br/>packs, rx_lines")]
    T["Gemini TTS<br/>(optional)<br/>Urdu text → audio"]
    O["Results on screen<br/>cards + colours +<br/>Urdu text + 🔊 audio"]

    U -->|uploads photos| R
    R -->|API request| F
    F -->|sends photos| G
    G -->|extracted fields JSON| F
    F -->|extracted fields| P
    P <-->|read alerts / save results| D
    P -->|results + Urdu text| F
    F -.->|Urdu text, optional| T
    T -.->|audio| F
    F -->|JSON response| R
    R --> O
    O --> U
```

**How to read it:** solid arrows are always used. Dotted arrows are optional (audio only works if text-to-speech works for Urdu).

---

## 3. Each Component Explained

| Component | What it does | Who builds it |
|---|---|---|
| **User** | Takes photos, uploads them, checks the prescription reading, reads the results. | – |
| **React Frontend** | Shows four screens: New Check, Confirm Prescription, Results, Alerts. Sends photos to the backend and shows the answers. | Developer 3 |
| **FastAPI Backend** | Receives requests, checks the files (type and size), calls Gemini, calls Python logic, saves to the database and sends results back. | Developer 2 |
| **Gemini API** | Reads the prescription handwriting and the medicine packs. Returns data in a fixed format (JSON) that our code checks. | Developer 1 |
| **Python Logic** | Fixed rules: batch matching, expiry checking, comparing prescription and packs, and making the Urdu schedule. Same input always gives the same output. | Developer 2 |
| **SQLite Database** | One file (`dawacheck.db`). Stores DRAP alerts and every check we run. | Developer 2 |
| **Gemini TTS (optional)** | Turns the Urdu schedule text into speech. If it fails, we just show text. | Developer 1 |
| **Demo Cache** | Saves Gemini's answers for our demo photos, so the demo works without internet. | Developer 1 |

---

## 4. Complete Data Flow (Step by Step)

```mermaid
sequenceDiagram
    actor User
    participant React
    participant FastAPI
    participant Gemini
    participant Python as Python Logic
    participant DB as SQLite

    User->>React: Start new check
    React->>FastAPI: POST /api/checks
    FastAPI->>DB: create check
    FastAPI-->>React: check_id

    User->>React: Upload prescription photo
    React->>FastAPI: POST /api/checks/{id}/prescription
    FastAPI->>Gemini: read handwriting
    Gemini-->>FastAPI: lines (name, strength, 1+0+1, days)
    FastAPI->>DB: save lines (draft)
    FastAPI-->>React: lines to confirm

    User->>React: Fix and confirm lines
    React->>FastAPI: PUT /api/checks/{id}/prescription
    FastAPI->>DB: save confirmed lines

    User->>React: Upload medicine pack photos
    React->>FastAPI: POST /api/checks/{id}/packs
    FastAPI->>Gemini: read packs
    Gemini-->>FastAPI: brand, strength, batch, expiry
    FastAPI->>Python: check batch + expiry
    Python->>DB: look up DRAP alerts
    Python-->>FastAPI: alert status + expiry status
    FastAPI->>DB: save packs
    FastAPI-->>React: pack cards

    React->>FastAPI: POST /api/checks/{id}/compare
    FastAPI->>Python: compare prescription vs packs
    Python-->>FastAPI: statuses + Urdu schedule
    FastAPI->>DB: save results
    FastAPI-->>React: results + overall colour

    User->>React: Press play (optional)
    React->>FastAPI: POST /api/checks/{id}/speak
    FastAPI->>Gemini: Urdu text to speech
    Gemini-->>FastAPI: audio
    FastAPI-->>React: WAV audio (or text if it fails)
```

**In plain words:**

1. Start a check and get a `check_id` (like a ticket number).
2. Upload the prescription. Gemini reads it.
3. The user fixes mistakes and confirms.
4. Upload the packs. Gemini reads them, and Python checks alerts and expiry.
5. Compare. Python matches each prescription line with a pack.
6. See the results. Optionally, listen to the Urdu schedule.

---

## 5. How the Frontend Talks to the Backend (API Endpoints)

The frontend and backend talk using **API endpoints**. Think of them as web addresses the frontend sends messages to. Every message and reply is in **JSON** (a simple text format for data). The backend address is `http://localhost:8000/api`.

| Method | Endpoint | What it does |
|---|---|---|
| GET | `/api/health` | "Is the backend OK?" Checks the database and the Gemini key |
| POST | `/api/checks` | Starts a new check and returns its `check_id` |
| POST | `/api/checks/{id}/prescription` | Sends the prescription photo and gets back the lines Gemini read |
| PUT | `/api/checks/{id}/prescription` | Sends the user's corrected lines |
| POST | `/api/checks/{id}/packs` | Sends 1 to 4 pack photos and gets back pack details with alert and expiry results |
| POST | `/api/checks/{id}/compare` | Runs the comparison and gets back statuses, the overall colour and the Urdu schedule |
| POST | `/api/checks/{id}/speak` | Gets Urdu audio (WAV), or a 501 error with text if TTS fails |
| GET | `/api/checks/{id}` | Gets everything about one check |
| GET / POST | `/api/alerts` | Lists or adds DRAP alerts (the trusted list used for matching) |
| POST | `/api/alerts/import` · DELETE `/api/alerts/{id}` | Imports many alerts from a file · deletes one added in the app |
| POST | `/api/drap/discover` | "Check DRAP now": reads dra.gov.pk and saves new alerts as **pending** |
| GET | `/api/drap/discoveries` · `/{id}` | The alerts found on DRAP, what was read, every doubt, history |
| PUT / POST | `/api/drap/discoveries/{id}/draft` · `/approve` · `/reject` · `/defer` | A person edits, approves (copies batches into alerts), rejects or keeps it pending |
| GET | `/api/drap/runs` · `/api/drap/history` | Past discovery runs · history of every alert change |

**Tip:** while the backend is running, open `http://localhost:8000/docs` to test every endpoint by clicking buttons. FastAPI makes this page automatically.

**Result colours** (decided by Python):

- 🔴 **RED:** DRAP alert match, expired, or strength differs from the prescription
- 🟠 **AMBER:** something needs checking (possible match, unclear text, missing or extra medicine)
- ⚪ **GREY:** "No problems found in what we could read. Confirm with your pharmacist."
- There is **never** a green "safe".

---

## 6. Team Diagram

```mermaid
flowchart LR
    S["📄 SPEC.md<br/>agreed data formats<br/>and API contract"]

    subgraph D1["Developer 1: Gemini & Prompts"]
        A1["prompts for packs<br/>and prescription"]
        A2["gemini_client.py<br/>extract.py"]
        A3["tts.py<br/>demo_cache.py"]
    end

    subgraph D2["Developer 2: Backend & Logic"]
        B1["FastAPI routers"]
        B2["SQLite + SQLAlchemy<br/>models, seed alerts"]
        B3["matcher, expiry,<br/>compare, Urdu schedule"]
        B4["Pytest tests"]
    end

    subgraph D3["Developer 3: Frontend & Demo"]
        C1["4 React screens"]
        C2["api.js connects<br/>to backend"]
        C3["README, demo script,<br/>backup video, submission"]
    end

    S --> D1
    S --> D2
    S --> D3
    A2 -->|functions called by| B1
    C2 -->|calls endpoints of| B1
```

---

## 7. Folder Structure

```
dawacheck/
├── SPEC.md                ← our agreed plan (read by everyone)
├── README.md              ← setup steps, AI tools used, disclaimer
├── .gitignore             ← keeps .env and the database out of GitHub
├── backend/
│   ├── requirements.txt   ← Python packages
│   ├── .env.example       ← sample settings (real .env is never shared)
│   ├── app/
│   │   ├── main.py        ← starts the FastAPI app
│   │   ├── config.py      ← reads settings from .env
│   │   ├── db.py          ← connects to SQLite
│   │   ├── models.py      ← database tables
│   │   ├── schemas.py     ← data formats for Gemini and the API
│   │   ├── routers/       ← API endpoints (health, checks, alerts, drap)
│   │   ├── services/      ← the real work: Gemini calls + Python rules + DRAP discovery
│   │   └── prompts/       ← text instructions for Gemini
│   ├── seed/alerts.json   ← DRAP alerts loaded on first start
│   ├── data/              ← dawacheck.db + cache/ (not on GitHub)
│   └── tests/             ← Pytest tests
└── frontend/
    └── src/
        ├── api.js         ← all calls to the backend in one place
        ├── pages/         ← NewCheck, ConfirmRx, Results, Alerts
        └── components/    ← reusable parts (cards, badges, upload box)
```

**Important folders:**

- **`backend/app/routers/`** holds the "doors" (endpoints). They receive requests and call services.
- **`backend/app/services/`** holds the main work. `extract.py` calls Gemini. `matcher.py`, `expiry.py`, `compare.py` and `schedule_ur.py` are our Python rules.
- **`backend/app/prompts/`** holds Gemini instructions as plain text files, so they're easy to edit.
- **`backend/data/`** holds the database file and the demo cache. It is never uploaded to GitHub.
- **`frontend/src/pages/`** holds one file per screen.

---

## 8. Main Database Tables

```mermaid
erDiagram
    alerts ||--o{ alert_batches : "has"
    checks ||--o{ packs : "has"
    checks ||--o{ rx_lines : "has"

    alerts {
        int id
        string alert_no
        string product_name
        string classification
        string source_url
    }
    alert_batches {
        int id
        int alert_id
        string batch_no
        string batch_norm
    }
    checks {
        int id
        datetime created_at
        string overall
        text urdu_summary
    }
    packs {
        int id
        int check_id
        string brand_name
        string strength
        string batch_no
        string exp_raw
        string alert_status
        string expiry_status
    }
    rx_lines {
        int id
        int check_id
        string drug_text
        string strength
        string frequency_raw
        bool confirmed
    }
```

| Table | What it stores |
|---|---|
| **alerts** | Each DRAP alert: alert number, medicine name, type (falsified, substandard, unregistered, recall), reason, DRAP link |
| **alert_batches** | The batch numbers listed in each alert. One alert can list many batches. `batch_norm` is a cleaned-up version used for matching. |
| **drap_discoveries** | Alerts found automatically on dra.gov.pk: what was read from the page and PDF, the doubts, and the review status. **Not used for matching** until a person approves; approval copies them into `alerts`. |
| **drap_events** | History: found, changed on DRAP, edited, approved, rejected, imported, seed updates |
| **drap_runs** | Each "Check DRAP now": requests made, what was found, errors |
| **checks** | One row per user check (one prescription and its packs): time, overall colour, Urdu schedule |
| **packs** | Each medicine pack Gemini read, plus Python's alert and expiry results |
| **rx_lines** | Each prescription line Gemini read, and whether the user confirmed or edited it |

---

## 9. Handling Errors, Internet Failure and the Demo Cache

```mermaid
flowchart TD
    A["Backend calls Gemini"] --> B{"Did it work?"}
    B -->|Yes| C["Check JSON format"]
    C -->|Valid| OK["Use the data ✅<br/>+ save to demo cache"]
    C -->|Invalid| R1["Retry once with<br/>the error message"]
    B -->|429 Too many requests| W["Wait 1s, 2s, 4s"] --> FB["Switch to<br/>fallback model"]
    B -->|403 Free tier not available| E1["Show clear setup message"]
    B -->|No reply in 25 s| E2["Show 'Try again'"]
    B -->|No internet| DC{"DEMO_CACHE=1?"}
    DC -->|Yes| CA["Replay saved answer<br/>shown with 'cached' badge"]
    DC -->|No| E3["Show error message"]
```

| Problem | What the system does |
|---|---|
| **Wrong file** (not an image, or too big) | The backend refuses it with a clear message (400 error) |
| **Blurry or glare photo** | Gemini reports the image problem, and the app asks for a retake. No guessing. |
| **Gemini busy (429)** | Waits a little, tries again, then switches to a backup model |
| **Free tier not working (403)** | Shows a setup message. Fix: use a key from another Google project. |
| **Gemini reply in wrong format** | Tries once more and tells Gemini what was wrong |
| **Too slow (over 25 seconds)** | Shows "Try again" |
| **Text-to-speech fails** | Returns text only (501), and the screen still shows the Urdu schedule |
| **Internet fails during demo** | Turn on `DEMO_CACHE=1`, and the saved answers for our demo photos replay. The screen shows a "cached" badge so we stay honest. |

**What is the demo cache?** Every time Gemini successfully reads a photo, we save its answer in a file, named after a fingerprint of the photo. In demo mode, the same photo returns the saved answer without the internet.

**Extra backups:** a phone hotspot, Gemini keys from two Google projects, a backup video, and printed screenshots.

---

## 10. How Everyone's Work Connects (Integration)

1. **Before coding starts (10:30 on event day):** everyone reads `SPEC.md`. It fixes the data formats and endpoints, so nobody has to wait for anybody.
2. **Working separately (10:45 to 12:15):**
   - Developer 1 makes the Gemini functions return checked data.
   - Developer 2 builds the endpoints using a **fake Gemini function** (a "mock") that returns sample data.
   - Developer 3 builds the screens using **sample JSON**.
3. **Joining up (12:15 to 12:45):**
   - Developer 2 swaps the fake Gemini function for Developer 1's real one.
   - Developer 3 points `api.js` at the real backend.
   - We test one full run: upload packs and see the result cards.
4. **Repeat for each milestone:** prescription reading and comparison (P2), then Urdu audio (P3).
5. **Rules while integrating:**
   - Commit to Git after every working step.
   - Only one person changes a shared file at a time.
   - If something breaks, go back to the last working commit.
6. **Feature freeze at 14:35:** after that, only testing, the README, the backup video and the submission.


---

## DRAP discovery and human review (added 4 Dec)

```mermaid
flowchart LR
    W["dra.gov.pk<br/>RSS feed · Recall Alerts · All Updates<br/>Safety Alerts · alert PDFs"] -->|polite: robots.txt,<br/>1.5 s apart, ≤ 30 per run| D["Discover + extract<br/>(Python, no AI)<br/>cross-check page vs PDF"]
    D --> P[("drap_discoveries<br/>PENDING")]
    P --> R{"Person reviews<br/>(Alerts page)"}
    R -->|approve| A[("alerts<br/>TRUSTED")]
    R -->|edit / keep pending| P
    R -->|reject| X["not used"]
    A --> M["matcher.check_batch<br/>for every pack photo"]
```

Reading DRAP is automatic; trusting it is not. Only approved batch numbers reach the matcher. Details: SPEC.md section 15.
