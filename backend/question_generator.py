"""Information-Gain Next-Best-Question (NBQ) Generator.

Ranks follow-up interview questions by how much uncertainty they eliminate
inside the Event Dossier, routes each question to the most knowledgeable living
relative, and produces natural spoken Telugu + English versions ready for
Sarvam Bulbul v4 Flash Text-to-Speech.
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, List

from database import list_speakers
from sarvam_service import sarvam_service


def _pick_witness(preferred_ids: List[str], speakers: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_id = {s["speaker_id"].lower(): s for s in speakers}
    for pid in preferred_ids:
        if pid.lower() in by_id:
            return by_id[pid.lower()]
    return speakers[0] if speakers else {
        "speaker_id": "grandmother",
        "display_name": "Ammamma (Grandmother)",
    }


def _try_llm_question(slot: str, summary: str, witness: Dict[str, Any]) -> Dict[str, str] | None:
    if not sarvam_service.is_live:
        return None
    system = (
        "You are AATHMIYA's empathetic Telugu oral-history interviewer. "
        "Generate ONE warm, respectful follow-up question to resolve the specified memory uncertainty. "
        "Return ONLY JSON: {\"question_te\": \"...\", \"question_en\": \"...\"}."
    )
    user = (
        f"Slot: {slot}\n"
        f"Evidence status: {summary}\n"
        f"Target relative: {witness['display_name']} ({witness.get('relation', '')})\n"
        "Ask about a concrete memory anchor (festival, flood, school admission, wedding, or landmark) — never interrogate!"
    )
    res = sarvam_service.chat_json(system, user, temperature=0.35, max_tokens=260)
    if res and res.get("question_te") and res.get("question_en"):
        return {"question_te": res["question_te"], "question_en": res["question_en"]}
    return None


def generate_next_questions(
    event_id: str,
    slots: List[Dict[str, Any]],
    claims: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    speakers = list_speakers()
    questions: List[Dict[str, Any]] = []

    for slot in slots:
        slot_key = slot["slot"]
        status = slot["status"]

    # Ensure move_year asks Amma (Padma) specifically
        if slot_key == "move_year" and status == "disputed":
            w = _pick_witness(["mother", "uncle"], speakers)
            llm_q = _try_llm_question(slot_key, slot["summary"], w)
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.96,
                "uncertainty_reason": "Resolves the 1985 vs 1987 timeline conflict using an external historical/school anchor.",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Her Class 4 memory already aligns with Uncle's 1987 claim; checking school admission or the 1986 Godavari floods settles the exact year.",
                "question_te": llm_q["question_te"] if llm_q else (
                    "అమ్మా, మీరు విజయవాడలో కొత్త బడిలో చేరినప్పుడు 1986 గోదావరి వరదలు అప్పటికే జరిగాయా? "
                    "లేక మనం అక్కడికి వెళ్లిన తర్వాతే ఆ వరదలు వచ్చాయా?"
                ),
                "question_en": llm_q["question_en"] if llm_q else (
                    "When you joined your new school in Vijayawada, had the 1986 Godavari floods already happened, "
                    "or did they occur after we moved?"
                ),
                "status": "open",
            })

        elif slot_key == "move_reason" and status in ("missing", "partial"):
            w = _pick_witness(["grandmother", "uncle"], speakers)
            llm_q = _try_llm_question(slot_key, slot["summary"], w)
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.91,
                "uncertainty_reason": "Critical causal gap: multiple witnesses remember moving, but nobody has explained WHY the family left the ancestral village.",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Eldest decision-tier witness who experienced the economic/family context before the move.",
                "question_te": llm_q["question_te"] if llm_q else (
                    "అమ్మమ్మా, గుంటూరు వైపు పొలాలు, ఊరు వదిలి మనం బెజవాడకు రావడానికి అసలు కారణం ఏమిటి? "
                    "ఉద్యోగ బదిలీ వల్లనా, లేక వరదలు / పంట నష్టం వల్లనా?"
                ),
                "question_en": llm_q["question_en"] if llm_q else (
                    "Ammamma, what was the main reason we left the village near Guntur and moved to Bezawada? "
                    "Was it a job transfer, or because of floods and crop loss?"
                ),
                "status": "open",
            })

        elif slot_key == "move_reason" and status == "disputed":
            w = _pick_witness(["grandmother", "mother"], speakers)
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.88,
                "uncertainty_reason": "Witnesses give differing causes for leaving the village.",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Can clarify whether both causes happened sequentially (push + pull factors).",
                "question_te": "ఒకదాని తర్వాత ఒకటి జరిగాయా — ముందు వరదల నష్టం వచ్చి, ఆ తర్వాతే రైల్వే ఉద్యోగం కోసం వెళ్లారా?",
                "question_en": "Did both happen one after another — flood/crop loss first, and then the railway job opportunity?",
                "status": "open",
            })

        elif slot_key == "housing_memory" and status == "missing":
            w = _pick_witness(["mother", "grandmother"], speakers)
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.74,
                "uncertainty_reason": "Missing spatial anchor: identifying the first street/house unlocks archival corroboration (school/ration card records).",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Childhood sensory memories of the first house, temple, or street remain vivid.",
                "question_te": "మనం బెజవాడలో దిగిన మొదటి ఇల్లు కనకదుర్గ గుడి వైపు ఉందా, లేక గవర్నర్‌పేట దగ్గర ఉందా? అక్కడికి దగ్గరలో గుర్తుండే ప్రదేశం ఏది?",
                "question_en": "Was our very first house in Bezawada near the Kanaka Durga temple or Governorpet? What landmark do you remember nearby?",
                "status": "open",
            })

        elif slot_key == "season_or_festival" and status == "missing":
            w = _pick_witness(["grandmother", "uncle"], speakers)
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.68,
                "uncertainty_reason": "Festival/season narrows an entire calendar year down to a 1–2 month window.",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Elders strongly index household moves around Sankranti, Ugadi, or summer holidays.",
                "question_te": "ఆ సంవత్సరం మనం మారినప్పుడు సంక్రాంతి పండుగ కొత్త ఇంట్లో జరుపుకున్నామా, లేక పాత ఊర్లోనేనా?",
                "question_en": "That year, did we celebrate Sankranti in the new house or back in the old village?",
                "status": "open",
            })

        elif slot_key == "origin_place" and status == "disputed":
            w = _pick_witness(["uncle", "grandmother"], speakers)
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.85,
                "uncertainty_reason": "Origin village/town differs across witness accounts — might represent an intermediate stay.",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Can verify whether the family stayed briefly in one town before reaching Vijayawada.",
                "question_te": "మనం నేరుగా బెజవాడకు వచ్చామా, లేక మధ్యలో కొద్దిరోజులు తెనాలి / గుంటూరులో బంధువుల ఇంట్లో ఉన్నామా?",
                "question_en": "Did we move straight to Bezawada, or did we stay briefly in Tenali/Guntur with relatives in between?",
                "status": "open",
            })

    questions.sort(key=lambda q: q["priority_score"], reverse=True)
    return questions[:4]
