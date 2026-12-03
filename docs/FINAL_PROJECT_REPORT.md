# DawaCheck Rx: Final Project Report

**Event:** Haripur Builders Hack Day (Revnix, powered by MLH), 5 December 2026
**Team:** 3 developers
**Status:** Plan approved. Building happens at the event (see "Rules" at the end).

---

## 1. Project Name

**DawaCheck Rx**

**Tagline:** *"Did I get what my doctor wrote?"*

You take a photo of your prescription and a photo of the medicines you received. DawaCheck Rx tells you if they match, checks for DRAP alerts and expired medicine, and gives you a simple medicine schedule in Urdu.

---

## 2. Problem Statement

### What problem are we solving?

When a patient leaves a doctor's clinic, they carry a handwritten prescription to a pharmacy. The pharmacist reads it and hands over medicines. The patient usually cannot check whether:

- the medicine is the one the doctor wrote,
- the **strength** is correct (for example, 500 mg vs 250 mg),
- the batch has been flagged in a **DRAP alert** (DRAP is the Drug Regulatory Authority of Pakistan),
- the medicine has expired.

Handwritten prescriptions are often hard to read. Pakistani studies and news reports have described large numbers of prescription errors and a lot of illegible handwriting.

### Why is a wrong medicine a problem?

If the patient gets a different medicine or a different strength than the doctor wrote:

- the treatment may not work (dose too low),
- the patient may get side effects (dose too high),
- the patient may take a medicine they were never meant to take.

### What about the government app?

In November 2026, the government launched the **Mehfooz Dawa** app. It scans the 2D barcode on a medicine pack to check whether the pack is genuine. That is useful, but it does **not** check whether the medicine matches *your prescription*. DawaCheck Rx fills that gap. We present it as a **partner** to Mehfooz Dawa, not a competitor.

---

## 3. Our Solution

### How DawaCheck Rx works (in one paragraph)

The user uploads two kinds of photos: one photo of the prescription and photos of the medicine packs. **Gemini** (Google's AI) reads the photos and writes down what it sees, such as medicine names, strengths, batch numbers and expiry dates. The user checks the prescription reading and fixes any mistakes. Then our **Python code** compares the prescription with the packs, checks batch numbers against DRAP alerts, and checks expiry dates. Finally, the app shows clear results and an Urdu schedule, and it can read the schedule out loud.

### The role of Gemini and Python

| | Gemini (AI) | Python (our code) |
|---|---|---|
| **Job** | **Reads** photos and fills in a form | **Decides** every result |
| **Example** | "This box says Panadol, 500 mg, Batch PX2611, EXP 03/2027" | "500 mg matches the prescription. Batch PX2611 is not in any saved DRAP alert. Not expired." |
| **Can it make mistakes?** | Yes, so we ask the user to confirm its reading | It follows fixed rules, so it gives the same answer every time |

**Simple rule to remember:** *Gemini reads. Python decides.*

---

## 4. Main Features

1. **Upload medicine photos:** 1 to 4 photos of medicine packs.
2. **Read handwritten prescriptions:** Gemini reads the doctor's handwriting.
3. **Extract medicine names and strengths:** from both the prescription and the packs.
4. **Compare prescribed vs received medicines:** Python finds matches, strength differences, missing medicines and extra medicines.
5. **Check batch numbers against DRAP alerts:** Python compares each batch number with a list of real DRAP alerts that we saved in our database.
6. **Check expiry dates:** Python reads the expiry date and marks the pack as expired, expiring soon, OK or unknown.
7. **Generate a simple Urdu + English medicine schedule:** Python converts codes like `1+0+1` or `BD` into easy Urdu, with simple English underneath. Examples:
   - `1+0+1` → "صبح ایک، رات ایک" (Morning: 1, Night: 1)
   - `BD` → "دن میں دو بار" (Two times a day)
8. **Speak the Urdu schedule:** if Gemini text-to-speech works for Urdu, the app reads the schedule aloud. If it does not work, the app shows the text only.

---

## 5. How the Project Works (Step by Step)

1. **The user opens the app** in the browser and starts a new check.
2. **The user uploads the prescription photo.**
3. **Gemini reads the prescription** and returns each medicine line: name, strength, how often to take it (like `1+0+1`), and for how many days.
4. **The user confirms the reading.** The app shows a table, and unclear words are highlighted in amber. The user can fix anything that is wrong.
5. **The user uploads photos of the medicine packs.**
6. **Gemini reads each pack:** brand name, generic name, strength, batch number and expiry date. It also notes whether the pack has a 2D barcode.
7. **Python checks each pack:**
   - Is the batch number in a DRAP alert?
   - Is the medicine expired?
8. **Python compares the prescription with the packs.** It pairs each prescription line with a pack and gives it a status, such as "matches", "strength differs", "not found" or "not on prescription".
9. **Python creates the schedule in Urdu and simple English** from a fixed table, without using AI.
10. **The app shows the results:** an overall colour (red, amber or grey), one card per medicine, the Urdu schedule, and a play button for audio.
11. **Every result shows a warning:** "Not medical advice. Confirm every medicine with a pharmacist."

---

## 6. Technology Stack

| Technology | What it is (in simple words) |
|---|---|
| **React** | A JavaScript library for building the screens of our website, such as buttons, upload boxes and result cards. |
| **Vite** | A tool that runs our React app on our laptop while we develop and makes changes appear instantly. |
| **Tailwind CSS** | A quick way to style the website (colours, spacing, layout) by adding short class names, without writing separate CSS files. |
| **Python** | The programming language for our backend and all our checking logic. |
| **FastAPI** | A Python framework for making an API, the "doors" (web addresses) the frontend uses to send photos and get results. It also gives us a free testing page at `/docs`. |
| **SQLite** | A database stored as a single file on our laptop. No database server or setup needed. |
| **SQLAlchemy** | A Python library for working with the database using Python code instead of raw SQL. It also makes it easy to switch to a bigger database later if needed. |
| **Google Gemini API** | Google's AI service. We send it photos, and it sends back the text it read in a fixed format (JSON). We also use a Gemini speech model for Urdu audio. |
| **Git and GitHub** | Git saves the history of our code. GitHub stores our code online so all three of us can work together. Our repo must be public for the hackathon. |

---

## 7. Three-Person Team Responsibilities

### Developer 1: Gemini and prompts (AI work)
- Writes the instructions (prompts) that tell Gemini how to read prescriptions and packs.
- Tests the prompts in Google AI Studio with our sample photos before putting them in code.
- Builds the code that calls Gemini, handles errors and retries, saves the demo cache, and runs text-to-speech.
- **Delivers:** functions that take photos and return clean, checked data.

### Developer 2: Backend, database and checking logic
- Builds the FastAPI server and its endpoints.
- Sets up the SQLite database and loads the DRAP alert list.
- Writes the Python rules for batch matching, expiry checking, prescription comparison and the Urdu schedule.
- Writes the automatic tests (Pytest).
- **Delivers:** a working API that can be tested at `localhost:8000/docs`.

### Developer 3: Frontend, design and demo
- Builds the four screens in React: New Check, Confirm Prescription, Results and Alerts.
- Connects the screens to the backend.
- Writes the README, the demo script and the backup video, and handles the final submission on the MLH page.
- **Delivers:** a clean, easy-to-use website and a ready two-minute demo.

All three work at the same time because we agree on the data format (in `SPEC.md`) before we start.

---

## 8. Important Safety Rules

These rules are **not optional**. Judges will look for them.

1. **Gemini only extracts information. Python does all comparisons.** The AI never decides whether a medicine is right or wrong.
2. **Never say a medicine is "safe".** Our results are red (problem found), amber (needs checking) or grey ("no problems found in what we could read"). There is never a green "safe".
3. **Never guess unreadable information.** If a batch number or word is unclear, we say "unreadable" or "check with pharmacist". We do not guess.
4. **The user must confirm the prescription reading** before any comparison happens.
5. **Every result recommends a pharmacist.** "No alert found" does **not** mean the medicine is safe, and the app says so.
6. **No real patient information in the demo.** We use prescriptions written by teammates with fake names. (Free-tier Gemini data may be used by Google, so we never upload real patient data.)

---

## 9. MVP and Future Improvements

### Must complete during the hackathon (MVP)

| # | Feature |
|---|---|
| 1 | Upload pack photos, Gemini reads them, Python checks DRAP alerts and expiry |
| 2 | Upload a prescription photo, Gemini reads it, the user confirms and edits it |
| 3 | Python compares the prescription with the packs |
| 4 | Results screen with colours, cards, warnings and the disclaimer |
| 5 | Schedule as text in Urdu + simple English (generated by Python) |
| 6 | Demo cache so the demo still works if the internet fails |

### Optional (only if time allows)

| Feature | When |
|---|---|
| Urdu audio (text-to-speech) | Planned for the last milestone; we skip it if it is late or does not work for Urdu |
| Ask a question by Urdu voice (Gemini function calling) | Stretch goal, only if done before 14:15 |

### Future improvements (after the hackathon)
- Adding new DRAP alerts automatically from a web link or PDF
- Reading the 2D barcode directly
- A dashboard
- User accounts
- Putting the app online
- Pashto language
- Video input

---

## 10. Expected Demo (Two Minutes)

| Time | What we show |
|---|---|
| 0:00 to 0:15 | **Hook:** hold up a medicine box. "Can you be sure this is what your doctor wrote?" |
| 0:15 to 0:30 | **Problem:** handwritten prescriptions are hard to read, and DRAP regularly issues alerts on bad batches. |
| 0:30 to 0:40 | **Solution:** "DawaCheck Rx: Gemini reads, Python decides, you get an Urdu schedule." |
| 0:40 to 1:30 | **Live demo:** (1) Upload the prescription, the lines appear, fix one amber word. (2) Upload 3 packs: one matches, one has a **different strength** (red), and one prop box has a batch from a **real DRAP alert** (red, alert number shown). (3) Press play and hear the Urdu schedule. |
| 1:30 to 1:50 | **Why Gemini and safety:** Gemini reads handwriting and foil that normal OCR can't. Python makes every decision. We never say "safe". It works alongside Mehfooz Dawa. |
| 1:50 to 2:00 | **Close:** "Before you take it, DawaCheck it." |

**Backup:** if the internet fails, the demo cache replays saved results (marked "cached"). We also have a backup video and a phone hotspot.

---

## Rules We Follow (MLH)

MLH's default rules say project code must be written **during** the event. So unless Revnix gives us written permission:

- we only **practise** before the event, on a different practice app,
- we start DawaCheck Rx from an **empty public GitHub repo** on 5 December,
- we clearly list the AI tools we used (Claude Code, Gemini) and the materials we prepared before the event (design notes, test photos, DRAP alert list).
