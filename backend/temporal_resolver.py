"""Temporal Anchor Algebra — AATHMIYA's signature relative-date resolver.

In oral histories, elders rarely cite exact Gregorian years. Instead they anchor
memories to school grades ("నాకు 4వ తరగతి" / "Class 4"), historical events
("గోదావరి వరదలు తర్వాత" / "after Godavari floods"), or family milestones
("పెళ్ళైన రెండో ఏడాది"). This module converts both explicit years and relative
anchors into auditable [min_year, max_year] intervals and computes intersections.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

# Known regional historical anchors (Andhra Pradesh / Telangana / India)
HISTORICAL_ANCHORS: List[Tuple[List[str], int, str]] = [
    (["గోదావరి వరదలు", "godavari floods", "1986 floods", "వరదలు వచ్చిన"], 1986, "1986 Godavari Floods"),
    (["ఇందిరా గాంధీ", "indira gandhi"], 1984, "1984 Indira Gandhi assassination"),
    (["ఎమర్జెన్సీ", "emergency"], 1975, "1975 Emergency"),
    (["దివిసీమ తుఫాను", "diviseema cyclone", "1977 cyclone"], 1977, "1977 Diviseema Cyclone"),
    (["1990 cyclone", "1990 తుఫాను"], 1990, "1990 AP Cyclone"),
    (["ntr", "ఎన్టీఆర్", "తెలుగుదేశం", "tdp"], 1983, "1983 NTR government formation"),
]

# Telugu numerals -> Arabic digits
TELUGU_DIGITS = str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789")


def _normalize_digits(text: str) -> str:
    return text.translate(TELUGU_DIGITS)


def parse_year_interval(
    text: str,
    speaker_birth_year: Optional[int] = None,
) -> Optional[Dict]:
    """Extract a year interval [min_year, max_year] with transparent derivation.

    Returns dict: {year_range: [lo, hi], label: str, kind: 'direct'|'inferred', derivation: str}
    """
    norm = _normalize_digits(text)
    low = norm.lower()

    # 1. Historical event anchor WITH explicit modifier ("after 1986 Godavari floods")
    # Checked before bare 4-digit year so relative flood phrasing isn't collapsed to a point year.
    for keywords, anchor_year, label in HISTORICAL_ANCHORS:
        if any(kw in low for kw in keywords):
            if any(w in low for w in ["తర్వాత", "తరువాత", "after", "next year", "మరుసటి"]):
                return {
                    "year_range": [anchor_year, anchor_year + 1],
                    "label": f"After {label} ({anchor_year}–{anchor_year+1})",
                    "kind": "inferred",
                    "derivation": f"Historical anchor '{label}' ({anchor_year}) + 'after' modifier ⇒ [{anchor_year}, {anchor_year+1}].",
                }
            if any(w in low for w in ["ముందు", "before"]):
                return {
                    "year_range": [anchor_year - 1, anchor_year],
                    "label": f"Before {label} ({anchor_year-1}–{anchor_year})",
                    "kind": "inferred",
                    "derivation": f"Historical anchor '{label}' ({anchor_year}) + 'before' modifier ⇒ [{anchor_year-1}, {anchor_year}].",
                }
            return {
                "year_range": [anchor_year, anchor_year],
                "label": f"During {label} ({anchor_year})",
                "kind": "inferred",
                "derivation": f"Historical anchor '{label}' pins event to [{anchor_year}, {anchor_year}].",
            }

    # 2. Explicit 4-digit year (uses digit boundary so Telugu agglutinative suffixes like "1985లో" match!)
    years = [int(y) for y in re.findall(r"(?<!\d)(19[2-9]\d|20[0-2]\d)(?!\d)", norm)]
    if years:
        y = years[0]
        # Check for approximate qualifiers ("సుమారు", "around", "about", "దాదాపు")
        approx = any(k in low for k in ["సుమారు", "దాదాపు", "around", "about", "approx", "maybe", "బహుశా"])
        if approx:
            return {
                "year_range": [y - 1, y + 1],
                "label": f"~{y}",
                "kind": "inferred",
                "derivation": f"Explicit approximate year '{y}' widened to ±1 year [{y-1}, {y+1}].",
            }
        return {
            "year_range": [y, y],
            "label": str(y),
            "kind": "direct",
            "derivation": f"Directly stated year {y} in testimony.",
        }

    # 3. School class anchor ("4th class", "Class 4", "4వ తరగతి", "నాలుగో తరగతి")
    grade_map = {
        "ఒకటో": 1, "మొదటి": 1, "1వ": 1,
        "రెండో": 2, "రెండవ": 2, "2వ": 2,
        "మూడో": 3, "మూడవ": 3, "3వ": 3,
        "నాలుగో": 4, "నాలుగవ": 4, "4వ": 4,
        "ఐదో": 5, "ఐదవ": 5, "5వ": 5,
        "ఆరో": 6, "ఆరవ": 6, "6వ": 6,
        "ఏడో": 7, "ఏడవ": 7, "7వ": 7,
        "ఎనిమిదో": 8, "ఎనిమిదవ": 8, "8వ": 8,
        "తొమ్మిదో": 9, "తొమ్మిదవ": 9, "9వ": 9,
        "పదో": 10, "పదవ": 10, "10వ": 10,
    }
    grade: Optional[int] = None
    m = re.search(r"(?:class|grade|std)\s*(\d{1,2})|(\d{1,2})(?:th|st|nd|rd)\s*(?:class|grade|standard)", low)
    if m:
        grade = int(m.group(1) or m.group(2))
    else:
        for te_word, g_val in grade_map.items():
            if te_word in low and ("తరగతి" in low or "క్లాస్" in low or te_word.endswith("వ")):
                grade = g_val
                break

    if grade is not None and 1 <= grade <= 12:
        if speaker_birth_year:
            # In India, Class g typically spans age (g + 5) to (g + 6)
            lo = speaker_birth_year + grade + 5
            hi = speaker_birth_year + grade + 6
            return {
                "year_range": [lo, hi],
                "label": f"Class {grade} ({lo}–{hi})",
                "kind": "inferred",
                "derivation": (
                    f"Temporal Anchor Algebra: speaker birth_year ({speaker_birth_year}) "
                    f"+ Class {grade} (typical age {grade+5}–{grade+6}) ⇒ [{lo}, {hi}]."
                ),
            }
        return {
            "year_range": None,
            "label": f"Class {grade} (birth year needed)",
            "kind": "inferred",
            "derivation": f"Relative school-grade anchor 'Class {grade}' detected, needs speaker birth year to bound calendar year.",
        }

    return None


def reconcile_year_intervals(
    entries: List[Tuple[str, List[int], str]]
) -> Dict:
    """Given list of (speaker_name, [lo, hi], label), compute overlap, conflicts, and best window.

    Uses interval intersection & max-clique overlap (Marzullo's algorithm style)
    so a single outlier doesn't destroy consensus among other witnesses.
    """
    valid = [(spk, rng, lbl) for spk, rng, lbl in entries if rng and len(rng) == 2]
    if not valid:
        return {
            "status": "missing",
            "resolved_window": None,
            "explanation": "No resolvable year or temporal anchor provided yet.",
            "agreement_score": 0.0,
        }

    # Check exact intersection of all intervals
    full_lo = max(r[0] for _, r, _ in valid)
    full_hi = min(r[1] for _, r, _ in valid)
    if full_lo <= full_hi:
        return {
            "status": "corroborated" if len(valid) >= 2 else "partial",
            "resolved_window": [full_lo, full_hi],
            "explanation": (
                f"All {len(valid)} witness intervals overlap on "
                f"{full_lo if full_lo == full_hi else f'{full_lo}–{full_hi}'}."
            ),
            "agreement_score": 1.0 if len(valid) >= 2 else 0.55,
        }

    # Partial consensus sweep (find year(s) supported by the most witnesses)
    min_y = min(r[0] for _, r, _ in valid)
    max_y = max(r[1] for _, r, _ in valid)
    best_support = 0
    best_years: List[int] = []
    for y in range(min_y, max_y + 1):
        support = sum(1 for _, (lo, hi), _ in valid if lo <= y <= hi)
        if support > best_support:
            best_support = support
            best_years = [y]
        elif support == best_support:
            best_years.append(y)

    # Identify supporters vs outliers for the max-support window
    win_lo, win_hi = min(best_years), max(best_years)
    supporters = [spk for spk, (lo, hi), _ in valid if not (hi < win_lo or lo > win_hi)]
    outliers = [f"{spk} ({lbl})" for spk, (lo, hi), lbl in valid if (hi < win_lo or lo > win_hi)]

    if best_support >= 2:
        win_txt = str(win_lo) if win_lo == win_hi else f"{win_lo}–{win_hi}"
        explanation = (
            f"DISPUTED ({min_y}–{max_y} span): {', '.join(supporters)} overlap on {win_txt}, "
            f"while {', '.join(outliers)} places it earlier/later. "
            f"AATHMIYA refuses to overwrite minority testimony without primary evidence."
        )
        score = round(best_support / len(valid), 2)
    else:
        explanation = (
            f"DISPUTED: No two witnesses overlap across {min_y}–{max_y}. "
            f"External anchor (e.g., school record, flood, or wedding year) needed."
        )
        score = 0.2

    return {
        "status": "disputed",
        "resolved_window": [win_lo, win_hi] if best_support >= 2 else [min_y, max_y],
        "explanation": explanation,
        "agreement_score": score,
        "span": [min_y, max_y],
        "max_support": best_support,
        "total_witnesses": len(valid),
    }
