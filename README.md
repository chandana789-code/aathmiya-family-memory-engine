# AATHMIYA (ఆత్మీయ) — Cross-Witness Family Memory Intelligence Engine

> *One family's memories. Many perspectives. A history grounded in evidence...*
>
> **Live App:** [https://aathmiya-family-memory-engine.onrender.com](https://aathmiya-family-memory-engine.onrender.com) · **Zero-Login Elder Call Demo:** [/call/E001](https://aathmiya-family-memory-engine.onrender.com/call/E001) *(Render Free tier — first load may take ~30–50s to wake up)*

[![Live App](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?style=flat-square)](https://aathmiya-family-memory-engine.onrender.com)
[![Elder Call](https://img.shields.io/badge/Zero--Login%20Call-%2Fcall%2FE001-0369A1?style=flat-square)](https://aathmiya-family-memory-engine.onrender.com/call/E001)
[![Sarvam AI](https://img.shields.io/badge/Sarvam%20AI-9%20Live%20Models%2FEndpoints-0A174A?style=flat-square)](#6-sarvam-ai-integration)
[![Indian Theme](https://img.shields.io/badge/Heritage-Sovereign%20Indian%20AI-FF671F?style=flat-square)](#7-ui--accessibility)
[![Benchmark](https://img.shields.io/badge/Deterministic%20Eval-100%25%20%7C%2023%20Checks-046A38?style=flat-square)](#4-reproducible-evaluation)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square)](#3-system-architecture)
[![Languages](https://img.shields.io/badge/Indian%20Languages-10%20Supported-166534?style=flat-square)](#5-10-supported-indian-languages)
[![Deploy](https://img.shields.io/badge/Deploy-Render%20%7C%20Docker-46E3B7?style=flat-square)](#8-one-click-live-deployment-render--docker)

**AATHMIYA** is a multilingual, evidence-grounded **cross-witness oral-history reconstruction engine** powered by **Sarvam AI**. Rather than summarizing a single voice note or flattening disagreements into one hallucinated paragraph, AATHMIYA treats family memory like a careful investigator: it extracts atomic claims from multiple relatives' Telugu, English, and code-mixed testimonies, converts relative life-stage anchors into mathematical intervals, preserves minority dissent, detects missing causal gaps, and speaks the **Next-Best-Question** aloud in Telugu to close the loop.

### 60-Second Judge Walkthrough

1. **Open `E001` (default landing view):** See conflicting witness memories (`1985` vs `1987`) computed via **Temporal Anchor Algebra** (`Class 4 + b=1977 ⇒ [1986, 1987]`) with **0% silent overwrite**.
2. **Click `Prism` on any claim:** Run **Sarvam Prism** (`/v2/systemone`) to classify firsthand memory vs. hearsay, evidence class, and follow-up need.
3. **Click `Scan Doc` → Sample 1987 School Certificate:** Watch **Document AI** triangulate paper proof against oral memories and lift the **Evidence Score** live.
4. **Search `"flood crop loss"` in `Ask Archive`:** Query **Token Factory Embeddings (`embeddinggemma-2`)** for exact cited quotes (no hallucinated summaries).
5. **Click `📞 Call Elder` (or open [`/call/E001`](https://aathmiya-family-memory-engine.onrender.com/call/E001)):** Tap green **Answer**, listen to **Bulbul** speak Telugu, reply by voice (`Dictate/Saaras → sarvam-105b-conversations`), and watch the dossier update automatically.
6. **Click `📊 Metrics`:** Inspect the reproducible evaluation suite (**100%** across 23 deterministic checks).

---

## 1. Formal Problem Statement

Given a set of multilingual oral-history recordings $R = \{r_1, r_2, \dots, r_k\}$ from independent family witnesses $W = \{w_1, \dots, w_m\}$ with optional birth years $b(w)$ describing a shared family event $E$, we seek to construct an **auditable event dossier** $D(E)$ that:

1. Extracts atomic claims `c = (slot, value, span, audio_ts, status)` without erasing original-language provenance.
2. Normalizes cross-lingual place aliases (`బెజవాడ` ↔ `Vijayawada`) and preserves culturally specific kinship distinctions (`Ammamma` ≠ `Nanamma`, `Pedananna` ≠ `Babai` ≠ `Mamayya`).
3. Maps both explicit years and relative life-stage anchors (*"Class 4"*, *"after the 1986 Godavari floods"*) into intervals $I_i = [l_i, u_i] \subset \mathbb{Z}$.
4. Explicitly separates **corroboration**, **disagreement**, **inference**, and **missing evidence** — enforcing a **0% silent-overwrite invariant**.
5. Generates a ranked follow-up question `q*` targeting the highest-uncertainty slot and routes it to the most knowledgeable witness `w*` in spoken Telugu.

---

## 2. Why AATHMIYA Is Distinct

| Existing Systems | Already Solved | AATHMIYA's Distinct Gap |
|---|---|---|
| **HereAfter AI / Tellora** | Solo voice interviews, Q&A chatbots, audio-linked memoirs | **Multi-witness synthesis** across independent relatives around one shared event |
| **Heardloom** | Multilingual archives, timelines, side-by-side conflicting dates | **Computes over conflicts** via **Temporal Anchor Algebra** (`Class 4 + b=1977 ⇒ [1986, 1987]`) |
| **ETH Virtual Biographer / 2026 KG** | Adaptive interviewing, confidence-weighted knowledge graphs | **Closed-loop Next-Best-Question** routed to the specific relative + spoken Telugu TTS (**Bulbul**) + attributed RBAC audit trail + reproducible eval suite |

---

## 3. System Architecture

```mermaid
flowchart LR
    A["Family Interviews\n(10 Indian Languages / Code-Mix)"] --> B["Saaras v4 & Dictate v1\n(Speech-to-Text)"]
    P["Scanned Certificates\n(PDF / Photo)"] --> DOC["Document AI\n(doc-ai:v1/parse)"]
    B --> C["Mayura v1 / Translate\n(English Gloss)"]
    B --> D["Sarvam-105B\nStructured Claim Extraction"]
    C --> D
    DOC --> D
    D --> E["Temporal Anchor Algebra\n& Telugu Kinship Lexicon"]
    D --> PR["Sarvam Prism\n(Firsthand vs. Hearsay)"]
    E --> F["Cross-Witness Reconciler\n(Epistemic Status Machine)"]
    PR --> F
    F --> G["Auditable Event Dossier\n(Evidence Score · Timeline · Gaps)"]
    F --> EMB["Token Factory Embeddings\n(embeddinggemma-2 Search)"]
    F --> H["Next-Best-Question Engine\n(Info-Gain Ranked)"]
    H --> I["Zero-Login Elder Call (/call/E001)\n105B-Conversations + Bulbul TTS"]
    I -->|"Closed-loop reply"| A
```

### Temporal Anchor Algebra (Marzullo-Style Interval Sweep)
- **Explicit year $y$:** $[y, y]$ (or $[y-1, y+1]$ with approximation cue like `సుమారు` / *"around"*).
- **School grade anchor $g$** with speaker birth year $b(w)$: $[b(w) + g + 5,\; b(w) + g + 6]$.
- **Historical event anchor $h$** (e.g., 1986 Godavari Floods): `after` ⇒ $[h, h+1]$, `before` ⇒ $[h-1, h]$, `during` ⇒ $[h, h]$.
- **Reconciliation:** If $\max_i l_i \le \min_i u_i$, all intervals corroborate. Otherwise, we sweep $y \in [\min l_i, \max u_i]$ to identify the maximum-support consensus window while marking the slot **`disputed`** and explicitly citing every outlier witness.

---

## 4. Reproducible Evaluation

Run the zero-credit deterministic benchmark anytime via terminal or click **`📊 Metrics`** in the live UI (`GET /api/metrics`):

```bash
python backend/evaluate.py
```

| Metric | Result | Details |
|---|---|---|
| **Temporal Anchor Accuracy** | **100.0% (8/8)** | Explicit years, Telugu `1985లో` suffixes, Class 4, Godavari floods, Diviseema cyclone |
| **Historical Place-Alias Accuracy** | **100.0% (6/6)** | `బెజవాడ → Vijayawada`, `బందరు → Machilipatnam`, `రాజమహేంద్రవరం → Rajahmundry` |
| **Telugu Kinship & Cultural Recall** | **100.0% (9/9)** | `పెద్ద మామయ్య`, `సుబ్బులు → Subbarao garu`, `అమ్మమ్మ`, `సంక్రాంతి`, `కనకదుర్గ`, `నానమ్మ`, `బాబాయి` |
| **Silent Overwrite Rate** | **0.0%** | Minority `1985` testimony retained alongside `1987` overlap consensus |
| **Closed-Loop Evidence Score Lift** | **52 → 61** | Missing gaps drop **3 → 2** when Amma's follow-up reply is ingested |

> **Error Analysis Finding:** Our benchmark caught that Python's standard `\b` regex word boundary **fails on Telugu agglutinative year suffixes** (e.g., `1985లో`), because Unicode Telugu script characters count as `\w`. Switching to ASCII digit lookarounds `(?<!\d)(19[2-9]\d|20[0-2]\d)(?!\d)` raised Temporal Anchor Accuracy from **75.0% → 100.0%**.

---

## 5. 10 Supported Indian Languages

Implemented in [`backend/languages.py`](backend/languages.py) and selectable live from the top language switcher bar — updating native event titles, regional kinship terms, **Saaras v4 STT**, **Sarvam Translate / Mayura**, and **Bulbul TTS** across all 10 languages:

| Language | Script | BCP-47 Code | Sample Kinship Terms Preserved |
|---|---|---|---|
| Telugu | తెలుగు | `te-IN` | అమ్మమ్మ (Ammamma), పెద్ద మామయ్య (Pedda Mamayya), బాబాయి (Babai) |
| Hindi | हिन्दी | `hi-IN` | नानी (Nani), बड़े मामाजी (Bade Mamaji), चाचाजी (Chachaji) |
| Tamil | தமிழ் | `ta-IN` | பாட்டி (Paatti), பெரிய மாமா (Periya Mama), சித்தப்பா (Chithappa) |
| Kannada | ಕನ್ನಡ | `kn-IN` | ಅಜ್ಜಿ (Ajji), ದೊಡ್ಡ ಮಾವ (Dodda Maava), ಚಿಕ್ಕಪ್ಪ (Chikkappa) |
| Malayalam | മലയാളം | `ml-IN` | അമ്മൂമ്മ (Ammoomma), വലിയ അമ്മാവൻ (Valiya Ammaavan), ചിറ്റപ്പൻ (Chittappan) |
| Marathi | मराठी | `mr-IN` | आजी (Aaji), मोठे मामा (Mothe Mama), काका (Kaka) |
| Bengali | বাংলা | `bn-IN` | দিদিমা (Didima), বড় মামা (Boro Mama), কাকা (Kaka) |
| Gujarati | ગુજરાતી | `gu-IN` | નાની (Nani), મોટા મામા (Mota Mama), કાકા (Kaka) |
| Punjabi | ਪੰਜਾਬੀ | `pa-IN` | ਨਾਨੀ (Nani), ਵੱਡੇ ਮਾਮਾ ਜੀ (Vadde Mamaji), ਚਾਚਾ ਜੀ (Chachaji) |
| Odia | ଓଡ଼ିଆ | `od-IN` | ଆଈ (Aai), ବଡ଼ ମାମୁଁ (Bada Mamu), ଦାଦା (Dada) |

---

## 6. Sarvam AI Integration

Implemented in [`backend/sarvam_service.py`](backend/sarvam_service.py) with server-side authentication (`SARVAM_API_KEY` via `.env`, never exposed to client JS).

### Active API Integrations (Live-Verified)

| Product | Model ID | Endpoint | Role in AATHMIYA |
|---|---|---|---|
| **Saaras** (Speech-to-Text) | `saaras:v4` | `sarvamai` SDK + `POST /speech-to-text` | Telugu, English, & code-mixed STT (`codemix`, `transcribe`, `translate`, `translit`) |
| **Sarvam 105B** (Token Factory) | `sarvam-105b` | `POST /v2/chat/completions` | Structured JSON claim extraction & empathetic follow-up questions |
| **Sarvam 105B Conversations** (Voice Agent) | `sarvam-105b-conversations` | `POST /v2/chat/completions` | Calm bidirectional grandparent interviewer (`Dictate/Saaras → 105B-Conversations → Bulbul`) across 10 languages & **AATHMIYA Call** |
| **Mayura / Sarvam Translate** | `mayura:v1` / `sarvam-translate:v1` | `POST /translate` | Conversational & formal Indian-language ↔ English translation |
| **Bulbul** (Text-to-Speech) | `bulbul:v4-flash` *(fallback: `bulbul:v3`)* | `POST /text-to-speech` | Low-latency spoken voice synthesis for follow-up questions, calls & keepsakes |
| **Document AI** (Sarvam Vision) | `doc-ai:v1/parse` | `POST /doc-ai/v1/job/parse` | Parses scanned certificates, ration cards & admission registers to triangulate physical proof against oral memories |
| **Sarvam Prism** (Decisions API) | `sarvam-prism` | `POST /v2/systemone` | Calibrated System-1 probability audit classifying firsthand vs hearsay, evidence class & follow-up need |
| **Dictate** (Smart Voice Dictation) | `dictate-v1` *(fallback: `saaras:v4`)* | `POST /v2/dictate` | Keyterm-aware elder voice dictation (cleanly spells Telugu kinship names & places, strips fillers) |
| **Token Factory Embeddings** (Archive Search) | `embeddinggemma-2` | `POST https://api.sarvam.ai/v2/embeddings` | Semantic cross-event search across witness quotes & certificates (768-dim cosine similarity, zero hallucination — exact cited quotes) |

### Workflows & Optional Telephony Integrations

| Feature | Implementation | Notes |
|---|---|---|
| **AATHMIYA Call** *(Zero-Login Link)* | `GET /call/{event_id}` · `POST /api/call-turn` | Mobile-first one-tap call link shareable via WhatsApp — elders never need to log in; spoken answers auto-update the dossier & Evidence Score live |
| **Voice Agents (Samvaad Outbounds)** | `POST apps.sarvam.ai/api/outbounds/...` · `POST /api/samvaad/webhook` | Optional backend integration for real SIM outbound phone calls & auto-ingesting transcripts once `SAMVAAD_*` env vars are configured |
| **Content Studio** *(Heritage Keepsake)* | `POST /api/content-studio/generate` | Script → voiceover workflow built on `sarvam-105b` + `/translate` + `bulbul:v4-flash` (with `dashboard.sarvam.ai` handoff) |
| **Cowork** *(Family Research Board)* | `POST /api/cowork/generate-plan` | Converts gaps, disputes & aliases into assignable family tasks plus an exportable `indus.sarvam.ai` Agent Builder brief |

*Hybrid Demo Mode:* If `SARVAM_API_KEY` is omitted, AATHMIYA runs cleanly using local deterministic extraction, built-in Telugu question templates, and browser speech synthesis.

---

## 7. UI & Accessibility

- **Zero-Login Elder Call Link (`/call/{event_id}`):** Try it live at [`/call/E001`](https://aathmiya-family-memory-engine.onrender.com/call/E001) — send relatives a WhatsApp link with a giant green **Answer** button, spoken **Bulbul** question, pulsing mic halo, recording consent notice, and live **Evidence Score** updates (no account or typing required).
- **Sovereign Indian Theme (Tiranga × Ashoka Chakra):** Full-screen welcome & auth gate featuring an animated tricolor ribbon, precision 24-spoke rotating Ashoka Chakra SVG, floating tricolor light motes, and frosted-glass auth card (`prefers-reduced-motion` compliant).
- **Family Sentiment & Sarvam Co-Brand Emblems:** Custom inline SVG family-roots/diya emblem representing multi-generational warmth alongside a *"Powered by Sarvam AI"* mark.
- **Role-Based Family Archive:** Sign Up / Login (`hashlib.scrypt` + revocable SQLite sessions), editable member profiles with `birth_year` calibration, per-member **AI Processing Consent toggle**, attributed **Audit Log**, and **Family Archivist (Admin) Console**.

---

## 8. One-Click Live Deployment (Render / Docker)

The repository ships with [`Dockerfile`](Dockerfile) and [`render.yaml`](render.yaml) ready for free cloud hosting:

1. Go to [render.com](https://render.com) → sign in with GitHub → **New + → Blueprint** (select this repo).
2. Set the secret environment variable `SARVAM_API_KEY` (never commit `.env` to GitHub).
3. Click **Deploy** — health checks run automatically at `/api/health`.

---

## 9. Quick Start

```bash
git clone https://github.com/chandana789-code/aathmiya-family-memory-engine.git
cd aathmiya-family-memory-engine
```

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
copy .env.example .env
# Optional: paste your real SARVAM_API_KEY into .env
.\venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --port 8000
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn main:app --app-dir backend --reload --port 8000
```

Open **`http://127.0.0.1:8000`** (Swagger docs at **`http://127.0.0.1:8000/docs`**).

### Pre-Seeded Demo Accounts *(1-Click Inside Sign In)*
| Role | Email | Password |
|---|---|---|
| **Admin (Family Archivist)** | `admin@aathmiya.demo` | `archivist123` |
| **Member (Witness — Amma)** | `padma@aathmiya.demo` | `family123` |

---

## 10. Limitations & Ethical Considerations

- **Synthetic Demo Corpus:** [`sample_data/seed_family.json`](sample_data/seed_family.json) contains clearly labelled synthetic Telugu family testimonies so no private family audio is processed without consent.
- **Evaluation Scale:** The deterministic benchmark (`n = 23` structured assertions) validates core algorithms; larger human-annotated oral-history corpora and inter-annotator agreement studies (Cohen's κ) are planned next.
- **Temporal Priors:** School-grade conversion assumes typical Indian entry age ($g+5$ to $g+6$); skipped/repeated grades or differing state boards introduce ±1 year variance, which should be confirmed with school transfer certificates.
- **Consent & Safety:** Each profile stores an explicit AI processing consent flag; no voice cloning or impersonation of deceased relatives is implemented.

---

## 11. Project Structure

```text
AATHMIYA/
├── backend/
│   ├── main.py                 # FastAPI app, RBAC routes, /api/metrics & UI serving
│   ├── auth.py                 # Salted scrypt auth, sessions & RBAC guards
│   ├── database.py             # SQLite persistence, users & attributed audit log
│   ├── models.py               # Pydantic schemas & epistemic status enums
│   ├── sarvam_service.py       # Sarvam AI client (Saaras, 105B, Conversations, Translate, Bulbul, Doc AI, Prism, Dictate, Embeddings, optional Samvaad)
│   ├── kinship_lexicon.py      # Telugu kinship, place-alias & cultural lexicon
│   ├── temporal_resolver.py    # Temporal Anchor Algebra (ASCII digit boundary safe)
│   ├── claim_extractor.py      # Sarvam-105B JSON extractor + local fallback
│   ├── event_reconciler.py     # Cross-witness comparison & Evidence Score
│   ├── question_generator.py   # Info-gain NBQ generator (Telugu + English)
│   ├── evaluate.py             # Reproducible AI-scientist evaluation suite
│   ├── languages.py            # 10 Indian languages & regional kinship packs
│   └── requirements.txt
├── frontend/
│   ├── index.html              # Tiranga Welcome Gate, 10-Lang Bar, Dossier, Call Modal & Admin UI
│   └── call.html               # Zero-login mobile-first elder phone-call experience (/call/{event_id})
├── sample_data/
│   └── seed_family.json        # Synthetic 3-witness Telugu family scenario
├── Dockerfile                  # Production container (respects $PORT)
├── render.yaml                 # One-click Render Blueprint deployment
├── .env.example
├── .gitignore
└── README.md
```

---

## License

Built for the **Sarvam AI Year-End Hackathon (Dec 25–30, 2026)**. See repository owner for licensing inquiries.
