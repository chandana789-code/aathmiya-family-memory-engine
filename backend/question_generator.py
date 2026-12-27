"""Information-Gain Next-Best-Question (NBQ) Generator.

Ranks follow-up interview questions by how much uncertainty they eliminate
inside the Event Dossier, routes each question to the most knowledgeable living
relative, and produces natural spoken Telugu + English versions ready for
Sarvam Bulbul v4 Flash Text-to-Speech.
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, List

from database import get_event, list_speakers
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
    ev = get_event(event_id)
    ev_title = ev["title"] if ev else "this family event"
    is_vijayawada = event_id == "E001"
    is_wedding = event_id == "E002" or "wedding" in ev_title.lower() or "పెళ్ళి" in (ev.get("title_te", "") if ev else "")
    questions: List[Dict[str, Any]] = []

    for slot in slots:
        slot_key = slot["slot"]
        status = slot["status"]

        if slot_key == "move_year" and status == "disputed":
            w = _pick_witness(["mother", "uncle"] if is_vijayawada else ["grandmother", "uncle", "mother"], speakers)
            llm_q = _try_llm_question(slot_key, slot["summary"], w)
            if is_vijayawada:
                reason = "Resolves the 1985 vs 1987 timeline conflict using an external historical/school anchor."
                why_w = "Her Class 4 memory already aligns with Uncle's 1987 claim; checking school admission or the 1986 Godavari floods settles the exact year."
                q_te = "అమ్మా, మీరు విజయవాడలో కొత్త బడిలో చేరినప్పుడు 1986 గోదావరి వరదలు అప్పటికే జరిగాయా? లేక మనం అక్కడికి వెళ్లిన తర్వాతే ఆ వరదలు వచ్చాయా?"
                q_en = "When you joined your new school in Vijayawada, had the 1986 Godavari floods already happened, or did they occur after we moved?"
            elif is_wedding:
                reason = "Resolves the 1972 (Sankranti) vs 1973 (Ugadi) wedding date conflict using a printed card or family milestone."
                why_w = "Attended the wedding directly in Tenali and can anchor it against the harvest/new-year festival season or invitation card."
                q_te = "అమ్మమ్మా, తెనాలిలో జరిగిన ఆ పెళ్ళికి పెళ్ళి పత్రిక లేదా పాత ఫోటో ఉందా? అది సంక్రాంతి చలిలో జరిగిందా లేక ఉగాది వేసవి దగ్గర్లో జరిగిందా?"
                q_en = "Ammamma, do we still have the wedding invitation card or a photo from Tenali? Was it during cool Sankranti weather or closer to Ugadi?"
            else:
                reason = f"Resolves conflicting year claims for '{ev_title}' using an external milestone or document."
                why_w = "Closest available witness who can link this event to a school year, festival, or family certificate."
                q_te = f"'{ev_title}' జరిగిన సంవత్సరాన్ని నిర్ధారించడానికి ఏదైనా పండుగ, బడి సంవత్సరం లేదా పాత పత్రం గుర్తుందా?"
                q_en = f"For '{ev_title}', do you remember a festival, school year, or old certificate that can confirm the exact year?"
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.96,
                "uncertainty_reason": reason,
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": why_w,
                "question_te": llm_q["question_te"] if llm_q else q_te,
                "question_en": llm_q["question_en"] if llm_q else q_en,
                "status": "open",
            })

        elif slot_key == "move_reason" and status in ("missing", "partial"):
            w = _pick_witness(["grandmother", "uncle"], speakers)
            llm_q = _try_llm_question(slot_key, slot["summary"], w)
            if is_vijayawada:
                q_te = "అమ్మమ్మా, గుంటూరు వైపు పొలాలు, ఊరు వదిలి మనం బెజవాడకు రావడానికి అసలు కారణం ఏమిటి? ఉద్యోగ బదిలీ వల్లనా, లేక వరదలు / పంట నష్టం వల్లనా?"
                q_en = "Ammamma, what was the main reason we left the village near Guntur and moved to Bezawada? Was it a job transfer, or because of floods and crop loss?"
                reason = "Critical causal gap: multiple witnesses remember moving, but nobody has explained WHY the family left the ancestral village."
            elif is_wedding:
                q_te = "తెనాలిలో ఆ పెళ్ళి సంబంధం ఎలా కుదిరింది? మధ్యవర్తి లేదా బంధువుల్లో ఎవరు పరిచయం చేశారు?"
                q_en = "How was the Tenali wedding match arranged? Which relative or family elder introduced both families?"
                reason = "Missing context: we know the wedding place and disputed year, but not how the two families came together."
            else:
                q_te = f"'{ev_title}' వెనుక అసలు కారణం లేదా పరిస్థితి ఏమిటో చెప్పగలరా?"
                q_en = f"Can you share the main reason or family story behind '{ev_title}'?"
                reason = f"Missing causal detail explaining why '{ev_title}' happened."
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.91,
                "uncertainty_reason": reason,
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Eldest decision-tier witness who remembers the family context around this event.",
                "question_te": llm_q["question_te"] if llm_q else q_te,
                "question_en": llm_q["question_en"] if llm_q else q_en,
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
            if is_vijayawada:
                q_te = "మనం బెజవాడలో దిగిన మొదటి ఇల్లు కనకదుర్గ గుడి వైపు ఉందా, లేక గవర్నర్‌పేట దగ్గర ఉందా? అక్కడికి దగ్గరలో గుర్తుండే ప్రదేశం ఏది?"
                q_en = "Was our very first house in Bezawada near the Kanaka Durga temple or Governorpet? What landmark do you remember nearby?"
            elif is_wedding:
                q_te = "తెనాలిలో పెళ్ళి ఏ కల్యాణ మండపంలో లేదా ఇంట్లో జరిగింది? దగ్గర్లో ఏదైనా గుడి లేదా గుర్తుండే ప్రదేశం ఉందా?"
                q_en = "Which marriage hall or home in Tenali hosted the wedding? Do you remember a nearby temple or landmark?"
            else:
                q_te = f"'{ev_title}' జరిగిన ప్రదేశం లేదా దగ్గరి గుర్తుండే గుడి / వీధి పేరు గుర్తుందా?"
                q_en = f"Do you remember the exact venue, street, or nearby landmark for '{ev_title}'?"
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.74,
                "uncertainty_reason": "Missing spatial anchor: identifying the venue/landmark unlocks archival corroboration (certificates, invitations, or ration cards).",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Sensory memories of the venue, temple, or street remain vivid.",
                "question_te": q_te,
                "question_en": q_en,
                "status": "open",
            })

        elif slot_key == "season_or_festival" and status == "missing":
            w = _pick_witness(["grandmother", "uncle"], speakers)
            if is_vijayawada:
                q_te = "ఆ సంవత్సరం మనం మారినప్పుడు సంక్రాంతి పండుగ కొత్త ఇంట్లో జరుపుకున్నామా, లేక పాత ఊర్లోనేనా?"
                q_en = "That year, did we celebrate Sankranti in the new house or back in the old village?"
            else:
                q_te = f"'{ev_title}' ఏ పండుగ లేదా ఋతువు సమయంలో జరిగింది? (సంక్రాంతి, ఉగాది, వేసవి, వర్షాకాలం?)"
                q_en = f"Which festival or season was closest to '{ev_title}' (Sankranti, Ugadi, summer, or monsoon)?"
            questions.append({
                "question_id": f"Q-{slot_key}-{uuid.uuid4().hex[:4].upper()}",
                "event_id": event_id,
                "target_slot": slot_key,
                "priority_score": 0.68,
                "uncertainty_reason": "Festival/season narrows an entire calendar year down to a 1–2 month window.",
                "recommended_witness_id": w["speaker_id"],
                "recommended_witness_name": w["display_name"],
                "why_this_witness": "Elders strongly index family events around Sankranti, Ugadi, or summer holidays.",
                "question_te": q_te,
                "question_en": q_en,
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
