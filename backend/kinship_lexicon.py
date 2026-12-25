"""Telugu Kinship, Place-Alias, and Cultural Context Engine.

Preserves original Telugu expressions alongside transliteration, normalized
canonical entities, and regional cultural glosses so cross-witness matching
understands when relatives refer to the same person or place differently.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

# Canonical places with historical/regional Telugu & colloquial aliases
PLACE_ALIASES: List[Dict] = [
    {
        "canonical_name": "Vijayawada",
        "surface_forms": ["విజయవాడ", "విజయవాడకు", "బెజవాడ", "బెజవాడకు", "bezawada", "vijayawada", "vja"],
        "transliteration": "Vijayawada / Bezawada",
        "english_meaning": "Vijayawada (Krishna district, Andhra Pradesh)",
        "cultural_note": "Older generations frequently use the historical name 'Bezawada' (బెజవాడ) interchangeably with 'Vijayawada'.",
    },
    {
        "canonical_name": "Tenali",
        "surface_forms": ["తెనాలి", "tenali", "ఆంధ్ర ప్యారిస్"],
        "transliteration": "Tenali",
        "english_meaning": "Tenali town (Guntur region, Andhra Pradesh)",
        "cultural_note": "Often referred to culturally as 'Andhra Paris' for its theatre, literature, and cinema history.",
    },
    {
        "canonical_name": "Guntur",
        "surface_forms": ["గుంటూరు", "guntur"],
        "transliteration": "Guntur",
        "english_meaning": "Guntur (Andhra Pradesh)",
        "cultural_note": "Historic agricultural & chili/cotton trade hub; many coastal AP families migrated along the Guntur–Vijayawada corridor.",
    },
    {
        "canonical_name": "Kanchikacherla",
        "surface_forms": ["కంచికచర్ల", "kanchikacherla"],
        "transliteration": "Kanchikacherla",
        "english_meaning": "Kanchikacherla village (Krishna district, AP)",
        "cultural_note": "Ancestral village context often linked to Krishna canal farming and rural joint families.",
    },
    {
        "canonical_name": "Machilipatnam",
        "surface_forms": ["మచిలీపట్నం", "బందరు", "bandaru", "bandar", "machilipatnam"],
        "transliteration": "Machilipatnam / Bandar",
        "english_meaning": "Machilipatnam coastal town (Krishna district, AP)",
        "cultural_note": "Elders commonly call Machilipatnam 'Bandar' (బందరు), reflecting its historic port identity.",
    },
    {
        "canonical_name": "Hyderabad",
        "surface_forms": ["హైదరాబాద్", "భాగ్యనగరం", "hyderabad", "hyd"],
        "transliteration": "Hyderabad / Bhagyanagaram",
        "english_meaning": "Hyderabad (Telangana)",
        "cultural_note": "Migration hub from the 1990s onward for education and salaried employment.",
    },
    {
        "canonical_name": "Rajahmundry",
        "surface_forms": ["రాజమండ్రి", "రాజమహేంద్రవరం", "rajahmundry", "rajamahendravaram"],
        "transliteration": "Rajahmundry / Rajamahendravaram",
        "english_meaning": "Rajamahendravaram (East Godavari, AP)",
        "cultural_note": "Both colonial name 'Rajahmundry' and traditional/official 'Rajamahendravaram' refer to the same city.",
    },
    {
        "canonical_name": "Eluru",
        "surface_forms": ["ఏలూరు", "eluru"],
        "transliteration": "Eluru",
        "english_meaning": "Eluru (West Godavari, AP)",
        "cultural_note": "Canal-connected trading town known for carpets and agriculture.",
    },
]

# Telugu kinship terms — preserves exact social nuance rather than flattening to "uncle"/"aunt"
KINSHIP_TERMS: List[Dict] = [
    {
        "canonical_name": "Paternal Grandfather / Maternal Grandfather",
        "surface_forms": ["తాతయ్య", "తాతగారు", "tatayya", "thatha"],
        "transliteration": "Tatayya / Thatha-garu",
        "english_meaning": "Grandfather (respectful; lineage must be disambiguated)",
        "cultural_note": "Telugu uses 'Tatayya' for both maternal and paternal grandfathers; verify lineage before merging entities.",
    },
    {
        "canonical_name": "Maternal Grandmother",
        "surface_forms": ["అమ్మమ్మ", "ammamma"],
        "transliteration": "Ammamma",
        "english_meaning": "Mother's mother (maternal grandmother)",
        "cultural_note": "Distinct from 'Nanamma' (father's mother). Crucial for preserving which side of the family an event occurred on.",
    },
    {
        "canonical_name": "Paternal Grandmother",
        "surface_forms": ["నానమ్మ", "nanamma"],
        "transliteration": "Nanamma",
        "english_meaning": "Father's mother (paternal grandmother)",
        "cultural_note": "Distinct from 'Ammamma' (maternal grandmother).",
    },
    {
        "canonical_name": "Maternal Uncle (Pedda Mamayya)",
        "surface_forms": ["పెద్ద మామయ్య", "మామయ్య", "pedda mamayya", "mamayya", "mama"],
        "transliteration": "Pedda Mamayya / Mamayya",
        "english_meaning": "Mother's elder brother (maternal uncle)",
        "cultural_note": "In Telugu families, 'Mamayya' holds ritual and decision-making responsibility during migrations, marriages, and property shifts.",
    },
    {
        "canonical_name": "Paternal Elder Uncle",
        "surface_forms": ["పెదనాన్న", "పెద్దనాన్న", "pedananna", "peddananna"],
        "transliteration": "Pedananna",
        "english_meaning": "Father's elder brother (paternal elder uncle)",
        "cultural_note": "Often addressed like a senior father figure in joint households; distinct from 'Babai' (younger) and 'Mamayya' (maternal).",
    },
    {
        "canonical_name": "Paternal Younger Uncle",
        "surface_forms": ["బాబాయి", "చిన్నాన్న", "babai", "chinnanna"],
        "transliteration": "Babai / Chinnanna",
        "english_meaning": "Father's younger brother",
        "cultural_note": "English flattens Pedananna, Babai, and Mamayya into 'Uncle' — AATHMIYA preserves the exact kinship role.",
    },
    {
        "canonical_name": "Paternal Aunt",
        "surface_forms": ["అత్తయ్య", "మేనత్త", "attayya", "menatha"],
        "transliteration": "Attayya / Menatha",
        "english_meaning": "Father's sister (also term for mother-in-law)",
        "cultural_note": "Context check required: 'Attayya' can mean father's sister OR mother-in-law depending on who is speaking.",
    },
    {
        "canonical_name": "Elder Sister / Aunt (Peddamma)",
        "surface_forms": ["పెద్దమ్మ", "peddamma"],
        "transliteration": "Peddamma",
        "english_meaning": "Mother's elder sister OR father's elder brother's wife",
        "cultural_note": "Same honorific maps to two possible relationships; AATHMIYA flags this for human confirmation.",
    },
    {
        "canonical_name": "Ancestor Name: Subbarao Garu",
        "surface_forms": ["సుబ్బారావు", "సుబ్బులు", "సుబ్బారావు గారు", "subbarao", "subbulu"],
        "transliteration": "Subbarao garu / Subbulu",
        "english_meaning": "Possible nickname/honorific match: Subbarao",
        "cultural_note": "Telugu elders frequently shorten names affectionately (e.g., Subbarao → Subbulu). Proposed link requires family confirmation.",
    },
]

# Cultural & historical anchor terms common in Andhra/Telangana oral histories
CULTURAL_TERMS: List[Dict] = [
    {
        "canonical_name": "Godavari Floods (1986)",
        "surface_forms": ["గోదావరి వరదలు", "వరదలు", "godavari floods", "1986 floods"],
        "transliteration": "Godavari Varadalu",
        "english_meaning": "Major 1986 Godavari River floods",
        "cultural_note": "Well-documented historic disaster in Andhra Pradesh (August 1986) — strong external temporal anchor!",
        "anchor_year": 1986,
    },
    {
        "canonical_name": "Sankranti Harvest Festival",
        "surface_forms": ["సంక్రాంతి", "భోగి", "sankranti", "bhogi"],
        "transliteration": "Sankranti / Bhogi",
        "english_meaning": "Mid-January harvest festival (Jan 13–15)",
        "cultural_note": "Helps narrow vague event dates to January of the referenced year.",
        "month_hint": "January",
    },
    {
        "canonical_name": "Ugadi New Year",
        "surface_forms": ["ఉగాది", "ugadi"],
        "transliteration": "Ugadi",
        "english_meaning": "Telugu lunar New Year (March–April)",
        "cultural_note": "Helps narrow event timing to March/April of the referenced year.",
        "month_hint": "March–April",
    },
    {
        "canonical_name": "Penchutunnaru / Lease Farming (Koulu)",
        "surface_forms": ["కౌలు", "వ్యవసాయం", "పొలం", "koulu", "farming", "field"],
        "transliteration": "Koulu / Vyavasayam",
        "english_meaning": "Tenant farming / agricultural land livelihood",
        "cultural_note": "Economic cue frequently tied to rural-to-urban family migration decisions in coastal AP.",
    },
    {
        "canonical_name": "Kanaka Durga Temple",
        "surface_forms": ["కనకదుర్గ", "దుర్గమ్మ", "kanaka durga", "durgamma"],
        "transliteration": "Kanaka Durga / Durgamma",
        "english_meaning": "Sri Kanaka Durga Temple (Vijayawada landmark)",
        "cultural_note": "Cultural landmark strongly associated with Vijayawada (Bezawada) Indrakeeladri hill.",
    },
    {
        "canonical_name": "Panchangam / Tithi Record",
        "surface_forms": ["పంచాంగం", "తిథి", "panchangam", "tithi"],
        "transliteration": "Panchangam / Tithi",
        "english_meaning": "Traditional lunar almanac date",
        "cultural_note": "Families often remember births/moves by lunar year name (e.g. Prabhava, Vibhava) rather than Gregorian year.",
    },
]


def normalize_place(text: str) -> Tuple[str, str]:
    """Return (canonical_place, matched_surface) if a known Telugu/regional place appears."""
    low = text.lower()
    for entry in PLACE_ALIASES:
        for surface in entry["surface_forms"]:
            if surface.lower() in low:
                return entry["canonical_name"], surface
    return "", ""


def extract_entity_mentions(text: str, speaker_name: str) -> List[Dict]:
    """Scan a transcript for place aliases, kinship terms, and cultural anchors."""
    low = text.lower()
    hits: List[Dict] = []
    seen = set()

    for category, dataset in [
        ("place", PLACE_ALIASES),
        ("kinship", KINSHIP_TERMS),
        ("cultural_term", CULTURAL_TERMS),
    ]:
        for entry in dataset:
            matched_surface = None
            for sf in entry["surface_forms"]:
                if sf.lower() in low:
                    matched_surface = sf
                    break
            if matched_surface:
                key = (category, entry["canonical_name"])
                if key in seen:
                    continue
                seen.add(key)
                # Slightly lower confidence for ambiguous kinship / nickname terms
                conf = 0.72 if entry["canonical_name"].startswith("Ancestor Name") or category == "kinship" else 0.91
                hits.append({
                    "canonical_name": entry["canonical_name"],
                    "canonical_type": category,
                    "surface_form": matched_surface,
                    "transliteration": entry["transliteration"],
                    "english_meaning": entry["english_meaning"],
                    "cultural_note": entry["cultural_note"],
                    "source_speaker": speaker_name,
                    "confidence": conf,
                })
    return hits
