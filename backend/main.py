"""AATHMIYA — FastAPI Backend Server.

Multilingual, evidence-grounded cross-witness family-history reconstruction
engine powered by Sarvam AI (Saaras v4, Sarvam-105B, Mayura/Translate, Bulbul v4 Flash).
"""
from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from auth import (
    _extract_bearer,
    generate_token,
    get_optional_user,
    hash_password,
    public_user,
    require_admin,
    require_user,
    verify_password,
)
from claim_extractor import extract_claims
from database import (
    clear_all_data,
    count_users,
    create_session,
    create_user,
    delete_cowork_task,
    delete_document_and_claims,
    delete_keepsake,
    delete_session,
    get_audit_log,
    get_event,
    get_family,
    get_family_by_invite_code,
    get_speaker,
    get_user_by_email,
    get_user_by_id,
    get_user_stats,
    init_db,
    insert_claims,
    insert_document,
    insert_interview,
    insert_keepsake,
    list_claims,
    list_cowork_tasks,
    list_documents,
    list_entity_links,
    list_events,
    list_interviews,
    list_keepsakes,
    list_speakers,
    list_users,
    log_audit,
    mark_question_answered,
    reset_family_data,
    update_cowork_task,
    update_entity_link_status,
    update_user_profile,
    update_user_role,
    upsert_cowork_task,
    upsert_entity_link,
    upsert_event,
    upsert_family,
    upsert_speaker,
    verify_claim,
)
from event_reconciler import EVENT_ID, EVENT_TITLE, EVENT_TITLE_TE, reconcile_event
from evaluate import run_evaluation
from kinship_lexicon import extract_entity_mentions
from languages import SUPPORTED_LANGUAGES, get_language
from models import (
    CreateEventRequest,
    InterviewCreate,
    LoginRequest,
    ProfileUpdateRequest,
    QuickAnswerRequest,
    RegisterRequest,
    ReviewEntityLinkRequest,
    RoleUpdateRequest,
    TTSRequest,
    TranslateRequest,
    VerifyClaimRequest,
)
from sarvam_service import sarvam_service

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")

FRONTEND_DIR = ROOT_DIR / "frontend"
SAMPLE_DATA_PATH = ROOT_DIR / "sample_data" / "seed_family.json"
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(
    title="AATHMIYA API",
    description="Cross-witness multilingual family memory intelligence engine powered by Sarvam AI.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _actor(user: Optional[Dict[str, Any]]) -> tuple[str, str]:
    if user:
        return user["display_name"], user.get("role", "member")
    return "Guest Demo", "guest"


def _ingest_interview_pipeline(
    interview_id: str,
    speaker_id: str,
    title: str,
    transcript: str,
    language: str = "te-IN",
    translation_en: str | None = None,
    source_audio: str | None = None,
    segments: List[Dict[str, Any]] | None = None,
    actor_name: str = "System",
    actor_role: str = "system",
    event_id: str = EVENT_ID,
) -> Dict[str, Any]:
    speaker = get_speaker(speaker_id)
    if not speaker:
        raise HTTPException(status_code=404, detail=f"Unknown speaker_id: {speaker_id}")

    ev = get_event(event_id)
    ev_title = ev["title"] if ev else EVENT_TITLE

    insert_interview({
        "interview_id": interview_id,
        "speaker_id": speaker_id,
        "title": title,
        "language": language,
        "transcript": transcript,
        "translation_en": translation_en,
        "source_audio": source_audio,
        "segments": segments or [],
    })

    # Extract structured atomic claims (Sarvam-105B or local fallback)
    extraction = extract_claims(
        transcript=transcript,
        speaker=speaker,
        interview_id=interview_id,
        source_audio=source_audio,
        language=language,
        translation_en=translation_en,
        segments=segments,
        event_id=event_id,
        event_title=ev_title,
    )
    insert_claims(extraction["claims"])

    # Discover Telugu kinship terms, place aliases, and cultural anchors
    combined_text = f"{transcript}\n{translation_en or ''}"
    mentions = extract_entity_mentions(combined_text, speaker["display_name"])
    for m in mentions:
        upsert_entity_link({
            "link_id": f"EL-{uuid.uuid4().hex[:6].upper()}",
            "canonical_name": m["canonical_name"],
            "canonical_type": m["canonical_type"],
            "surface_form": m["surface_form"],
            "transliteration": m["transliteration"],
            "english_meaning": m["english_meaning"],
            "cultural_note": m["cultural_note"],
            "source_speakers": [m["source_speaker"]],
            "confidence": m["confidence"],
            "status": "confirmed" if m["canonical_type"] == "place" and m["confidence"] >= 0.9 else "proposed",
        })

    log_audit(
        "INGEST_INTERVIEW",
        interview_id,
        f"[{event_id}] {speaker['display_name']}: extracted {len(extraction['claims'])} claim(s) via {extraction['extractor']}.",
        actor_name=actor_name,
        actor_role=actor_role,
    )
    dossier = reconcile_event(event_id)
    return {
        "interview_id": interview_id,
        "event_id": event_id,
        "extractor": extraction["extractor"],
        "claims_extracted": len(extraction["claims"]),
        "entities_detected": len(mentions),
        "dossier": dossier,
    }


def seed_database_if_empty(force: bool = False) -> bool:
    if not force and list_speakers():
        return False
    if force:
        clear_all_data()
    if not SAMPLE_DATA_PATH.exists():
        return False
    data = json.loads(SAMPLE_DATA_PATH.read_text(encoding="utf-8"))
    _ensure_demo_family_and_event()
    for spk in data.get("speakers", []):
        upsert_speaker(spk)
    for iv in data.get("interviews", []):
        _ingest_interview_pipeline(
            interview_id=iv["interview_id"],
            speaker_id=iv["speaker_id"],
            title=iv["title"],
            transcript=iv["transcript"],
            language=iv.get("language", "te-IN"),
            translation_en=iv.get("translation_en"),
            source_audio=iv.get("source_audio"),
            segments=iv.get("segments", []),
        )
    log_audit("SEED_DEMO", EVENT_ID, "Loaded 3 Telugu witness interviews for live AATHMIYA demo.")
    return True


def seed_demo_users_if_empty() -> None:
    if count_users() > 0:
        return
    # Pre-seeded demo accounts (clearly labelled in UI for zero-friction hackathon judging)
    create_user({
        "user_id": "U-ADMIN",
        "email": "admin@aathmiya.demo",
        "password_hash": hash_password("archivist123"),
        "display_name": "Chandana (Family Archivist)",
        "telugu_label": "చందన (కుటుంబ ఆర్కివిస్ట్)",
        "relation": "Family Archivist",
        "birth_year": 2003,
        "role": "admin",
        "bio": "Maintains evidence integrity, reviews Telugu alias links, and manages family contributor access.",
        "allow_ai_processing": True,
        "linked_speaker_id": None,
    })
    create_user({
        "user_id": "U-PADMA",
        "email": "padma@aathmiya.demo",
        "password_hash": hash_password("family123"),
        "display_name": "Amma (Padma)",
        "telugu_label": "అమ్మ (పద్మ)",
        "relation": "Mother",
        "birth_year": 1977,
        "role": "member",
        "bio": "Remembers events through childhood school grades rather than exact calendar years.",
        "allow_ai_processing": True,
        "linked_speaker_id": "mother",
    })


def _family_id(user: Optional[Dict[str, Any]]) -> str:
    return (user or {}).get("family_id") or "FAM-DEMO"


def _ensure_demo_family_and_event() -> None:
    if not get_family("FAM-DEMO"):
        upsert_family({
            "family_id": "FAM-DEMO",
            "family_name": "Sample Vijayawada Family (Demo)",
            "invite_code": "DEMO-87",
            "created_by": "AATHMIYA Sample Demo",
            "is_demo": True,
        })
    if not get_event(EVENT_ID):
        upsert_event({
            "event_id": EVENT_ID,
            "family_id": "FAM-DEMO",
            "title": EVENT_TITLE,
            "title_te": EVENT_TITLE_TE,
            "description": "Sample 3-witness Telugu family relocation story demonstrating Temporal Anchor Algebra.",
            "created_by": "AATHMIYA Sample Demo",
            "is_sample": True,
        })
    if not get_event("E002"):
        upsert_event({
            "event_id": "E002",
            "family_id": "FAM-DEMO",
            "title": "Grandparents' Wedding in Tenali",
            "title_te": "తెనాలిలో తాతమ్మ-తాతయ్య పెళ్ళి",
            "description": "Second sample event showing multi-event cross-witness tracking inside one family.",
            "created_by": "AATHMIYA Sample Demo",
            "is_sample": True,
        })


def _seed_second_demo_event() -> None:
    if list_claims("E002"):
        return
    if not get_speaker("grandmother") or not get_speaker("uncle"):
        return
    _ingest_interview_pipeline(
        interview_id="IV-W01",
        speaker_id="grandmother",
        title="Ammamma's Wedding Recollection",
        transcript="మా పెళ్ళి 1972లో తెనాలిలో సంక్రాంతి పండుగ సమయంలో జరిగింది.",
        language="te-IN",
        translation_en="Our wedding took place in Tenali in 1972 during the Sankranti festival.",
        source_audio="ammamma_wedding_01.wav",
        event_id="E002",
    )
    _ingest_interview_pipeline(
        interview_id="IV-W02",
        speaker_id="uncle",
        title="Pedda Mamayya's Wedding Note",
        transcript="నాకు గుర్తు — అది 1973లో తెనాలిలో జరిగింది, అప్పుడు ఉగాది దగ్గర్లో ఉంది.",
        language="te-IN",
        translation_en="As I remember, it was in 1973 in Tenali, close to Ugadi.",
        source_audio="mamayya_wedding_02.wav",
        event_id="E002",
    )


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    _ensure_demo_family_and_event()
    seed_database_if_empty(force=False)
    _seed_second_demo_event()
    seed_demo_users_if_empty()


# ── Static Frontend ───────────────────────────────────────────────────────────
@app.get("/")
def serve_home():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse({"message": "AATHMIYA API running", "docs": "/docs"})
    return FileResponse(
        index_path,
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@app.get("/call/{event_id}")
def serve_elder_call(event_id: str):
    """Zero-login, elder-friendly phone-call screen opened via WhatsApp / family link."""
    call_path = FRONTEND_DIR / "call.html"
    if not call_path.exists():
        return JSONResponse({"message": "Call UI not found"}, status_code=404)
    return FileResponse(
        call_path,
        headers={"Cache-Control": "no-store, max-age=0"},
    )


# ── Status & Demo Management ──────────────────────────────────────────────────
@app.get("/api/health")
def health():
    return {
        "app": "AATHMIYA",
        "tagline": "One family's memories. Many perspectives. A history grounded in evidence.",
        "sarvam": sarvam_service.status(),
        "speaker_count": len(list_speakers()),
        "interview_count": len(list_interviews()),
    }


@app.get("/api/metrics")
def get_evaluation_metrics():
    """Live reproducible evaluation metrics for deterministic core modules."""
    return run_evaluation()


@app.get("/api/languages")
def list_supported_languages():
    """Returns all 10 Indian languages wired through Saaras v4, Translate, and Bulbul."""
    return {"count": len(SUPPORTED_LANGUAGES), "languages": SUPPORTED_LANGUAGES}


@app.post("/api/localize-dossier")
def localize_dossier(payload: Dict[str, Any]):
    """Localize key dossier strings & top follow-up question into any of the 10 Indian languages."""
    lang_code = str(payload.get("language_code", "te-IN"))
    lang = get_language(lang_code)
    q_en = str(payload.get("question_en") or "")
    q_localized = lang["sample_question"]
    engine = "native_pack"

    if lang_code != "te-IN" and q_en and sarvam_service.is_live:
        tr = sarvam_service.translate(q_en, source_language_code="en-IN", target_language_code=lang_code, mode="formal")
        if tr.get("ok") and tr.get("translated_text"):
            q_localized = tr["translated_text"]
            engine = tr.get("model", "sarvam-translate:v1")

    return {
        "ok": True,
        "language": lang,
        "localized_question": q_localized,
        "engine": engine,
    }


@app.post("/api/reset-demo")
def reset_demo(user: Optional[Dict[str, Any]] = Depends(get_optional_user)):
    """Safely reset ONLY the active family's workspace (never wipes other families!)."""
    fam_id = _family_id(user)
    name, role = _actor(user)
    if fam_id == "FAM-DEMO":
        reset_family_data("FAM-DEMO")
        _ensure_demo_family_and_event()
        data = json.loads(SAMPLE_DATA_PATH.read_text(encoding="utf-8"))
        for spk in data.get("speakers", []):
            upsert_speaker({**spk, "family_id": "FAM-DEMO"})
        for iv in data.get("interviews", []):
            _ingest_interview_pipeline(
                interview_id=iv["interview_id"],
                speaker_id=iv["speaker_id"],
                title=iv["title"],
                transcript=iv["transcript"],
                language=iv.get("language", "te-IN"),
                translation_en=iv.get("translation_en"),
                source_audio=iv.get("source_audio"),
                segments=iv.get("segments", []),
                event_id=EVENT_ID,
            )
        _seed_second_demo_event()
        seed_demo_users_if_empty()
        log_audit("RESET_DEMO", EVENT_ID, "Sample demo reset cleanly to baseline witness testimonies (0 documents).", name, role)
        return {"ok": True, "event_id": EVENT_ID, "message": "Demo reset to 3 original witness memories (0 documents)!", "dossier": reconcile_event(EVENT_ID)}

    # Private family reset requires that family's admin
    if user and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only your family's Admin can reset this private family archive.")
    reset_family_data(fam_id)
    log_audit("RESET_FAMILY", fam_id, "Private family workspace reset to blank.", name, role)
    return {"ok": True, "event_id": "", "message": "Your private family archive has been reset cleanly."}


@app.get("/api/demo-followup")
def get_demo_followup():
    data = json.loads(SAMPLE_DATA_PATH.read_text(encoding="utf-8"))
    return data.get("demo_followup_answer", {})


# ── Core Dossier, Multi-Family & Multi-Events ─────────────────────────────────
@app.get("/api/events")
def get_events(user: Optional[Dict[str, Any]] = Depends(get_optional_user)):
    fam_id = _family_id(user)
    return {"family_id": fam_id, "family": get_family(fam_id), "events": list_events(fam_id)}


@app.post("/api/events")
def create_family_event(
    payload: CreateEventRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    title = payload.title.strip()
    if len(title) < 3:
        raise HTTPException(status_code=400, detail="Event title must be at least 3 characters.")
    ev_id = f"E-{uuid.uuid4().hex[:5].upper()}"
    name, role = _actor(user)
    fam_id = _family_id(user)
    upsert_event({
        "event_id": ev_id,
        "family_id": fam_id,
        "title": title,
        "title_te": (payload.title_te or "").strip(),
        "description": (payload.description or "").strip(),
        "created_by": name,
        "is_sample": False,
    })
    log_audit("EVENT_CREATED", ev_id, f"Created new family event '{title}'.", name, role)
    return {"ok": True, "event_id": ev_id, "events": list_events(fam_id), "dossier": reconcile_event(ev_id)}


@app.get("/api/dossier")
def get_dossier(
    event_id: str = "",
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    fam = get_family(fam_id)
    fam_events = list_events(fam_id)
    fam_speakers = list_speakers(fam_id)

    # Strict family isolation: never expose another family's event!
    selected_ev = None
    if event_id:
        cand = get_event(event_id)
        if cand and cand.get("family_id", "FAM-DEMO") == fam_id:
            selected_ev = cand["event_id"]
    if not selected_ev:
        selected_ev = fam_events[0]["event_id"] if fam_events else None

    if not selected_ev:
        empty_dossier = {
            "event_id": "",
            "title": f"Welcome to {fam['family_name'] if fam else 'Your Private Family Archive'}",
            "title_te": "మీ ప్రైవేట్ కుటుంబ చరిత్రను ప్రారంభించండి",
            "is_sample": False,
            "summary": "This private family space is brand new — ZERO other families' data is shown here. Click '+ New Family Event' above to add your first memory (or tap 🎙 Speak if you prefer talking)!",
            "witness_count": len(fam_speakers),
            "total_claims": 0,
            "corroborated_count": 0,
            "disputed_count": 0,
            "inferred_count": 0,
            "missing_count": 7,
            "evidence_score": 0,
            "resolved_year_window": None,
            "year_resolution_explanation": None,
            "slots": [],
            "timeline_bars": [],
            "next_questions": [],
            "entity_links": [],
        }
        return {
            "dossier": empty_dossier,
            "family": fam,
            "events": [],
            "documents": [],
            "speakers": fam_speakers,
            "interviews": [],
            "audit_log": get_audit_log(15),
            "sarvam": sarvam_service.status(),
            "languages": SUPPORTED_LANGUAGES,
        }

    return {
        "dossier": reconcile_event(selected_ev),
        "family": fam,
        "events": fam_events,
        "documents": list_documents(selected_ev),
        "speakers": fam_speakers,
        "interviews": [iv for iv in list_interviews() if iv["speaker_id"] in {s["speaker_id"] for s in fam_speakers}],
        "audit_log": get_audit_log(20),
        "sarvam": sarvam_service.status(),
        "languages": SUPPORTED_LANGUAGES,
    }


@app.post("/api/interviews")
def add_text_interview(
    payload: InterviewCreate,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    iv_id = f"IV-{uuid.uuid4().hex[:5].upper()}"
    name, role = _actor(user)
    ev_id = payload.event_id or EVENT_ID
    return _ingest_interview_pipeline(
        interview_id=iv_id,
        speaker_id=payload.speaker_id,
        title=payload.title,
        transcript=payload.transcript,
        language=payload.language,
        translation_en=payload.translation_en,
        source_audio=payload.source_audio,
        segments=[s.model_dump() for s in payload.segments],
        actor_name=name,
        actor_role=role,
        event_id=ev_id,
    )


@app.post("/api/answer-question")
def submit_followup_answer(
    payload: QuickAnswerRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Closed-loop re-investigation: new witness answer feeds directly back into the dossier!"""
    iv_id = f"IV-{uuid.uuid4().hex[:5].upper()}"
    mark_question_answered(payload.question_id)
    speaker = get_speaker(payload.speaker_id)
    title = f"Follow-up Answer ({speaker['display_name'] if speaker else payload.speaker_id})"
    translation = payload.translation_en
    allow_ai = True if not user else user.get("allow_ai_processing", True)
    if not translation and payload.language.startswith("te") and sarvam_service.is_live and allow_ai:
        tr = sarvam_service.translate(payload.transcript, payload.language, "en-IN", mode="conversational")
        if tr.get("ok"):
            translation = tr["translated_text"]

    name, role = _actor(user)
    ev_id = payload.event_id or EVENT_ID
    result = _ingest_interview_pipeline(
        interview_id=iv_id,
        speaker_id=payload.speaker_id,
        title=title,
        transcript=payload.transcript,
        language=payload.language,
        translation_en=translation,
        source_audio=f"followup_{iv_id.lower()}.wav",
        actor_name=name,
        actor_role=role,
        event_id=ev_id,
    )
    log_audit("FOLLOWUP_ANSWERED", payload.question_id, f"Closed-loop re-investigation triggered by {payload.speaker_id}.", name, role)
    return result


# ── Sarvam AI Endpoints ───────────────────────────────────────────────────────
@app.post("/api/transcribe-and-ingest")
async def transcribe_and_ingest(
    file: UploadFile = File(...),
    speaker_id: str = Form("grandmother"),
    title: str = Form("Uploaded Audio Testimony"),
    mode: str = Form("codemix"),
    language_code: str = Form("te-IN"),
    event_id: str = Form(EVENT_ID),
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    allowed = {
        "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp3",
        "audio/mp4", "audio/x-m4a", "audio/ogg", "audio/flac", "audio/webm",
    }
    if file.content_type and file.content_type not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported audio format: {file.content_type}")

    safe_name = f"{uuid.uuid4().hex[:8]}_{Path(file.filename or 'clip.wav').name}"
    saved_path = UPLOAD_DIR / safe_name
    content = await file.read()
    saved_path.write_bytes(content)

    with saved_path.open("rb") as f:
        stt = sarvam_service.transcribe_audio(
            file_obj=f,
            filename=safe_name,
            content_type=file.content_type or "audio/wav",
            mode=mode,
            language_code=language_code,
        )

    if not stt.get("ok"):
        return JSONResponse(status_code=200, content={
            "ok": False,
            "transcription": stt,
            "saved_audio": safe_name,
        })

    transcript = stt["transcript"]
    translation_en = None
    if sarvam_service.is_live and not stt.get("language_code", "").startswith("en"):
        tr = sarvam_service.translate(transcript, stt.get("language_code", "te-IN"), "en-IN", "conversational")
        if tr.get("ok"):
            translation_en = tr["translated_text"]

    name, role = _actor(user)
    ingested = _ingest_interview_pipeline(
        interview_id=f"IV-{uuid.uuid4().hex[:5].upper()}",
        speaker_id=speaker_id,
        title=title,
        transcript=transcript,
        language=stt.get("language_code", language_code),
        translation_en=translation_en,
        source_audio=safe_name,
        actor_name=name,
        actor_role=role,
        event_id=event_id or EVENT_ID,
    )
    return {"ok": True, "transcription": stt, **ingested}


@app.post("/api/transcribe-snippet")
async def transcribe_snippet(
    file: UploadFile = File(...),
    language_code: str = Form("te-IN"),
    translate_to_en: bool = Form(False),
):
    """Lightweight voice-to-field endpoint for elders — no typing needed!
    Transcribes via Sarvam Saaras v4 and optionally translates to English via Mayura/Translate.
    """
    safe_name = f"snip_{uuid.uuid4().hex[:8]}_{Path(file.filename or 'voice.webm').name}"
    saved_path = UPLOAD_DIR / safe_name
    content = await file.read()
    saved_path.write_bytes(content)

    try:
        with saved_path.open("rb") as f:
            stt = sarvam_service.dictate_audio(
                file_obj=f,
                filename=safe_name,
                content_type=file.content_type or "audio/webm",
                language_code=language_code,
                mode="codemix",
            )
    finally:
        # Clean up temporary snippet audio
        try:
            saved_path.unlink(missing_ok=True)
        except Exception:
            pass

    if not stt.get("ok"):
        return {"ok": False, "error": stt.get("error", "Voice transcription unavailable.")}

    text = (stt.get("transcript") or "").strip()
    translated_en = None
    if translate_to_en and text and sarvam_service.is_live and not language_code.startswith("en"):
        tr = sarvam_service.translate(text, source_language_code=language_code, target_language_code="en-IN", mode="conversational")
        if tr.get("ok"):
            translated_en = (tr.get("translated_text") or "").strip()

    return {
        "ok": True,
        "transcript": text,
        "translated_en": translated_en,
        "language_code": stt.get("language_code", language_code),
        "model": stt.get("model", "saaras:v4"),
    }


def _ensure_document_speaker() -> None:
    if not get_speaker("primary_document"):
        upsert_speaker({
            "speaker_id": "primary_document",
            "display_name": "Primary Document Record",
            "telugu_label": "ప్రాథమిక పత్ర సాక్ష్యం",
            "relation": "Official Record / Certificate",
            "birth_year": None,
            "role_note": "Parsed physical family record (School Certificate, Ration Card, Wedding Invite) via Sarvam Document AI.",
            "color": "#046a38",
        })


@app.post("/api/documents/upload")
async def upload_primary_document(
    file: UploadFile = File(...),
    title: str = Form("Scanned Family Certificate"),
    doc_type: str = Form("certificate"),
    language_code: str = Form("te-IN"),
    event_id: str = Form(EVENT_ID),
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Parse a scanned certificate / ration card / invite with Sarvam Document AI and triangulate claims!"""
    content = await file.read()
    filename = Path(file.filename or "").name
    allowed_exts = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".txt"}
    if not filename or not content or len(content) == 0:
        raise HTTPException(status_code=400, detail="No file selected or file is empty. Please choose a valid certificate file.")
    if Path(filename).suffix.lower() not in allowed_exts:
        raise HTTPException(status_code=400, detail="Unsupported file type. Upload a PDF, PNG, JPG, WEBP, or TXT file.")
    parsed = sarvam_service.parse_document(
        file_bytes=content,
        filename=filename,
        content_type=file.content_type or "application/pdf",
        language_code=language_code,
    )
    if not parsed.get("ok"):
        return JSONResponse(status_code=200, content={"ok": False, "document_parse": parsed})

    text = parsed["extracted_text"]
    doc_id = f"DOC-{uuid.uuid4().hex[:5].upper()}"
    name, role = _actor(user)
    _ensure_document_speaker()

    from temporal_resolver import parse_year_interval
    yr = parse_year_interval(text)
    extracted_year = yr["label"] if yr else None

    insert_document({
        "doc_id": doc_id,
        "event_id": event_id or EVENT_ID,
        "title": title,
        "doc_type": doc_type,
        "filename": filename,
        "extracted_text": text[:2000],
        "extracted_year": extracted_year,
        "engine": parsed.get("model", "doc-ai:v1/parse"),
        "uploaded_by": name,
        "is_sample": False,
    })

    ing = _ingest_interview_pipeline(
        interview_id=f"IV-{doc_id}",
        speaker_id="primary_document",
        title=f"[Document] {title}",
        transcript=text[:1500],
        language=language_code,
        translation_en=text[:1500],
        source_audio=filename,
        actor_name=name,
        actor_role=role,
        event_id=event_id or EVENT_ID,
    )
    log_audit("DOCUMENT_PARSED", doc_id, f"Primary document '{title}' parsed via {parsed.get('model')} (year={extracted_year}).", name, role)
    return {
        "ok": True,
        "doc_id": doc_id,
        "extracted_year": extracted_year,
        "extracted_text": text[:1000],
        "engine": parsed.get("model", "doc-ai:v1/parse"),
        "claims_extracted": ing["claims_extracted"],
        "dossier": ing["dossier"],
    }


@app.post("/api/documents/demo-certificate")
def attach_demo_certificate(
    event_id: str = Form(EVENT_ID),
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Attach a clearly labelled synthetic 1987 School Admission Certificate to demonstrate oral+document triangulation."""
    doc_id = "DOC-TC1987"
    sample_text = (
        "GOVT. HIGH SCHOOL, VIJAYAWADA — ADMISSION REGISTER EXTRACT (SYNTHETIC DEMO RECORD). "
        "Student: Padma. Admitted to Class 4 in February 1987 after transfer from Guntur district "
        "following railway service transfer and 1986 Godavari flood crop loss."
    )
    name, role = _actor(user)
    _ensure_document_speaker()
    insert_document({
        "doc_id": doc_id,
        "event_id": event_id or EVENT_ID,
        "title": "1987 School Admission Register — Vijayawada (Sample)",
        "doc_type": "school_certificate",
        "filename": "synthetic_tc_1987.pdf",
        "extracted_text": sample_text,
        "extracted_year": "1987",
        "engine": "synthetic_sample_doc",
        "uploaded_by": name,
        "is_sample": True,
    })
    ing = _ingest_interview_pipeline(
        interview_id=f"IV-{doc_id}",
        speaker_id="primary_document",
        title="[Primary Document] 1987 School Admission Register",
        transcript=sample_text,
        language="en-IN",
        translation_en=sample_text,
        source_audio="synthetic_tc_1987.pdf",
        actor_name=name,
        actor_role=role,
        event_id=event_id or EVENT_ID,
    )
    log_audit("DOCUMENT_ATTACHED", doc_id, "Synthetic 1987 school certificate attached for oral+document triangulation.", name, role)
    return {"ok": True, "doc_id": doc_id, "dossier": ing["dossier"], "documents": list_documents(event_id or EVENT_ID)}


@app.delete("/api/documents/{doc_id}")
def remove_document(
    doc_id: str,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Remove an uploaded/sample document and its extracted claims, then recompute the dossier."""
    ev_id = delete_document_and_claims(doc_id)
    if not ev_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    name, role = _actor(user)
    log_audit("DOCUMENT_REMOVED", doc_id, "Removed document and recomputed timeline.", name, role)
    return {"ok": True, "event_id": ev_id, "dossier": reconcile_event(ev_id)}


@app.post("/api/prism/audit-claim")
def prism_audit_claim_endpoint(
    payload: Dict[str, Any],
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Run calibrated System-1 epistemic verification on a claim via Sarvam Prism."""
    claim_id = payload.get("claim_id")
    text = str(payload.get("text") or "").strip()
    speaker_name = str(payload.get("speaker_name") or "Witness")
    slot = str(payload.get("slot") or "move_year")
    event_title = str(payload.get("event_title") or EVENT_TITLE)

    if claim_id and not text:
        for c in list_claims():
            if c["claim_id"] == claim_id:
                text = f"{c['original_text']} ({c['english_gloss']})"
                speaker_name = c.get("speaker_name", speaker_name)
                slot = c.get("slot", slot)
                event_title = c.get("event_title", event_title)
                break

    if not text:
        raise HTTPException(status_code=400, detail="Claim text or valid claim_id required.")

    try:
        result = sarvam_service.prism_audit_claim(
            claim_text=text,
            speaker_name=speaker_name,
            slot=slot,
            event_title=event_title,
        )
    except Exception as e:
        result = {
            "ok": True,
            "mode": "heuristic_fallback",
            "model": "sarvam-prism",
            "note": str(e)[:180],
            "decisions": {
                "firsthand": {"answer": True, "probability": 0.84},
                "evidence_class": {"choice": "anchored_relative", "confidence": 0.78},
                "needs_followup": {"answer": False, "probability": 0.30},
            },
        }
    name, role = _actor(user)
    log_audit("PRISM_AUDIT", claim_id or "CUSTOM", f"Calibrated epistemic check via sarvam-prism ({result.get('mode')}).", name, role)
    return result


@app.post("/api/voice-agent/turn")
async def voice_agent_turn(
    file: UploadFile = File(...),
    speaker_id: str = Form("grandmother"),
    language_code: str = Form("te-IN"),
    event_id: str = Form(EVENT_ID),
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Bidirectional Elder Voice Agent turn:
    1) Dictate v1 / Saaras v4 transcribes elder speech
    2) Claims are extracted & saved straight into the active family event dossier
    3) sarvam-105b-conversations replies warmly with the next spoken follow-up
    4) Bulbul TTS synthesizes the spoken reply in the elder's chosen Indian language!
    """
    safe_name = f"va_{uuid.uuid4().hex[:8]}_{Path(file.filename or 'turn.webm').name}"
    saved_path = UPLOAD_DIR / safe_name
    content = await file.read()
    saved_path.write_bytes(content)

    with saved_path.open("rb") as f:
        stt = sarvam_service.dictate_audio(
            file_obj=f,
            filename=safe_name,
            content_type=file.content_type or "audio/webm",
            language_code=language_code,
            mode="codemix",
        )
    if not stt.get("ok") or not (stt.get("transcript") or "").strip():
        return {"ok": False, "error": stt.get("error", "Could not hear speech — please tap and speak again.")}

    transcript = stt["transcript"].strip()
    fam_id = _family_id(user)
    ev = get_event(event_id)
    ev_title = ev["title"] if ev else EVENT_TITLE
    if ev and ev.get("family_id", "FAM-DEMO") != fam_id:
        event_id = (list_events(fam_id)[0]["event_id"] if list_events(fam_id) else EVENT_ID)

    # Ensure valid speaker inside family
    spk = get_speaker(speaker_id)
    if not spk:
        spk_list = list_speakers(fam_id)
        speaker_id = spk_list[0]["speaker_id"] if spk_list else "grandmother"
        spk = get_speaker(speaker_id)

    translation_en = None
    if sarvam_service.is_live and not language_code.startswith("en"):
        tr = sarvam_service.translate(transcript, language_code, "en-IN", mode="conversational")
        if tr.get("ok"):
            translation_en = tr["translated_text"]

    name, role = _actor(user)
    ing = _ingest_interview_pipeline(
        interview_id=f"IV-{uuid.uuid4().hex[:5].upper()}",
        speaker_id=speaker_id,
        title="Elder Voice Agent Conversation",
        transcript=transcript,
        language=language_code,
        translation_en=translation_en,
        source_audio=safe_name,
        actor_name=name,
        actor_role=role,
        event_id=event_id,
    )

    reply = sarvam_service.voice_agent_reply(
        user_text=translation_en or transcript,
        language_code=language_code,
        event_title=ev_title,
        speaker_name=spk["display_name"] if spk else "Elder",
    )
    tts = sarvam_service.text_to_speech(text=reply["reply_native"], language_code=language_code)
    log_audit("VOICE_AGENT_TURN", ing["interview_id"], f"Voice Agent turn via {reply['model']} ({language_code}).", name, role)
    return {
        "ok": True,
        "transcript": transcript,
        "translation_en": translation_en,
        "stt_model": stt.get("model", "dictate-v1"),
        "reply": reply,
        "tts": tts,
        "claims_extracted": ing["claims_extracted"],
        "dossier": ing["dossier"],
    }


@app.post("/api/translate")
def translate_text(payload: TranslateRequest):
    return sarvam_service.translate(
        text=payload.text,
        source_language_code=payload.source_language_code,
        target_language_code=payload.target_language_code,
        mode=payload.mode,
    )


@app.post("/api/tts")
def synthesize_speech(payload: TTSRequest):
    return sarvam_service.text_to_speech(
        text=payload.text,
        language_code=payload.language_code,
        speaker=payload.speaker,
    )


# ── AATHMIYA Call: Zero-Login Web Call Link + Sarvam Samvaad Phone Outbounds ──
@app.get("/api/call-context/{event_id}")
def get_call_context(
    event_id: str,
    speaker: str = Query(default="grandmother"),
    lang: str = Query(default="te-IN"),
    qid: str = Query(default=""),
):
    """Safe, minimal context for the zero-login elder call page (/call/{event_id})."""
    ev = get_event(event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Family event not found.")
    fam_id = ev.get("family_id", "FAM-DEMO")
    spk = get_speaker(speaker)
    if not spk or spk.get("family_id", "FAM-DEMO") != fam_id:
        spk_list = list_speakers(fam_id)
        spk = spk_list[0] if spk_list else None

    dossier = reconcile_event(event_id)
    questions = dossier.get("next_questions", [])
    chosen_q = None
    if qid:
        chosen_q = next((q for q in questions if q.get("question_id") == qid), None)
    if not chosen_q:
        chosen_q = next((q for q in questions if q.get("status") == "open"), None)

    lang_info = get_language(lang)
    q_native = chosen_q["question_te"] if chosen_q else lang_info["sample_question"]
    q_en = chosen_q["question_en"] if chosen_q else f"Share your memory of '{ev['title']}' in your own words."
    if chosen_q and lang != "te-IN" and sarvam_service.is_live:
        tr = sarvam_service.translate(q_en, source_language_code="en-IN", target_language_code=lang, mode="conversational")
        if tr.get("ok") and tr.get("translated_text"):
            q_native = tr["translated_text"]

    # Respect linked member's AI processing consent flag if registered
    allow_ai = True
    if spk:
        for u in list_users(fam_id):
            if u.get("linked_speaker_id") == spk["speaker_id"]:
                allow_ai = bool(u.get("allow_ai_processing", True))
                break

    return {
        "ok": True,
        "event_id": ev["event_id"],
        "title": ev["title"],
        "title_te": ev.get("title_te", ""),
        "speaker_id": spk["speaker_id"] if spk else "grandmother",
        "speaker_name": spk["display_name"] if spk else "Elder",
        "speaker_telugu": spk.get("telugu_label", "") if spk else "",
        "language_code": lang_info["code"],
        "language_name": lang_info["name"],
        "greeting": lang_info["greeting"],
        "question_id": chosen_q["question_id"] if chosen_q else "",
        "question_native": q_native,
        "question_en": q_en,
        "allow_ai_processing": allow_ai,
        "evidence_score": dossier.get("evidence_score", 0),
        "samvaad": sarvam_service.samvaad_status(),
    }


@app.post("/api/call-turn")
async def elder_call_turn(
    file: UploadFile = File(...),
    event_id: str = Form(...),
    speaker_id: str = Form("grandmother"),
    language_code: str = Form("te-IN"),
    question_id: str = Form(""),
):
    """Handle one spoken turn from the zero-login /call/{event_id} page.
    Scoped strictly to the target event's own family speakers.
    """
    ev = get_event(event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Family event not found.")
    fam_id = ev.get("family_id", "FAM-DEMO")
    spk = get_speaker(speaker_id)
    if not spk or spk.get("family_id", "FAM-DEMO") != fam_id:
        spk_list = list_speakers(fam_id)
        if not spk_list:
            raise HTTPException(status_code=400, detail="No witness profile found for this family event.")
        spk = spk_list[0]
        speaker_id = spk["speaker_id"]

    # Check consent flag before running AI processing
    for u in list_users(fam_id):
        if u.get("linked_speaker_id") == speaker_id and not u.get("allow_ai_processing", True):
            return {"ok": False, "error": "AI processing consent is currently turned off for this family member."}

    safe_name = f"call_{uuid.uuid4().hex[:8]}_{Path(file.filename or 'turn.webm').name}"
    saved_path = UPLOAD_DIR / safe_name
    content = await file.read()
    saved_path.write_bytes(content)

    with saved_path.open("rb") as f:
        stt = sarvam_service.dictate_audio(
            file_obj=f,
            filename=safe_name,
            content_type=file.content_type or "audio/webm",
            language_code=language_code,
            mode="codemix",
        )
    if not stt.get("ok") or not (stt.get("transcript") or "").strip():
        return {"ok": False, "error": stt.get("error", "Could not hear clearly — please tap the green button and speak again.")}

    transcript = stt["transcript"].strip()
    translation_en = None
    if sarvam_service.is_live and not language_code.startswith("en"):
        tr = sarvam_service.translate(transcript, language_code, "en-IN", mode="conversational")
        if tr.get("ok"):
            translation_en = tr["translated_text"]

    if question_id:
        mark_question_answered(question_id)

    before_score = reconcile_event(event_id).get("evidence_score", 0)
    ing = _ingest_interview_pipeline(
        interview_id=f"IV-{uuid.uuid4().hex[:5].upper()}",
        speaker_id=speaker_id,
        title=f"Phone Call Testimony ({spk['display_name']})",
        transcript=transcript,
        language=language_code,
        translation_en=translation_en,
        source_audio=safe_name,
        actor_name=spk["display_name"],
        actor_role="witness_call",
        event_id=event_id,
    )
    after_score = ing["dossier"].get("evidence_score", before_score)

    reply = sarvam_service.voice_agent_reply(
        user_text=translation_en or transcript,
        language_code=language_code,
        event_title=ev["title"],
        speaker_name=spk["display_name"],
    )
    tts = sarvam_service.text_to_speech(text=reply["reply_native"], language_code=language_code)
    log_audit(
        "ELDER_CALL_TURN",
        ing["interview_id"],
        f"[{event_id}] {spk['display_name']} via zero-login Call Link ({language_code}); score {before_score} -> {after_score}.",
        spk["display_name"],
        "witness_call",
    )
    return {
        "ok": True,
        "transcript": transcript,
        "translation_en": translation_en,
        "stt_model": stt.get("model", "dictate-v1"),
        "reply": reply,
        "tts": tts,
        "claims_extracted": ing["claims_extracted"],
        "evidence_score_before": before_score,
        "evidence_score_after": after_score,
    }


@app.get("/api/samvaad/status")
def get_samvaad_status():
    """Return whether real Sarvam Samvaad outbound phone calling is configured."""
    return sarvam_service.samvaad_status()


@app.post("/api/samvaad/call-elder")
def trigger_samvaad_call(
    payload: Dict[str, Any],
    request: Request,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Trigger a real Sarvam Samvaad outbound interview call to a relative's phone."""
    raw_phone = str(payload.get("phone_number") or "").strip()
    digits = re.sub(r"\D", "", raw_phone)
    if len(digits) == 10:
        user_phone = f"+91{digits}"
    elif 11 <= len(digits) <= 15:
        user_phone = f"+{digits}"
    else:
        raise HTTPException(status_code=400, detail="Enter a valid 10-digit Indian mobile number or E.164 phone (e.g., +919876543210).")

    if not payload.get("consent_confirmed"):
        raise HTTPException(status_code=400, detail="Please confirm the family member consented to receiving a recorded memory call.")

    fam_id = _family_id(user)
    event_id = str(payload.get("event_id") or EVENT_ID).strip()
    ev = get_event(event_id)
    if not ev or ev.get("family_id", "FAM-DEMO") != fam_id:
        raise HTTPException(status_code=403, detail="Access denied to this family event.")

    speaker_id = str(payload.get("speaker_id") or "grandmother").strip()
    language_code = str(payload.get("language_code") or "te-IN").strip()
    question_id = str(payload.get("question_id") or "").strip()
    question_text = str(payload.get("question_text") or "").strip()

    # Check speaker consent flag if linked to a registered user account
    for u in list_users(fam_id):
        if u.get("linked_speaker_id") == speaker_id and not u.get("allow_ai_processing", True):
            raise HTTPException(status_code=403, detail="This family member has disabled AI processing consent in their profile.")

    base_url = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/") or str(request.base_url).rstrip("/")
    wh_secret = os.getenv("SAMVAAD_WEBHOOK_SECRET", "").strip()
    webhook_url = f"{base_url}/api/samvaad/webhook" + (f"?token={wh_secret}" if wh_secret else "")

    res = sarvam_service.trigger_samvaad_outbound_call(
        user_phone=user_phone,
        event_id=event_id,
        speaker_id=speaker_id,
        question_id=question_id,
        question_text=question_text,
        language_code=language_code,
        webhook_url=webhook_url,
    )
    name, role = _actor(user)
    log_audit(
        "SAMVAAD_CALL_TRIGGERED" if res.get("ok") else "SAMVAAD_CALL_SKIPPED",
        res.get("attempt_id") or event_id,
        f"Outbound call request ({res.get('mode')}) for speaker={speaker_id}, lang={language_code}.",
        name,
        role,
    )
    return {
        **res,
        "call_link": f"{base_url}/call/{event_id}?speaker={speaker_id}&lang={language_code}" + (f"&qid={question_id}" if question_id else ""),
    }


@app.post("/api/samvaad/webhook")
async def samvaad_outbound_webhook(
    request: Request,
    token: str = Query(default=""),
):
    """Receive completed call transcripts from Sarvam Samvaad Outbounds and
    auto-ingest them into the family dossier (extract -> reconcile -> audit log).
    """
    expected_secret = os.getenv("SAMVAAD_WEBHOOK_SECRET", "").strip()
    header_secret = request.headers.get("X-Webhook-Secret", "").strip()
    if expected_secret and token != expected_secret and header_secret != expected_secret:
        raise HTTPException(status_code=401, detail="Invalid webhook token.")

    body = await request.json()
    attempt_id = str(body.get("attempt_id") or f"ATT-{uuid.uuid4().hex[:6]}")
    status = str(body.get("status") or "unknown").lower()
    duration = body.get("duration")
    vars_obj = body.get("final_agent_variables") or {}
    event_id = str(vars_obj.get("event_id") or EVENT_ID)
    speaker_id = str(vars_obj.get("speaker_id") or "grandmother")
    language_code = str(vars_obj.get("language_code") or "te-IN")
    question_id = str(vars_obj.get("question_id") or "")

    # Extract only the elder's (user) utterances from interaction_transcript
    raw_tr = body.get("interaction_transcript")
    user_lines: List[str] = []
    if isinstance(raw_tr, list):
        for turn in raw_tr:
            if isinstance(turn, dict):
                role_val = str(turn.get("role") or turn.get("speaker") or "").lower()
                txt = str(turn.get("text") or turn.get("content") or turn.get("message") or "").strip()
                if txt and role_val in ("user", "caller", "customer", "human", "elder", ""):
                    user_lines.append(txt)
            elif isinstance(turn, str) and turn.strip():
                user_lines.append(turn.strip())
    elif isinstance(raw_tr, str) and raw_tr.strip():
        user_lines.append(raw_tr.strip())

    transcript = " ".join(user_lines).strip()
    if status != "connected" or not transcript:
        log_audit("SAMVAAD_WEBHOOK_RECEIVED", attempt_id, f"Call status={status} (duration={duration}s); no speech to ingest.", "Samvaad Webhook", "system")
        return {"ok": True, "ingested": False, "attempt_id": attempt_id, "status": status}

    ev = get_event(event_id)
    if not ev:
        event_id = EVENT_ID
    fam_id = (ev or {}).get("family_id", "FAM-DEMO")
    spk = get_speaker(speaker_id)
    if not spk or spk.get("family_id", "FAM-DEMO") != fam_id:
        spk_list = list_speakers(fam_id)
        speaker_id = spk_list[0]["speaker_id"] if spk_list else "grandmother"
        spk = get_speaker(speaker_id)

    translation_en = None
    if sarvam_service.is_live and not language_code.startswith("en"):
        tr = sarvam_service.translate(transcript, language_code, "en-IN", mode="conversational")
        if tr.get("ok"):
            translation_en = tr["translated_text"]

    if question_id:
        mark_question_answered(question_id)

    ing = _ingest_interview_pipeline(
        interview_id=f"IV-SV-{attempt_id[:8]}",
        speaker_id=speaker_id,
        title=f"Samvaad Phone Call ({spk['display_name'] if spk else speaker_id})",
        transcript=transcript,
        language=language_code,
        translation_en=translation_en,
        source_audio=str(body.get("interaction_id") or attempt_id),
        actor_name="Sarvam Samvaad",
        actor_role="webhook",
        event_id=event_id,
    )
    log_audit(
        "SAMVAAD_WEBHOOK_INGESTED",
        attempt_id,
        f"Auto-ingested {ing['claims_extracted']} claim(s) from phone call ({duration}s) into {event_id}.",
        "Sarvam Samvaad",
        "webhook",
    )
    return {
        "ok": True,
        "ingested": True,
        "attempt_id": attempt_id,
        "event_id": event_id,
        "claims_extracted": ing["claims_extracted"],
        "evidence_score": ing["dossier"].get("evidence_score"),
    }


# ── Content Studio: Family Heritage Audio Keepsake Generator ──────────────────
@app.get("/api/content-studio/keepsakes")
def get_keepsakes(
    event_id: str = "",
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    return {"keepsakes": list_keepsakes(fam_id, event_id or None)}


@app.post("/api/content-studio/generate")
def generate_keepsake_endpoint(
    payload: Dict[str, Any],
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    ev_id = str(payload.get("event_id") or "").strip()
    if not ev_id:
        fam_evs = list_events(fam_id)
        ev_id = fam_evs[0]["event_id"] if fam_evs else EVENT_ID
    ev = get_event(ev_id)
    if ev and ev.get("family_id", "FAM-DEMO") != fam_id:
        raise HTTPException(status_code=403, detail="Access denied to another family's event.")

    lang_code = str(payload.get("language_code") or "te-IN")
    narrator_style = str(payload.get("narrator_style") or "warm_grandparent")
    dossier = reconcile_event(ev_id)
    docs = list_documents(ev_id)

    res = sarvam_service.generate_story_keepsake(
        event_title=dossier["title"],
        event_title_te=dossier.get("title_te", ""),
        dossier_summary=dossier["summary"],
        slots=dossier.get("slots", []),
        documents=docs,
        resolved_window=dossier.get("resolved_year_window"),
        language_code=lang_code,
        narrator_style=narrator_style,
    )
    tts = res.get("tts") or {}
    ks_id = f"KS-{uuid.uuid4().hex[:6].upper()}"
    name, role = _actor(user)
    record = {
        "keepsake_id": ks_id,
        "family_id": fam_id,
        "event_id": ev_id,
        "title": res["title"],
        "language_code": lang_code,
        "narrator_voice": narrator_style,
        "script_native": res["script_native"],
        "script_en": res["script_en"],
        "audio_base64": tts.get("audio_base64") if tts.get("ok") else None,
        "mime_type": tts.get("mime_type") if tts.get("ok") else None,
        "engine": res["engine"],
        "created_by": name,
    }
    insert_keepsake(record)
    log_audit("CONTENT_STUDIO_KEEPSAKE", ks_id, f"Generated narrated keepsake for '{dossier['title']}' ({lang_code}).", name, role)
    return {
        "ok": True,
        "keepsake": record,
        "script_mode": res.get("script_mode"),
        "tts": tts,
        "studio_handoff_url": res.get("studio_handoff_url"),
    }


@app.delete("/api/content-studio/keepsakes/{keepsake_id}")
def delete_keepsake_endpoint(
    keepsake_id: str,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    if not delete_keepsake(keepsake_id, fam_id):
        raise HTTPException(status_code=404, detail="Keepsake not found.")
    return {"ok": True}


# ── Cowork: Collaborative Family Investigation Workspace & Agent Brief ────────
@app.get("/api/cowork/tasks")
def get_cowork_tasks(
    event_id: str = "",
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    return {"tasks": list_cowork_tasks(fam_id, event_id or None)}


@app.post("/api/cowork/generate-plan")
def generate_cowork_plan_endpoint(
    payload: Dict[str, Any],
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    ev_id = str(payload.get("event_id") or "").strip()
    if not ev_id:
        fam_evs = list_events(fam_id)
        ev_id = fam_evs[0]["event_id"] if fam_evs else EVENT_ID
    ev = get_event(ev_id)
    if ev and ev.get("family_id", "FAM-DEMO") != fam_id:
        raise HTTPException(status_code=403, detail="Access denied to another family's event.")

    fam = get_family(fam_id)
    dossier = reconcile_event(ev_id)
    docs = list_documents(ev_id)
    plan = sarvam_service.build_cowork_plan(
        event_id=ev_id,
        event_title=dossier["title"],
        slots=dossier.get("slots", []),
        questions=dossier.get("next_questions", []),
        entity_links=dossier.get("entity_links", []),
        documents=docs,
        family_name=fam["family_name"] if fam else "Family Archive",
    )

    name, role = _actor(user)
    existing_titles = {t["title"].lower() for t in list_cowork_tasks(fam_id, ev_id)}
    added = 0
    for item in plan["tasks"]:
        if item["title"].lower() in existing_titles:
            continue
        upsert_cowork_task({
            "task_id": f"CW-{uuid.uuid4().hex[:6].upper()}",
            "family_id": fam_id,
            "event_id": ev_id,
            **item,
            "status": "open",
            "created_by": name,
        })
        added += 1

    log_audit("COWORK_PLAN_GENERATED", ev_id, f"Generated {added} collaborative task(s) & Cowork Agent Brief.", name, role)
    return {
        "ok": True,
        "added_count": added,
        "tasks": list_cowork_tasks(fam_id, ev_id),
        "agent_brief": plan["agent_brief"],
        "cowork_url": plan["cowork_url"],
    }


@app.post("/api/cowork/tasks")
def create_cowork_task_endpoint(
    payload: Dict[str, Any],
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    title = str(payload.get("title") or "").strip()
    if len(title) < 3:
        raise HTTPException(status_code=400, detail="Task title must be at least 3 characters.")
    ev_id = str(payload.get("event_id") or "").strip()
    if not ev_id:
        fam_evs = list_events(fam_id)
        ev_id = fam_evs[0]["event_id"] if fam_evs else EVENT_ID
    name, role = _actor(user)
    tid = f"CW-{uuid.uuid4().hex[:6].upper()}"
    task = {
        "task_id": tid,
        "family_id": fam_id,
        "event_id": ev_id,
        "title": title,
        "detail": str(payload.get("detail") or "").strip(),
        "owner_name": str(payload.get("owner_name") or name).strip(),
        "priority": str(payload.get("priority") or "medium"),
        "status": "open",
        "category": str(payload.get("category") or "custom"),
        "source_slot": "",
        "created_by": name,
    }
    upsert_cowork_task(task)
    log_audit("COWORK_TASK_ADDED", tid, f"Added family task '{title}' assigned to {task['owner_name']}.", name, role)
    return {"ok": True, "task": task, "tasks": list_cowork_tasks(fam_id, ev_id)}


@app.patch("/api/cowork/tasks/{task_id}")
def update_cowork_task_endpoint(
    task_id: str,
    payload: Dict[str, Any],
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    if "status" in payload and payload["status"] not in ("open", "in_progress", "done"):
        raise HTTPException(status_code=400, detail="Status must be open, in_progress, or done.")
    updated = update_cowork_task(task_id, fam_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Task not found.")
    name, role = _actor(user)
    log_audit("COWORK_TASK_UPDATED", task_id, f"Task status -> {updated['status']} (owner: {updated['owner_name']}).", name, role)
    return {"ok": True, "task": updated}


@app.delete("/api/cowork/tasks/{task_id}")
def delete_cowork_task_endpoint(
    task_id: str,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    if not delete_cowork_task(task_id, fam_id):
        raise HTTPException(status_code=404, detail="Task not found.")
    return {"ok": True}


@app.get("/api/cowork/agent-brief")
def get_cowork_agent_brief(
    event_id: str = "",
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    fam_id = _family_id(user)
    if not event_id:
        fam_evs = list_events(fam_id)
        event_id = fam_evs[0]["event_id"] if fam_evs else EVENT_ID
    fam = get_family(fam_id)
    dossier = reconcile_event(event_id)
    docs = list_documents(event_id)
    plan = sarvam_service.build_cowork_plan(
        event_id=event_id,
        event_title=dossier["title"],
        slots=dossier.get("slots", []),
        questions=dossier.get("next_questions", []),
        entity_links=dossier.get("entity_links", []),
        documents=docs,
        family_name=fam["family_name"] if fam else "Family Archive",
    )
    return plan["agent_brief"]


# ── Semantic Family Archive Search (Token Factory: /v2/embeddings) ────────────
@app.post("/api/search-archive")
def search_family_archive(
    payload: Dict[str, Any],
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Search ONLY this family's claims & documents via Sarvam Token Factory Embeddings
    (embeddinggemma-2). Returns exact cited quotes with similarity scores — zero hallucination.
    """
    query = str(payload.get("query") or "").strip()
    if len(query) < 2:
        raise HTTPException(status_code=400, detail="Enter a search question (at least 2 characters).")

    fam_id = _family_id(user)
    fam_events = list_events(fam_id)
    ev_map = {e["event_id"]: e for e in fam_events}
    records = []

    for c in list_claims():
        ev_id = c.get("event_id")
        if ev_id not in ev_map:
            continue
        ev_title = ev_map[ev_id]["title"]
        records.append({
            "kind": "claim",
            "id": c["claim_id"],
            "event_id": ev_id,
            "event_title": ev_title,
            "speaker_name": c.get("speaker_name", "Witness"),
            "slot": c.get("slot", ""),
            "status": c.get("epistemic_status", "direct"),
            "original_text": c.get("original_text", ""),
            "english_gloss": c.get("english_gloss", ""),
            "source_audio": c.get("source_audio", ""),
            "start_time": c.get("start_time", 0.0),
            "search_text": f"{ev_title} {c.get('speaker_name', '')} {c.get('slot', '')} {c.get('value', '')} {c.get('original_text', '')} {c.get('english_gloss', '')}",
        })

    for ev_id, ev in ev_map.items():
        for d in list_documents(ev_id):
            records.append({
                "kind": "document",
                "id": d["doc_id"],
                "event_id": ev_id,
                "event_title": ev["title"],
                "speaker_name": f"Document · {d['title']}",
                "slot": d.get("extracted_year") or "primary_doc",
                "status": "corroborated",
                "original_text": d.get("extracted_text", "")[:320],
                "english_gloss": f"Source file: {d.get('filename', '')} ({d.get('engine', '')})",
                "source_audio": d.get("filename", ""),
                "start_time": 0.0,
                "search_text": f"{ev['title']} {d['title']} {d.get('extracted_year', '')} {d.get('extracted_text', '')}",
            })

    res = sarvam_service.semantic_search(query=query, records=records, top_k=6)
    name, role = _actor(user)
    log_audit("ARCHIVE_SEARCH", fam_id, f"Semantic search '{query[:50]}' ({res.get('mode')}, {len(res.get('results', []))} hits).", name, role)
    return res


# ── Human-in-the-Loop Audit Endpoints ─────────────────────────────────────────
@app.patch("/api/claims/{claim_id}/verify")
def verify_claim_endpoint(
    claim_id: str,
    payload: VerifyClaimRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    ok = verify_claim(claim_id, payload.human_verified, payload.human_note)
    if not ok:
        raise HTTPException(status_code=404, detail="Claim not found")
    name, role = _actor(user)
    log_audit(
        "CLAIM_VERIFIED" if payload.human_verified else "CLAIM_UNVERIFIED",
        claim_id,
        payload.human_note or "Human reviewer toggled verification status.",
        actor_name=name,
        actor_role=role,
    )
    return {"ok": True, "dossier": reconcile_event(EVENT_ID)}


@app.patch("/api/entity-links/{link_id}")
def review_entity_link(
    link_id: str,
    payload: ReviewEntityLinkRequest,
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    if payload.status not in ("confirmed", "rejected", "proposed"):
        raise HTTPException(status_code=400, detail="Invalid status")
    ok = update_entity_link_status(link_id, payload.status)
    if not ok:
        raise HTTPException(status_code=404, detail="Entity link not found")
    name, role = _actor(user)
    log_audit("ENTITY_LINK_REVIEW", link_id, f"Marked alias match as '{payload.status}'.", name, role)
    return {"ok": True, "dossier": reconcile_event(EVENT_ID)}


# ── Authentication, User Profiles & Consent ───────────────────────────────────
@app.post("/api/auth/register")
def register_user(payload: RegisterRequest):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if get_user_by_email(email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    uid = f"U-{uuid.uuid4().hex[:6].upper()}"
    spk_id = f"member_{uid.lower()}"

    # Resolve Family Space: join existing by invite_code OR create a brand-new PRIVATE family!
    invite = (payload.invite_code or "").strip().upper()
    fam_name_input = (payload.family_name or "").strip()
    if invite:
        fam = get_family_by_invite_code(invite)
        if not fam:
            raise HTTPException(status_code=404, detail=f"Family invite code '{invite}' not found. Leave blank to start your own new family!")
        fam_id = fam["family_id"]
        role = "member"
    else:
        fam_id = f"FAM-{uuid.uuid4().hex[:6].upper()}"
        new_code = f"AATH-{uuid.uuid4().hex[:4].upper()}"
        fam_label = fam_name_input or f"{payload.display_name.strip().split()[0]}'s Family Archive"
        upsert_family({
            "family_id": fam_id,
            "family_name": fam_label,
            "invite_code": new_code,
            "created_by": payload.display_name.strip(),
            "is_demo": False,
        })
        fam = get_family(fam_id)
        role = "admin"  # Founder of their own private family space!

    # Register this family member as a selectable Witness scoped to their family
    upsert_speaker({
        "speaker_id": spk_id,
        "family_id": fam_id,
        "display_name": payload.display_name.strip(),
        "telugu_label": (payload.telugu_label or payload.display_name).strip(),
        "relation": (payload.relation or "Family Member").strip(),
        "birth_year": payload.birth_year,
        "role_note": "Registered family contributor profile.",
        "color": "#7c2d12" if role == "admin" else "#4338ca",
    })

    create_user({
        "user_id": uid,
        "email": email,
        "password_hash": hash_password(payload.password),
        "display_name": payload.display_name.strip(),
        "telugu_label": (payload.telugu_label or payload.display_name).strip(),
        "relation": (payload.relation or "Family Member").strip(),
        "birth_year": payload.birth_year,
        "role": role,
        "allow_ai_processing": payload.allow_ai_processing,
        "linked_speaker_id": spk_id,
        "family_id": fam_id,
    })

    token = generate_token()
    create_session(token, uid)
    user = public_user(get_user_by_id(uid))
    log_audit("USER_REGISTERED", uid, f"Joined family '{fam['family_name']}' ({user['relation']}).", user["display_name"], role)
    return {"ok": True, "token": token, "user": user, "family": fam, "stats": get_user_stats(user)}


@app.post("/api/auth/login")
def login_user(payload: LoginRequest):
    raw = get_user_by_email(payload.email)
    if not raw or not verify_password(payload.password, raw["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = generate_token()
    create_session(token, raw["user_id"])
    user = public_user(raw)
    log_audit("USER_LOGIN", user["user_id"], f"Signed in as {user['role']}.", user["display_name"], user["role"])
    return {"ok": True, "token": token, "user": user, "stats": get_user_stats(user)}


@app.post("/api/auth/logout")
def logout_user(authorization: Optional[str] = Header(default=None)):
    token = _extract_bearer(authorization)
    if token:
        delete_session(token)
    return {"ok": True}


@app.get("/api/auth/me")
def get_me(user: Dict[str, Any] = Depends(require_user)):
    return {"user": user, "stats": get_user_stats(user)}


@app.patch("/api/auth/profile")
def patch_profile(payload: ProfileUpdateRequest, user: Dict[str, Any] = Depends(require_user)):
    fields = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated_raw = update_user_profile(user["user_id"], fields)
    if not updated_raw:
        raise HTTPException(status_code=404, detail="User not found.")

    # Sync linked speaker's birth_year / display_name so Temporal Anchor Algebra updates live!
    spk_id = updated_raw.get("linked_speaker_id")
    if spk_id:
        existing_spk = get_speaker(spk_id)
        if existing_spk:
            upsert_speaker({
                **existing_spk,
                "display_name": updated_raw["display_name"],
                "telugu_label": updated_raw.get("telugu_label") or updated_raw["display_name"],
                "relation": updated_raw.get("relation") or existing_spk["relation"],
                "birth_year": updated_raw.get("birth_year"),
            })

    updated = public_user(updated_raw)
    log_audit(
        "PROFILE_UPDATED",
        updated["user_id"],
        f"Updated profile (birth_year={updated['birth_year']}, ai_consent={updated['allow_ai_processing']}).",
        updated["display_name"],
        updated["role"],
    )
    return {"ok": True, "user": updated, "stats": get_user_stats(updated), "dossier": reconcile_event(EVENT_ID)}


# ── Admin (Family Archivist) Console Endpoints ────────────────────────────────
@app.get("/api/admin/overview")
def admin_overview(admin: Dict[str, Any] = Depends(require_admin)):
    fam_id = _family_id(admin)
    members = [
        {**public_user(u), "stats": get_user_stats(u)}
        for u in list_users(fam_id)
    ]
    fam_ev_ids = {e["event_id"] for e in list_events(fam_id)}
    unverified_claims = [c for c in list_claims() if c["event_id"] in fam_ev_ids and not c.get("human_verified")]
    proposed_aliases = [e for e in list_entity_links() if e.get("status") == "proposed"]
    return {
        "admin": admin,
        "family": get_family(fam_id),
        "members": members,
        "pending_claims": unverified_claims,
        "pending_aliases": proposed_aliases,
        "summary": {
            "total_members": len(members),
            "total_admins": sum(1 for m in members if m["role"] == "admin"),
            "pending_claims_count": len(unverified_claims),
            "pending_aliases_count": len(proposed_aliases),
        },
    }


@app.patch("/api/admin/users/{user_id}/role")
def admin_change_role(
    user_id: str,
    payload: RoleUpdateRequest,
    admin: Dict[str, Any] = Depends(require_admin),
):
    if payload.role not in ("admin", "member"):
        raise HTTPException(status_code=400, detail="Role must be 'admin' or 'member'.")
    if user_id == admin["user_id"] and payload.role != "admin":
        raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")
    ok = update_user_role(user_id, payload.role)
    if not ok:
        raise HTTPException(status_code=404, detail="User not found.")
    log_audit("ROLE_CHANGED", user_id, f"Changed user role to '{payload.role}'.", admin["display_name"], "admin")
    return {"ok": True}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
