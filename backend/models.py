from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class EpistemicStatus(str, Enum):
    DIRECT = "direct"              # Directly stated in transcript/audio
    INFERRED = "inferred"          # Derived via temporal algebra or alias match
    CORROBORATED = "corroborated"  # Supported by 2+ independent witnesses
    DISPUTED = "disputed"          # Conflicts with another witness on same slot
    UNKNOWN = "unknown"            # Detected gap with no witness evidence


class ClaimType(str, Enum):
    DATE = "date"
    RELATIVE_DATE = "relative_date"
    LOCATION = "location"
    REASON = "reason"
    PERSON = "person"
    KINSHIP = "kinship"
    TRADITION = "tradition"
    OCCUPATION = "occupation"
    EVENT_DETAIL = "event_detail"


class SpeakerProfile(BaseModel):
    speaker_id: str
    display_name: str
    telugu_label: str
    relation: str
    birth_year: Optional[int] = None
    role_note: str = ""
    color: str = "#9a3412"


class TranscriptSegment(BaseModel):
    start_time: float
    end_time: float
    text: str
    language: str = "te-IN"
    translation_en: Optional[str] = None


class InterviewCreate(BaseModel):
    speaker_id: str
    title: str
    language: str = "te-IN"
    transcript: str
    translation_en: Optional[str] = None
    source_audio: Optional[str] = None
    segments: List[TranscriptSegment] = Field(default_factory=list)
    mode: str = "transcribe"
    event_id: Optional[str] = "E001"


class Claim(BaseModel):
    claim_id: str
    interview_id: str
    speaker_id: str
    speaker_name: str
    event_id: str
    event_title: str
    claim_type: ClaimType
    slot: str  # e.g. "move_year", "origin_place", "destination_place", "move_reason", "house_type"
    value: str
    normalized_value: Optional[str] = None
    original_text: str
    english_gloss: str
    language: str = "te-IN"
    source_audio: Optional[str] = None
    start_time: float = 0.0
    end_time: float = 0.0
    epistemic_status: EpistemicStatus = EpistemicStatus.DIRECT
    confidence: float = 0.8
    derivation_note: Optional[str] = None
    year_range: Optional[List[int]] = None  # [min_year, max_year]
    human_verified: bool = False
    human_note: Optional[str] = None


class EntityLink(BaseModel):
    link_id: str
    canonical_name: str
    canonical_type: str  # "person" | "place" | "kinship" | "cultural_term"
    surface_form: str
    transliteration: str
    english_meaning: str
    cultural_note: str
    source_speakers: List[str] = Field(default_factory=list)
    confidence: float = 0.85
    status: str = "proposed"  # "proposed" | "confirmed" | "rejected"


class SlotComparison(BaseModel):
    slot: str
    label: str
    status: str  # "corroborated" | "disputed" | "partial" | "missing"
    summary: str
    claims: List[Claim] = Field(default_factory=list)
    resolved_interval: Optional[List[int]] = None
    agreement_score: float = 0.0


class FollowUpQuestion(BaseModel):
    question_id: str
    event_id: str
    target_slot: str
    priority_score: float  # 0.0 - 1.0 information gain estimate
    uncertainty_reason: str
    recommended_witness_id: str
    recommended_witness_name: str
    why_this_witness: str
    question_te: str
    question_en: str
    status: str = "open"  # "open" | "answered"


class EventDossier(BaseModel):
    event_id: str
    title: str
    title_te: str
    summary: str
    witness_count: int
    total_claims: int
    corroborated_count: int
    disputed_count: int
    inferred_count: int
    missing_count: int
    evidence_score: int  # 0-100 composite audit score
    resolved_year_window: Optional[List[int]] = None
    year_resolution_explanation: Optional[str] = None
    slots: List[SlotComparison] = Field(default_factory=list)
    timeline_bars: List[Dict] = Field(default_factory=list)
    next_questions: List[FollowUpQuestion] = Field(default_factory=list)
    entity_links: List[EntityLink] = Field(default_factory=list)


class VerifyClaimRequest(BaseModel):
    human_verified: bool
    human_note: Optional[str] = None


class ReviewEntityLinkRequest(BaseModel):
    status: str  # "confirmed" | "rejected" | "proposed"


class TranslateRequest(BaseModel):
    text: str
    source_language_code: str = "te-IN"
    target_language_code: str = "en-IN"
    mode: str = "conversational"  # "conversational" (mayura:v1) | "formal" (sarvam-translate:v1)


class TTSRequest(BaseModel):
    text: str
    language_code: str = "te-IN"
    speaker: Optional[str] = None


class QuickAnswerRequest(BaseModel):
    question_id: str
    speaker_id: str
    transcript: str
    language: str = "te-IN"
    translation_en: Optional[str] = None
    event_id: Optional[str] = "E001"


class CreateEventRequest(BaseModel):
    title: str
    title_te: Optional[str] = ""
    description: Optional[str] = ""


class RegisterRequest(BaseModel):
    display_name: str
    email: str
    password: str
    telugu_label: Optional[str] = ""
    relation: Optional[str] = "Family Member"
    birth_year: Optional[int] = None
    allow_ai_processing: bool = True
    family_name: Optional[str] = ""     # Start a brand-new private family space
    invite_code: Optional[str] = ""     # OR join an existing family (e.g., DEMO-87 or AATH-XXXX)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    display_name: Optional[str] = None
    telugu_label: Optional[str] = None
    relation: Optional[str] = None
    birth_year: Optional[int] = None
    bio: Optional[str] = None
    allow_ai_processing: Optional[bool] = None


class RoleUpdateRequest(BaseModel):
    role: str  # "admin" | "member"
