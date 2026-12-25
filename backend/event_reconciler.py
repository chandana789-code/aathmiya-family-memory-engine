"""Cross-Witness Event Reconciler & Evidence Audit Engine.

Aligns atomic claims across multiple relatives around shared slots, preserves
original Telugu testimony, distinguishes corroboration / contradiction /
inference / missing gaps, and builds the complete auditable EventDossier.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Tuple

from database import (
    get_event,
    list_claims,
    list_entity_links,
    list_questions,
    replace_questions,
    update_claim_status,
)
from question_generator import generate_next_questions
from temporal_resolver import reconcile_year_intervals

EVENT_ID = "E001"
EVENT_TITLE = "Family Relocation to Vijayawada"
EVENT_TITLE_TE = "కుటుంబం విజయవాడకు మారిన సంఘటన"

# Core dossier slots we audit for every family event
TRACKED_SLOTS: List[Tuple[str, str]] = [
    ("move_year", "Year / Timeline (కాలం)"),
    ("origin_place", "Origin Village / Town (పూర్వ ఊరు)"),
    ("destination_place", "Destination City (కొత్త ఊరు)"),
    ("move_reason", "Why the Family Moved (కారణం)"),
    ("season_or_festival", "Season / Festival Marker (రుతువు / పండుగ)"),
    ("key_person", "Key Decision-Maker / Relative (ముఖ్య వ్యక్తి)"),
    ("housing_memory", "First Home / Landmark (మొదటి ఇల్లు)"),
]


def reconcile_event(event_id: str = EVENT_ID) -> Dict[str, Any]:
    """Recompute epistemic statuses, slot comparisons, timeline bars, and NBQs."""
    claims = list_claims(event_id)
    entity_links = list_entity_links()

    by_slot: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    witness_ids = set()
    for c in claims:
        by_slot[c["slot"]].append(c)
        witness_ids.add(c["speaker_id"])

    slots_out: List[Dict[str, Any]] = []
    timeline_bars: List[Dict[str, Any]] = []
    resolved_window = None
    year_explanation = None

    corroborated_count = 0
    disputed_count = 0
    inferred_count = 0
    missing_count = 0

    for slot_key, slot_label in TRACKED_SLOTS:
        slot_claims = by_slot.get(slot_key, [])
        if not slot_claims:
            missing_count += 1
            slots_out.append({
                "slot": slot_key,
                "label": slot_label,
                "status": "missing",
                "summary": "No witness has answered this slot yet — flagged as a Missing-Memory Gap.",
                "claims": [],
                "resolved_interval": None,
                "agreement_score": 0.0,
            })
            continue

        # Special math for temporal interval slot
        if slot_key == "move_year":
            entries = []
            for c in slot_claims:
                yr = c.get("year_range")
                if yr:
                    entries.append((c["speaker_name"], yr, c["value"]))
                    timeline_bars.append({
                        "claim_id": c["claim_id"],
                        "speaker_name": c["speaker_name"],
                        "speaker_color": c.get("speaker_color", "#9a3412"),
                        "label": c["value"],
                        "original_text": c["original_text"],
                        "year_range": yr,
                        "is_inferred": c["claim_type"] == "relative_date",
                        "derivation_note": c.get("derivation_note"),
                        "start_time": c.get("start_time", 0.0),
                        "end_time": c.get("end_time", 0.0),
                    })

            recon = reconcile_year_intervals(entries)
            resolved_window = recon.get("resolved_window")
            year_explanation = recon.get("explanation")
            slot_status = recon["status"]

            for c in slot_claims:
                if c["claim_type"] == "relative_date":
                    inferred_count += 1
                new_status = (
                    "disputed" if slot_status == "disputed"
                    else "corroborated" if slot_status == "corroborated"
                    else c["epistemic_status"]
                )
                c["epistemic_status"] = new_status
                update_claim_status(c["claim_id"], new_status)

            if slot_status == "disputed":
                disputed_count += 1
            elif slot_status == "corroborated":
                corroborated_count += 1

            slots_out.append({
                "slot": slot_key,
                "label": slot_label,
                "status": slot_status,
                "summary": recon["explanation"],
                "claims": slot_claims,
                "resolved_interval": resolved_window,
                "agreement_score": recon.get("agreement_score", 0.5),
            })
            continue

        # Categorical / place / reason slots — compare normalized values
        norm_values: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for c in slot_claims:
            norm_key = (c.get("normalized_value") or c["value"]).strip().lower()
            norm_values[norm_key].append(c)

        unique_speakers = {c["speaker_id"] for c in slot_claims}
        if len(norm_values) == 1 and len(unique_speakers) >= 2:
            slot_status = "corroborated"
            corroborated_count += 1
            val_display = slot_claims[0].get("normalized_value") or slot_claims[0]["value"]
            summary = f"Corroborated by {len(unique_speakers)} independent witnesses: '{val_display}' (aliases normalized transparently)."
            score = 1.0
            for c in slot_claims:
                c["epistemic_status"] = "corroborated"
                update_claim_status(c["claim_id"], "corroborated")
        elif len(norm_values) > 1:
            slot_status = "disputed"
            disputed_count += 1
            distinct_vals = [cs[0].get("normalized_value") or cs[0]["value"] for cs in norm_values.values()]
            summary = f"Conflicting accounts detected: {' vs. '.join(distinct_vals)}. Both testimonies preserved."
            score = 0.35
            for c in slot_claims:
                c["epistemic_status"] = "disputed"
                update_claim_status(c["claim_id"], "disputed")
        else:
            slot_status = "partial"
            val_display = slot_claims[0].get("normalized_value") or slot_claims[0]["value"]
            summary = f"Single-witness account ('{val_display}') — needs a second relative to corroborate."
            score = 0.6

        slots_out.append({
            "slot": slot_key,
            "label": slot_label,
            "status": slot_status,
            "summary": summary,
            "claims": slot_claims,
            "resolved_interval": None,
            "agreement_score": score,
        })

    # Also include any extra slots (e.g. cultural_anchor) if present
    tracked_keys = {k for k, _ in TRACKED_SLOTS}
    for extra_slot, slot_claims in by_slot.items():
        if extra_slot in tracked_keys:
            continue
        slots_out.append({
            "slot": extra_slot,
            "label": extra_slot.replace("_", " ").title(),
            "status": "partial",
            "summary": f"{len(slot_claims)} supporting cultural/contextual note(s).",
            "claims": slot_claims,
            "resolved_interval": None,
            "agreement_score": 0.7,
        })

    # Compute transparent composite Evidence Audit Score (0–100)
    total_tracked = len(TRACKED_SLOTS)
    coverage_ratio = (total_tracked - missing_count) / total_tracked
    verified_bonus = sum(1 for c in claims if c.get("human_verified")) * 3
    dispute_penalty = disputed_count * 9
    raw_score = (coverage_ratio * 65) + (corroborated_count * 12) + verified_bonus - dispute_penalty
    evidence_score = 0 if len(claims) == 0 else max(12, min(100, int(round(raw_score))))

    # Regenerate information-gain follow-up questions
    questions = generate_next_questions(event_id, slots_out, claims) if claims else []
    replace_questions(event_id, questions)
    all_questions = list_questions(event_id)

    ev_meta = get_event(event_id)
    ev_title = ev_meta["title"] if ev_meta else (EVENT_TITLE if event_id == EVENT_ID else f"Family Event {event_id}")
    ev_title_te = ev_meta["title_te"] if ev_meta else (EVENT_TITLE_TE if event_id == EVENT_ID else "")
    is_sample = ev_meta["is_sample"] if ev_meta else (event_id == EVENT_ID)

    if len(claims) == 0:
        summary = "No memories recorded for this event yet! Click 'Share My Memory' or 'Upload Audio' to add the first family witness."
    else:
        summary = (
            f"Synthesized {len(claims)} atomic claims from {len(witness_ids)} family witnesses. "
            f"{corroborated_count} corroborated · {disputed_count} disputed · "
            f"{missing_count} missing-memory gap(s)."
        )

    return {
        "event_id": event_id,
        "title": ev_title,
        "title_te": ev_title_te,
        "is_sample": is_sample,
        "summary": summary,
        "witness_count": len(witness_ids),
        "total_claims": len(claims),
        "corroborated_count": corroborated_count,
        "disputed_count": disputed_count,
        "inferred_count": inferred_count,
        "missing_count": missing_count,
        "evidence_score": evidence_score,
        "resolved_year_window": resolved_window,
        "year_resolution_explanation": year_explanation,
        "slots": slots_out,
        "timeline_bars": timeline_bars,
        "next_questions": all_questions,
        "entity_links": entity_links,
    }
