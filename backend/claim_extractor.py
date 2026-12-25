"""Structured Claim Extractor for AATHMIYA.

Primary path: Sarvam-105B (POST /v2/chat/completions) with strict JSON schema
instructions preserving verbatim Telugu/code-mixed text and epistemic honesty.

Deterministic fallback path: Parses Telugu + English + code-mixed transcripts
locally using kinship_lexicon.py and temporal_resolver.py so the app works
flawlessly in Hybrid Demo Mode with zero API latency or credit risk.
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from kinship_lexicon import normalize_place
from sarvam_service import sarvam_service
from temporal_resolver import parse_year_interval

DEFAULT_EVENT_ID = "E001"
DEFAULT_EVENT_TITLE = "Family Relocation to Vijayawada"

SYSTEM_PROMPT = """You are AATHMIYA's forensic oral-history claim extractor.
Given a Telugu, English, or code-mixed family interview transcript, extract ONLY atomic claims explicitly supported by the quote.
NEVER invent facts or merge conflicting dates. Return ONLY valid JSON with key "claims" as an array.
Each claim object must have:
- "slot": one of ["move_year", "origin_place", "destination_place", "move_reason", "key_person", "housing_memory", "season_or_festival", "cultural_anchor"]
- "claim_type": one of ["date", "relative_date", "location", "reason", "person", "kinship", "tradition", "event_detail"]
- "value": concise normalized value in English (preserve exact year or place name)
- "original_text": exact verbatim substring from the transcript
- "english_gloss": faithful English translation of that substring
- "confidence": float between 0.5 and 0.98
"""


def _extract_with_llm(
    transcript: str,
    speaker: Dict[str, Any],
    interview_id: str,
    source_audio: Optional[str],
    language: str,
) -> Optional[List[Dict[str, Any]]]:
    user_prompt = (
        f"Speaker: {speaker['display_name']} ({speaker['relation']}, birth_year={speaker.get('birth_year')})\n"
        f"Transcript:\n\"\"\"{transcript}\"\"\"\n"
        "Extract atomic claims as JSON."
    )
    res = sarvam_service.chat_json(SYSTEM_PROMPT, user_prompt)
    if not res or not isinstance(res.get("claims"), list) or not res["claims"]:
        return None

    out: List[Dict[str, Any]] = []
    for item in res["claims"]:
        slot = str(item.get("slot", "cultural_anchor"))
        val = str(item.get("value", "")).strip()
        orig = str(item.get("original_text", transcript)).strip()
        if not val:
            continue
        year_info = None
        if slot == "move_year" or item.get("claim_type") in ("date", "relative_date"):
            year_info = parse_year_interval(f"{orig} {val}", speaker.get("birth_year"))
        canon_place, _ = normalize_place(f"{orig} {val}") if slot in ("origin_place", "destination_place") else ("", "")

        out.append({
            "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
            "interview_id": interview_id,
            "speaker_id": speaker["speaker_id"],
            "event_id": DEFAULT_EVENT_ID,
            "event_title": DEFAULT_EVENT_TITLE,
            "claim_type": item.get("claim_type", "event_detail"),
            "slot": slot,
            "value": val,
            "normalized_value": canon_place or (year_info["label"] if year_info else val),
            "original_text": orig,
            "english_gloss": str(item.get("english_gloss", val)),
            "language": language,
            "source_audio": source_audio,
            "start_time": 0.0,
            "end_time": max(4.0, round(len(orig.split()) * 0.65, 1)),
            "epistemic_status": year_info["kind"] if year_info else "direct",
            "confidence": float(item.get("confidence", 0.85)),
            "derivation_note": year_info["derivation"] if year_info else "Extracted via Sarvam-105B structured JSON output.",
            "year_range": year_info["year_range"] if year_info else None,
        })
    return out if out else None


def _extract_deterministic(
    transcript: str,
    translation_en: Optional[str],
    speaker: Dict[str, Any],
    interview_id: str,
    source_audio: Optional[str],
    language: str,
    segments: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    combined = f"{transcript}\n{translation_en or ''}"
    low = combined.lower()
    claims: List[Dict[str, Any]] = []
    approx_end = segments[-1]["end_time"] if segments else 14.0

    # 1. Temporal / Date claim
    yr = parse_year_interval(combined, speaker.get("birth_year"))
    if yr:
        claims.append({
            "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
            "interview_id": interview_id,
            "speaker_id": speaker["speaker_id"],
            "event_id": DEFAULT_EVENT_ID,
            "event_title": DEFAULT_EVENT_TITLE,
            "claim_type": "relative_date" if yr["kind"] == "inferred" else "date",
            "slot": "move_year",
            "value": yr["label"],
            "normalized_value": str(yr["year_range"][0]) if yr["year_range"] else yr["label"],
            "original_text": transcript.strip(),
            "english_gloss": (translation_en or transcript).strip(),
            "language": language,
            "source_audio": source_audio,
            "start_time": segments[0]["start_time"] if segments else 2.0,
            "end_time": segments[0]["end_time"] if segments else min(10.0, approx_end),
            "epistemic_status": yr["kind"],
            "confidence": 0.86 if yr["kind"] == "direct" else 0.78,
            "derivation_note": yr["derivation"],
            "year_range": yr["year_range"],
        })

    # 2. Destination / Origin place claims
    if any(k in low for k in ["విజయవాడ", "బెజవాడ", "vijayawada", "bezawada"]):
        canon, matched = normalize_place("విజయవాడ" if "విజయవాడ" in low else "బెజవాడ" if "బెజవాడ" in low else "vijayawada")
        claims.append({
            "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
            "interview_id": interview_id,
            "speaker_id": speaker["speaker_id"],
            "event_id": DEFAULT_EVENT_ID,
            "event_title": DEFAULT_EVENT_TITLE,
            "claim_type": "location",
            "slot": "destination_place",
            "value": f"Vijayawada (said: '{matched}')",
            "normalized_value": canon or "Vijayawada",
            "original_text": transcript.strip(),
            "english_gloss": (translation_en or transcript).strip(),
            "language": language,
            "source_audio": source_audio,
            "start_time": 1.5,
            "end_time": min(11.0, approx_end),
            "epistemic_status": "direct",
            "confidence": 0.92,
            "derivation_note": f"Alias '{matched}' normalized to canonical place '{canon or 'Vijayawada'}'.",
            "year_range": None,
        })

    for origin_key, origin_label in [
        ("గుంటూరు", "Guntur"), ("guntur", "Guntur"),
        ("తెనాలి", "Tenali"), ("tenali", "Tenali"),
        ("కంచికచర్ల", "Kanchikacherla"), ("kanchikacherla", "Kanchikacherla"),
        ("బందరు", "Machilipatnam"), ("మచిలీపట్నం", "Machilipatnam"),
    ]:
        if origin_key in low:
            claims.append({
                "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
                "interview_id": interview_id,
                "speaker_id": speaker["speaker_id"],
                "event_id": DEFAULT_EVENT_ID,
                "event_title": DEFAULT_EVENT_TITLE,
                "claim_type": "location",
                "slot": "origin_place",
                "value": f"{origin_label} (said: '{origin_key}')",
                "normalized_value": origin_label,
                "original_text": transcript.strip(),
                "english_gloss": (translation_en or transcript).strip(),
                "language": language,
                "source_audio": source_audio,
                "start_time": 3.0,
                "end_time": approx_end,
                "epistemic_status": "direct",
                "confidence": 0.88,
                "derivation_note": f"Regional origin reference '{origin_key}' normalized to {origin_label}.",
                "year_range": None,
            })
            break

    # 3. Causal reason detection (why the family moved!)
    # Avoid false positives like "studying in Class 4" / "new school".
    has_job_cause = any(k in low for k in ["ఉద్యోగం", "రైల్వే", "job transfer", "transfer", "railway", "బదిలీ", "వ్యాపారం", "business"])
    has_flood_cause = any(k in low for k in ["పంట నష్టం", "crop loss", "నష్టం", "కౌలు", "అప్పుల", "అప్పులు", "అప్పు వల్ల", "debt", "తుఫాను", "cyclone"]) or (
        any(k in low for k in ["వరదలు", "flood"]) and any(k in low for k in ["నష్టం", "loss", "వల్ల", "because", "due to"])
    )
    has_marriage_cause = any(k in low for k in ["పెళ్ళి వల్ల", "వివాహం వల్ల", "because of marriage", "after wedding"])

    reason_parts: List[str] = []
    if has_job_cause:
        reason_parts.append("Railway job transfer / livelihood")
    if has_flood_cause:
        reason_parts.append("1986 flood / leased-farm crop loss")
    if has_marriage_cause:
        reason_parts.append("Family marriage milestone")

    if reason_parts:
        reason_val = " + ".join(reason_parts)
        claims.append({
            "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
            "interview_id": interview_id,
            "speaker_id": speaker["speaker_id"],
            "event_id": DEFAULT_EVENT_ID,
            "event_title": DEFAULT_EVENT_TITLE,
            "claim_type": "reason",
            "slot": "move_reason",
            "value": reason_val,
            "normalized_value": reason_val,
            "original_text": transcript.strip(),
            "english_gloss": (translation_en or transcript).strip(),
            "language": language,
            "source_audio": source_audio,
            "start_time": 4.0,
            "end_time": approx_end,
            "epistemic_status": "direct",
            "confidence": 0.89,
            "derivation_note": "Multi-causal relocation trigger extracted (preserves push + pull factors together).",
            "year_range": None,
        })

    # 4. Season / festival hint
    for kw, season_label in [
        ("సంక్రాంతి", "Sankranti (January)"),
        ("sankranti", "Sankranti (January)"),
        ("ఉగాది", "Ugadi (March–April)"),
        ("ugadi", "Ugadi (March–April)"),
        ("వేసవి", "Summer (April–May)"),
        ("summer", "Summer (April–May)"),
        ("వర్షాకాలం", "Monsoon (July–September)"),
        ("monsoon", "Monsoon (July–September)"),
        ("august", "August"),
        ("ఆగస్టు", "August"),
    ]:
        if kw in low:
            claims.append({
                "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
                "interview_id": interview_id,
                "speaker_id": speaker["speaker_id"],
                "event_id": DEFAULT_EVENT_ID,
                "event_title": DEFAULT_EVENT_TITLE,
                "claim_type": "tradition",
                "slot": "season_or_festival",
                "value": season_label,
                "normalized_value": season_label,
                "original_text": transcript.strip(),
                "english_gloss": (translation_en or transcript).strip(),
                "language": language,
                "source_audio": source_audio,
                "start_time": 5.0,
                "end_time": approx_end,
                "epistemic_status": "direct",
                "confidence": 0.87,
                "derivation_note": f"Festival/seasonal marker '{kw}' narrows event timing inside the year.",
                "year_range": None,
            })
            break

    # 5. Fallback general detail if nothing structured matched
    if not claims:
        claims.append({
            "claim_id": f"C-{uuid.uuid4().hex[:6].upper()}",
            "interview_id": interview_id,
            "speaker_id": speaker["speaker_id"],
            "event_id": DEFAULT_EVENT_ID,
            "event_title": DEFAULT_EVENT_TITLE,
            "claim_type": "event_detail",
            "slot": "cultural_anchor",
            "value": (translation_en or transcript)[:90],
            "normalized_value": None,
            "original_text": transcript.strip(),
            "english_gloss": (translation_en or transcript).strip(),
            "language": language,
            "source_audio": source_audio,
            "start_time": 0.0,
            "end_time": approx_end,
            "epistemic_status": "direct",
            "confidence": 0.72,
            "derivation_note": "Recorded directly from testimony; awaiting cross-witness alignment.",
            "year_range": None,
        })

    return claims


def extract_claims(
    transcript: str,
    speaker: Dict[str, Any],
    interview_id: str,
    source_audio: Optional[str] = None,
    language: str = "te-IN",
    translation_en: Optional[str] = None,
    segments: Optional[List[Dict[str, Any]]] = None,
    event_id: str = DEFAULT_EVENT_ID,
    event_title: str = DEFAULT_EVENT_TITLE,
) -> Dict[str, Any]:
    """Return {'claims': [...], 'extractor': 'sarvam-105b' | 'hybrid_local_parser'}."""
    llm_claims = _extract_with_llm(transcript, speaker, interview_id, source_audio, language)
    if llm_claims:
        for c in llm_claims:
            c["event_id"] = event_id
            c["event_title"] = event_title
        return {"claims": llm_claims, "extractor": "sarvam-105b"}

    local_claims = _extract_deterministic(
        transcript, translation_en, speaker, interview_id, source_audio, language, segments
    )
    for c in local_claims:
        c["event_id"] = event_id
        c["event_title"] = event_title
    return {"claims": local_claims, "extractor": "hybrid_local_parser"}
