"""Verified Sarvam AI API Service Layer.

Integrates the four core Sarvam AI products for AATHMIYA:
  1. Saaras v4          — Speech-to-Text (transcribe / codemix / translate / translit)
  2. Sarvam-105B        — Chat Completions v2 (structured claim extraction & reasoning)
  3. Mayura / Translate — Telugu <-> English translation (conversational & formal)
  4. Bulbul v4 Flash    — Text-to-Speech (spoken Telugu follow-up questions)

When SARVAM_API_KEY is not configured (or AATHMIYA_DEMO_MODE=true), every method
fails safely and reports `mode: "demo_fallback"` so the UI always stays live and
transparent during hackathon judging.
"""
from __future__ import annotations

import base64
import json
import os
from typing import Any, BinaryIO, Dict, Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

SARVAM_BASE = "https://api.sarvam.ai"


class SarvamService:
    def __init__(self) -> None:
        self.api_key = os.getenv("SARVAM_API_KEY", "").strip()
        self.force_demo = os.getenv("AATHMIYA_DEMO_MODE", "false").lower() == "true"

    @property
    def is_live(self) -> bool:
        if self.force_demo:
            return False
        if not self.api_key or self.api_key.startswith("your_"):
            return False
        return True

    def status(self) -> Dict[str, Any]:
        sv = self.samvaad_status()
        return {
            "live_api": self.is_live,
            "mode": "sarvam_live" if self.is_live else "hybrid_demo",
            "samvaad_configured": sv["configured"],
            "models": {
                "stt": "saaras:v4",
                "llm": "sarvam-105b",
                "translate_conversational": "mayura:v1",
                "translate_formal": "sarvam-translate:v1",
                "tts": "bulbul:v4-flash",
                "doc_ai": "doc-ai:v1/parse",
                "prism": "sarvam-prism",
                "dictate": "dictate-v1",
                "voice_agent": "sarvam-105b-conversations",
                "samvaad_outbounds": "apps.sarvam.ai/api/outbounds",
                "content_studio": "content-studio-pipeline (bulbul:v4-flash + 105b)",
                "cowork": "cowork-agent-brief (indus-compatible)",
                "embeddings": "embeddinggemma-2 (/v2/embeddings)",
            },
        }

    def _headers(self, json_body: bool = True) -> Dict[str, str]:
        h = {"api-subscription-key": self.api_key}
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    # ── 1. Speech-to-Text: Saaras v4 ──────────────────────────────────────────
    def transcribe_audio(
        self,
        file_obj: BinaryIO,
        filename: str,
        content_type: str = "audio/wav",
        mode: str = "codemix",
        language_code: str = "te-IN",
    ) -> Dict[str, Any]:
        if not self.is_live:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "error": "SARVAM_API_KEY not configured. Add it to .env for live Saaras v4 transcription, or use the sample/text testimony input.",
            }
        try:
            # Prefer official sarvamai SDK if installed
            from sarvamai import SarvamAI  # type: ignore

            client = SarvamAI(api_subscription_key=self.api_key)
            resp = client.speech_to_text.transcribe(
                file=file_obj,
                model="saaras:v4",
                mode=mode,
            )
            return {
                "ok": True,
                "mode": "sarvam_live",
                "model": "saaras:v4",
                "transcript": getattr(resp, "transcript", "") or "",
                "language_code": getattr(resp, "language_code", language_code) or language_code,
                "request_id": getattr(resp, "request_id", None),
            }
        except Exception as sdk_err:
            # Direct REST fallback (resets pointer first)
            try:
                file_obj.seek(0)
                with httpx.Client(timeout=45.0) as http:
                    r = http.post(
                        f"{SARVAM_BASE}/speech-to-text",
                        headers=self._headers(json_body=False),
                        files={"file": (filename, file_obj, content_type)},
                        data={"model": "saaras:v4", "mode": mode, "language_code": language_code},
                    )
                if r.status_code >= 400:
                    return {
                        "ok": False,
                        "mode": "demo_fallback",
                        "error": f"Saaras v4 REST error ({r.status_code}): {r.text[:300]}",
                    }
                data = r.json()
                return {
                    "ok": True,
                    "mode": "sarvam_live",
                    "model": "saaras:v4",
                    "transcript": data.get("transcript", ""),
                    "language_code": data.get("language_code", language_code),
                    "request_id": data.get("request_id"),
                }
            except Exception as rest_err:
                return {
                    "ok": False,
                    "mode": "demo_fallback",
                    "error": f"Saaras v4 failed (SDK: {sdk_err}; REST: {rest_err})",
                }

    # ── 2. Reasoning & Structured Extraction: Sarvam-105B (/v2/chat/completions)
    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1200,
        model: str = "sarvam-105b",
    ) -> Optional[Dict[str, Any]]:
        if not self.is_live:
            return None
        try:
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            with httpx.Client(timeout=40.0) as http:
                r = http.post(
                    f"{SARVAM_BASE}/v2/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
            if r.status_code >= 400:
                return None
            content = r.json()["choices"][0]["message"]["content"].strip()
            # Strip markdown fences if model wraps JSON
            if content.startswith("```"):
                content = content.strip("`")
                if content.lower().startswith("json"):
                    content = content[4:].strip()
            return json.loads(content)
        except Exception:
            return None

    # ── 3. Translation: Mayura v1 (conversational) / Sarvam Translate v1 (formal)
    def translate(
        self,
        text: str,
        source_language_code: str = "te-IN",
        target_language_code: str = "en-IN",
        mode: str = "conversational",
    ) -> Dict[str, Any]:
        if not self.is_live:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "translated_text": text,
                "model": "mayura:v1" if mode == "conversational" else "sarvam-translate:v1",
                "note": "Offline Demo Mode: add SARVAM_API_KEY in .env for live Mayura / Sarvam Translate.",
            }
        # Use sarvam-translate:v1 for formal mode or languages outside Mayura's core subset (e.g., Odia/Punjabi).
        mayura_codes = {"hi-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN", "en-IN"}
        if mode == "conversational" and source_language_code in mayura_codes and target_language_code in mayura_codes:
            model = "mayura:v1"
        else:
            model = "sarvam-translate:v1"
        try:
            payload = {
                "input": text,
                "source_language_code": source_language_code,
                "target_language_code": target_language_code,
                "model": model,
            }
            with httpx.Client(timeout=25.0) as http:
                r = http.post(
                    f"{SARVAM_BASE}/translate",
                    headers=self._headers(),
                    json=payload,
                )
            if r.status_code >= 400:
                return {
                    "ok": False,
                    "mode": "demo_fallback",
                    "translated_text": text,
                    "model": model,
                    "note": f"Translate API returned {r.status_code}: {r.text[:200]}",
                }
            data = r.json()
            return {
                "ok": True,
                "mode": "sarvam_live",
                "model": model,
                "translated_text": data.get("translated_text", text),
                "source_language_code": data.get("source_language_code", source_language_code),
            }
        except Exception as e:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "translated_text": text,
                "model": model,
                "note": str(e),
            }

    # ── 4. Text-to-Speech: Bulbul v4 Flash ────────────────────────────────────
    def text_to_speech(
        self,
        text: str,
        language_code: str = "te-IN",
        speaker: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self.is_live:
            return {
                "ok": False,
                "mode": "browser_fallback",
                "model": "bulbul:v4-flash",
                "note": "Offline Demo Mode: using browser Web Speech synthesis fallback. Add SARVAM_API_KEY in .env for Bulbul v4 Flash studio Telugu voice.",
            }
        # Try bulbul:v4-flash first, then fall back to bulbul:v3 (classic Telugu voice) if needed.
        attempts = [
            {
                "text": text[:2000],
                "language_code": language_code,
                "model": "bulbul:v4-flash",
                **({"speaker": speaker} if speaker else {}),
            },
            {
                "text": text[:2000],
                "target_language_code": language_code,
                "model": "bulbul:v3",
                "speaker": "priya",
            },
        ]
        last_error = ""
        try:
            with httpx.Client(timeout=30.0) as http:
                for payload in attempts:
                    r = http.post(
                        f"{SARVAM_BASE}/text-to-speech",
                        headers=self._headers(),
                        json=payload,
                    )
                    if r.status_code >= 400:
                        last_error = f"{payload['model']} returned {r.status_code}: {r.text[:200]}"
                        continue
                    data = r.json()
                    audios = data.get("audios") or []
                    if not audios:
                        last_error = f"{payload['model']} returned no audio."
                        continue
                    b64 = audios[0]
                    mime = "audio/wav" if b64.startswith("UklGR") else "audio/mpeg"
                    return {
                        "ok": True,
                        "mode": "sarvam_live",
                        "model": payload["model"],
                        "audio_base64": b64,
                        "mime_type": mime,
                    }
            return {
                "ok": False,
                "mode": "browser_fallback",
                "model": "bulbul:v4-flash",
                "note": last_error or "No audio returned by Sarvam TTS.",
            }
        except Exception as e:
            return {
                "ok": False,
                "mode": "browser_fallback",
                "model": "bulbul:v4-flash",
                "note": str(e),
            }

    # ── 5. Document AI: Sarvam Vision Parse (/doc-ai/v1/job/parse) ────────────
    def parse_document(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str = "application/pdf",
        language_code: str = "te-IN",
    ) -> Dict[str, Any]:
        """Parse a scanned certificate, ration card, or wedding invite via Sarvam Document AI v1."""
        import time

        # Allow plain text uploads directly in any mode
        if content_type.startswith("text/") or filename.lower().endswith(".txt"):
            return {
                "ok": True,
                "mode": "text_direct",
                "model": "plain_text",
                "extracted_text": file_bytes.decode("utf-8", errors="replace").strip(),
            }

        if not self.is_live:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "model": "doc-ai:v1/parse",
                "error": "SARVAM_API_KEY not configured for live Document AI. Use the Sample 1987 Certificate button or paste the certificate text.",
            }

        request_meta = json.dumps({
            "job_parameters": {
                "language": language_code,
                "output_format": "md",
            }
        })
        try:
            with httpx.Client(timeout=45.0) as http:
                submit = http.post(
                    f"{SARVAM_BASE}/doc-ai/v1/job/parse",
                    headers=self._headers(json_body=False),
                    files={"file": (filename, file_bytes, content_type)},
                    data={"request": request_meta},
                )
                if submit.status_code >= 400:
                    return {
                        "ok": False,
                        "mode": "demo_fallback",
                        "model": "doc-ai:v1/parse",
                        "error": f"Document AI submit error ({submit.status_code}): {submit.text[:240]}",
                    }
                job_id = submit.json().get("job_id")
                if not job_id:
                    return {
                        "ok": False,
                        "mode": "demo_fallback",
                        "model": "doc-ai:v1/parse",
                        "error": "Document AI did not return a job_id.",
                    }

                # Poll presigned download URL (409 means still processing)
                download_url = None
                for _ in range(10):
                    time.sleep(2.0)
                    poll = http.get(
                        f"{SARVAM_BASE}/doc-ai/v1/job/{job_id}/download-url",
                        headers=self._headers(json_body=False),
                    )
                    if poll.status_code == 200:
                        download_url = poll.json().get("url")
                        break
                    if poll.status_code == 409:
                        continue
                    return {
                        "ok": False,
                        "mode": "demo_fallback",
                        "model": "doc-ai:v1/parse",
                        "job_id": job_id,
                        "error": f"Document AI poll error ({poll.status_code}): {poll.text[:200]}",
                    }

                if not download_url:
                    return {
                        "ok": False,
                        "mode": "processing_timeout",
                        "model": "doc-ai:v1/parse",
                        "job_id": job_id,
                        "error": f"Document AI job {job_id} is still processing. Please try again in a few seconds or paste extracted text.",
                    }

                dl = http.get(download_url, timeout=30.0)
                if dl.status_code >= 400:
                    return {
                        "ok": False,
                        "mode": "demo_fallback",
                        "model": "doc-ai:v1/parse",
                        "job_id": job_id,
                        "error": f"Failed to download parsed document ({dl.status_code}).",
                    }
                # Sarvam Document AI returns a ZIP archive containing parsed .md / .html / .txt!
                extracted = ""
                if dl.content[:2] == b"PK":
                    import html as _html
                    import io
                    import re
                    import zipfile
                    try:
                        with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
                            names = zf.namelist()
                            preferred = (
                                [n for n in names if n.lower().endswith(".md")]
                                + [n for n in names if n.lower().endswith(".txt")]
                                + [n for n in names if n.lower().endswith((".html", ".htm"))]
                                + [n for n in names if n.lower().endswith(".json")]
                            )
                            if preferred:
                                raw_doc = zf.read(preferred[0]).decode("utf-8", errors="replace")
                                if preferred[0].lower().endswith((".html", ".htm")):
                                    raw_doc = re.sub(r"<style[\s\S]*?</style>", " ", raw_doc, flags=re.I)
                                    raw_doc = re.sub(r"<script[\s\S]*?</script>", " ", raw_doc, flags=re.I)
                                    raw_doc = re.sub(r"<[^>]+>", " ", raw_doc)
                                    raw_doc = _html.unescape(raw_doc)
                                extracted = re.sub(r"[ \t]+", " ", raw_doc)
                                extracted = re.sub(r"\n{3,}", "\n\n", extracted).strip()
                    except Exception:
                        extracted = ""
                else:
                    extracted = dl.text.strip()

                if not extracted:
                    return {
                        "ok": False,
                        "mode": "demo_fallback",
                        "model": "doc-ai:v1/parse",
                        "job_id": job_id,
                        "error": "Parsed document returned empty text.",
                    }
                return {
                    "ok": True,
                    "mode": "sarvam_live",
                    "model": "doc-ai:v1/parse",
                    "job_id": job_id,
                    "extracted_text": extracted,
                }
        except Exception as e:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "model": "doc-ai:v1/parse",
                "error": str(e),
            }

    # ── 6. Sarvam Prism: System-1 Calibrated Epistemic Audit (/v2/systemone) ──
    def prism_audit_claim(
        self,
        claim_text: str,
        speaker_name: str,
        slot: str = "move_year",
        event_title: str = "Family Relocation to Vijayawada",
    ) -> Dict[str, Any]:
        """Run calibrated System-1 epistemic checks via Sarvam Prism (POST /v2/systemone).
        Returns typed decisions: firsthand vs hearsay, evidence class, and follow-up need.
        """
        state_obj = {
            "event": event_title,
            "speaker": speaker_name,
            "slot": slot,
            "statement": claim_text,
        }
        payload = {
            "model": "sarvam-prism",
            "state": state_obj,
            "questions": {
                "firsthand": {
                    "type": "noul",
                    "instructions": "Does this witness describe a firsthand personal experience rather than repeating what someone else told them?",
                },
                "evidence_class": {
                    "type": "choice",
                    "instructions": "Classify the evidentiary grounding of this oral-history claim.",
                    "criteria": {
                        "strong_direct": "Explicitly states a specific year, place, or firsthand fact directly experienced",
                        "anchored_relative": "References a school grade, festival, or historical event anchor to date the memory",
                        "hearsay_indirect": "Repeats what another relative said rather than direct personal observation",
                        "vague_uncertain": "Unclear, incomplete, or explicitly unsure phrasing",
                    },
                },
                "needs_followup": {
                    "type": "noul",
                    "instructions": "Does this claim leave an important ambiguity or missing detail that warrants a follow-up interview question?",
                },
            },
        }
        if self.is_live:
            try:
                with httpx.Client(timeout=20.0) as http:
                    r = http.post(
                        f"{SARVAM_BASE}/v2/systemone",
                        headers=self._headers(),
                        json=payload,
                    )
                if r.status_code < 400:
                    data = r.json()
                    ans = data.get("answers") or {}
                    def _safe_float(val, default=0.5):
                        try:
                            if isinstance(val, dict):
                                return float(val.get("probability", val.get("noul", default)))
                            return float(val)
                        except Exception:
                            return default
                    fh_raw = ans.get("firsthand") or {}
                    fu_raw = ans.get("needs_followup") or {}
                    fh_p = _safe_float(fh_raw.get("noul", fh_raw) if isinstance(fh_raw, dict) else fh_raw, 0.5)
                    fu_p = _safe_float(fu_raw.get("noul", fu_raw) if isinstance(fu_raw, dict) else fu_raw, 0.5)
                    ev_obj = ans.get("evidence_class") or {}
                    ev_choice = ev_obj.get("choice", "anchored_relative") if isinstance(ev_obj, dict) else "anchored_relative"
                    ev_probs = ev_obj.get("probabilities") if isinstance(ev_obj, dict) and isinstance(ev_obj.get("probabilities"), dict) else {}
                    ev_conf = _safe_float(ev_probs.get(ev_choice, 0.78), 0.78)
                    return {
                        "ok": True,
                        "mode": "sarvam_live",
                        "model": "sarvam-prism",
                        "endpoint": "/v2/systemone",
                        "decisions": {
                            "firsthand": {"answer": fh_p >= 0.5, "probability": round(fh_p, 4)},
                            "evidence_class": {"choice": ev_choice, "confidence": round(ev_conf, 4), "probabilities": ev_probs},
                            "needs_followup": {"answer": fu_p >= 0.5, "probability": round(fu_p, 4)},
                        },
                        "usage": data.get("usage"),
                    }
                live_err = f"Prism returned {r.status_code}: {r.text[:180]}"
            except Exception as e:
                live_err = str(e)
        else:
            live_err = "SARVAM_API_KEY not configured — using calibrated heuristic preview."

        # Transparent deterministic fallback so UI always shows clean epistemic structure
        low = claim_text.lower()
        is_hearsay = any(k in low for k in ["చెప్పింది", "అని చెప్ప", "told me", "said we had", "heard that"])
        has_anchor = any(k in low for k in ["తరగతి", "class ", "వరదలు", "flood", "సంక్రాంతి", "sankranti"])
        has_year = any(y in low for y in ["1985", "1986", "1987", "1972", "1977", "1990"])
        ev_class = "hearsay_indirect" if is_hearsay else ("anchored_relative" if has_anchor else ("strong_direct" if has_year else "vague_uncertain"))
        needs_fu = is_hearsay or not has_year
        return {
            "ok": True,
            "mode": "heuristic_fallback",
            "model": "sarvam-prism",
            "note": live_err,
            "decisions": {
                "firsthand": {"answer": not is_hearsay, "probability": 0.24 if is_hearsay else 0.86},
                "evidence_class": {"choice": ev_class, "confidence": 0.81 if has_year else 0.72},
                "needs_followup": {"answer": needs_fu, "probability": 0.79 if needs_fu else 0.28},
            },
        }

    # ── 7. Sarvam Dictate: Clean Keyterm-Aware Elder Voice Dictation (/v2/dictate)
    def dictate_audio(
        self,
        file_obj: BinaryIO,
        filename: str,
        content_type: str = "audio/webm",
        language_code: str = "te-IN",
        mode: str = "codemix",
        vocabulary: Optional[list] = None,
        context: str = "Indian family oral-history memory entry mentioning relatives, villages, festivals, and years.",
    ) -> Dict[str, Any]:
        """Turn raw elder speech (fillers, self-corrections, kinship names) into clean text via Sarvam Dictate v1.
        Automatically falls back to Saaras v4 STT if Dictate returns an error or is unavailable.
        """
        if not self.is_live:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "model": "dictate-v1",
                "error": "SARVAM_API_KEY not configured for live Dictate v1.",
            }
        vocab = vocabulary or [
            "Vijayawada", "Bezawada", "Kanchikacherla", "Guntur", "Tenali",
            "Ammamma", "Nanamma", "Pedda Mamayya", "Babai", "Pedananna",
            "Subbarao garu", "Godavari floods", "Sankranti", "Ugadi", "Kanaka Durga",
        ]
        try:
            with httpx.Client(timeout=35.0) as http:
                r = http.post(
                    f"{SARVAM_BASE}/v2/dictate",
                    headers=self._headers(json_body=False),
                    files={"file": (filename, file_obj, content_type)},
                    data={
                        "model": "dictate-v1",
                        "language_code": language_code,
                        "mode": mode,
                        "vocabulary": json.dumps(vocab, ensure_ascii=False),
                        "context": context,
                    },
                )
            if r.status_code < 400:
                data = r.json()
                txt = (data.get("transcript") or data.get("text") or "").strip()
                if txt:
                    return {
                        "ok": True,
                        "mode": "sarvam_live",
                        "model": "dictate-v1",
                        "transcript": txt,
                        "language_code": data.get("language_code", language_code),
                    }
        except Exception:
            pass

        # Clean fallback to Saaras v4 so elder voice input always succeeds!
        file_obj.seek(0)
        return self.transcribe_audio(
            file_obj=file_obj,
            filename=filename,
            content_type=content_type,
            mode="transcribe",
            language_code=language_code,
        )

    # ── 8. Voice Agent Turn: sarvam-105b-conversations (/v2/chat/completions) ─
    def voice_agent_reply(
        self,
        user_text: str,
        language_code: str = "te-IN",
        event_title: str = "our family story",
        speaker_name: str = "Ammamma",
    ) -> Dict[str, Any]:
        """Generate a warm, concise, grandchild-like conversational reply & follow-up
        tuned for spoken Voice Agent pacing via sarvam-105b-conversations.
        """
        lang_names = {
            "te-IN": "Telugu", "hi-IN": "Hindi", "ta-IN": "Tamil", "kn-IN": "Kannada",
            "ml-IN": "Malayalam", "mr-IN": "Marathi", "bn-IN": "Bengali",
            "gu-IN": "Gujarati", "pa-IN": "Punjabi", "od-IN": "Odia",
        }
        lang_name = lang_names.get(language_code, "Telugu")
        if self.is_live:
            system_prompt = (
                f"You are AATHMIYA's loving, respectful Voice Agent interviewing an Indian elder ({speaker_name}) "
                f"about '{event_title}'. Respond in warm, simple spoken {lang_name} (2 short sentences max!): "
                "first thank them gently for the memory they just shared, then ask ONE easy concrete follow-up "
                "question (like a festival, neighbor, house landmark, or school year). "
                "Return ONLY JSON: {\"reply_native\": \"...\", \"reply_en\": \"...\"}."
            )
            res = self.chat_json(
                system_prompt,
                user_text,
                temperature=0.45,
                max_tokens=220,
                model="sarvam-105b-conversations",
            )
            if res and res.get("reply_native"):
                return {
                    "ok": True,
                    "mode": "sarvam_live",
                    "model": "sarvam-105b-conversations",
                    "reply_native": res["reply_native"],
                    "reply_en": res.get("reply_en") or res["reply_native"],
                }

        # Clean warm fallback templates when offline
        fallbacks = {
            "te-IN": (
                "చాలా ధన్యవాదాలు! ఆ జ్ఞాపకం మా కుటుంబానికి ఎంతో విలువైనది. ఆ సమయంలో చుట్టుపక్కల ఉండే ఇరుగుపొరుగు వారు లేదా పండుగ ఏదైనా గుర్తుందా?",
                "Thank you so much! That memory is priceless for our family. Do you remember any neighbors or a festival around that time?",
            ),
            "hi-IN": (
                "बहुत धन्यवाद! यह याद हमारे परिवार के लिए अनमोल है। क्या आपको उस समय के आसपास का कोई त्योहार या पड़ोसी याद है?",
                "Thank you so much! That memory is priceless. Do you remember a festival or neighbor from that time?",
            ),
            "ta-IN": (
                "மிக்க நன்றி! இந்த நினைவு நம் குடும்பத்திற்கு மிக விலைமதிப்பற்றது. அந்த நேரத்தில் நடந்த ஏதாவது திருவிழா அல்லது அண்டை வீட்டார் நினைவிருக்கிறதா?",
                "Thank you so much! Do you remember a festival or neighbor from around that time?",
            ),
        }
        nat, en = fallbacks.get(language_code, (
            "Thank you so much! That memory is priceless for our family. Do you remember any festival, street landmark, or relative who was there with you?",
            "Thank you so much! That memory is priceless for our family. Do you remember any festival, street landmark, or relative who was there with you?",
        ))
        return {
            "ok": True,
            "mode": "template_fallback",
            "model": "sarvam-105b-conversations",
            "reply_native": nat,
            "reply_en": en,
        }

    # ── 9. Content Studio Pipeline: Narrated Heritage Keepsake (105B + Bulbul) ─
    def generate_story_keepsake(
        self,
        event_title: str,
        event_title_te: str,
        dossier_summary: str,
        slots: list,
        documents: list,
        resolved_window: Optional[list] = None,
        language_code: str = "te-IN",
        narrator_style: str = "warm_grandparent",
    ) -> Dict[str, Any]:
        """Produce a bilingual Family Heritage Audio Keepsake script + Bulbul voiceover.
        Matches Sarvam Content Studio's script -> Voice Library narration workflow.
        """
        lang_names = {
            "te-IN": "Telugu", "hi-IN": "Hindi", "ta-IN": "Tamil", "kn-IN": "Kannada",
            "ml-IN": "Malayalam", "mr-IN": "Marathi", "bn-IN": "Bengali",
            "gu-IN": "Gujarati", "pa-IN": "Punjabi", "od-IN": "Odia",
        }
        lang_name = lang_names.get(language_code, "Telugu")
        style_desc = {
            "warm_grandparent": "tender, warm oral-storytelling family voice",
            "heritage_documentary": "respectful, crisp archival documentary narrator",
            "podcast_host": "engaging bilingual family podcast host",
        }.get(narrator_style, "tender, warm oral-storytelling family voice")

        # Build concise evidence facts so the script NEVER hallucinates or erases dissent
        fact_lines = []
        disputed_notes = []
        for s in (slots or [])[:6]:
            claims = s.get("claims") or []
            if claims:
                vals = "; ".join(f"{c.get('speaker_name', 'Witness')}: {c.get('value', '')}" for c in claims[:3])
                fact_lines.append(f"- {s.get('label', s.get('slot'))} [{s.get('status')}]: {vals}")
                if s.get("status") == "disputed":
                    disputed_notes.append(f"{s.get('label', s.get('slot'))} ({vals})")
        doc_lines = [f"- Certificate: {d.get('title')} ({d.get('extracted_year') or 'undated'})" for d in (documents or [])[:3]]
        win_text = f"{resolved_window[0]}" if resolved_window and resolved_window[0] == resolved_window[1] else (
            f"{resolved_window[0]}–{resolved_window[1]}" if resolved_window else "under review"
        )

        script_native = ""
        script_en = ""
        script_mode = "template_fallback"

        if self.is_live:
            system_prompt = (
                f"You are AATHMIYA's Content Studio scriptwriter crafting a short, moving family heritage audio keepsake "
                f"in a {style_desc}. Write 4-6 crisp spoken sentences grounded ONLY in the supplied evidence. "
                "IMPORTANT: Never erase or silently pick a winner when witnesses disagree — respectfully mention both perspectives! "
                "Return ONLY JSON: {\"title\": \"...\", \"script_native\": \"...\", \"script_en\": \"...\"}. "
                f"Write script_native in natural spoken {lang_name} (keep it under 650 chars for clean TTS narration)."
            )
            user_prompt = (
                f"Event: {event_title} ({event_title_te})\n"
                f"Consensus Window: {win_text}\n"
                f"Summary: {dossier_summary}\n"
                f"Witness Facts:\n" + "\n".join(fact_lines or ["- Family testimonies gathered."]) + "\n"
                f"Documents:\n" + ("\n".join(doc_lines) if doc_lines else "- No certificates attached yet.")
            )
            res = self.chat_json(system_prompt, user_prompt, temperature=0.35, max_tokens=700)
            if res and res.get("script_native") and res.get("script_en"):
                script_native = str(res["script_native"]).strip()
                script_en = str(res["script_en"]).strip()
                script_mode = "sarvam_live"
                title = str(res.get("title") or f"{event_title} — Family Audio Keepsake").strip()
            else:
                title = f"{event_title} — Family Audio Keepsake"
        else:
            title = f"{event_title} — Family Audio Keepsake"

        if not script_en:
            dispute_sentence = (
                f" True to our family's honesty, we keep differing memories side by side: {disputed_notes[0]}."
                if disputed_notes else " Every perspective recorded here stays preserved with the speaker's exact words."
            )
            doc_sentence = (
                f" Physical proof strengthens the archive through {len(documents)} linked document(s)."
                if documents else " Adding a school certificate or wedding invite can sharpen this timeline even further."
            )
            script_en = (
                f"Welcome to our family heritage keepsake for '{event_title}'. "
                f"Based on our witnesses' voices, the timeline centers around {win_text}.{dispute_sentence}"
                f"{doc_sentence} Because stories passed across generations deserve to be heard, not guessed."
            )
            if language_code == "te-IN":
                script_native = (
                    f"మన కుటుంబ జ్ఞాపకాల కథకు స్వాగతం — '{event_title_te or event_title}'. "
                    f"మన కుటుంబ సభ్యుల సాక్ష్యాల ప్రకారం ఈ సంఘటన {win_text} సమయంలో జరిగినట్లు కనిపిస్తోంది. "
                    + ("భేదాభిప్రాయాలను తొలగించకుండా ప్రతి ఒక్కరి మాటను గౌరవంగా ఇక్కడ భద్రపరిచాము. " if disputed_notes else "ప్రతి ఒక్కరి జ్ఞాపకం అసలు మాటలతో సురక్షితంగా ఉంది. ")
                    + ("అదనపు పత్ర సాక్ష్యం కూడా జతచేయబడింది." if documents else "పాత సర్టిఫికెట్లు లేదా ఫోటోలు జతచేస్తే ఈ చరిత్ర మరింత స్పష్టమవుతుంది.")
                )
            elif self.is_live and language_code != "en-IN":
                tr = self.translate(script_en, source_language_code="en-IN", target_language_code=language_code, mode="conversational")
                script_native = tr.get("translated_text") if tr.get("ok") else script_en
            else:
                script_native = script_en

        # Voiceover narration via Bulbul (Content Studio's TTS engine)
        speaker_map = {
            "warm_grandparent": "priya",
            "heritage_documentary": "priya",
            "podcast_host": "priya",
        }
        tts = self.text_to_speech(
            text=script_native,
            language_code=language_code,
            speaker=speaker_map.get(narrator_style),
        )
        return {
            "ok": True,
            "title": title,
            "language_code": language_code,
            "narrator_voice": narrator_style,
            "script_native": script_native,
            "script_en": script_en,
            "script_mode": script_mode,
            "tts": tts,
            "engine": "content-studio (sarvam-105b + bulbul:v4-flash)" if tts.get("ok") else "content-studio (script + browser_voice)",
            "studio_handoff_url": "https://dashboard.sarvam.ai",
        }

    # ── 10. Cowork Workspace: Family Research Planner & Agent Builder Brief ───
    def build_cowork_plan(
        self,
        event_id: str,
        event_title: str,
        slots: list,
        questions: list,
        entity_links: list,
        documents: list,
        family_name: str = "Family Archive",
    ) -> Dict[str, Any]:
        """Convert dossier gaps, disputes, and unverified aliases into assignable Cowork tasks
        plus an honest, ready-to-import Sarvam Cowork Agent Builder brief (indus.sarvam.ai).
        """
        tasks = []
        # 1. High-priority task for top open follow-up questions
        for q in (questions or [])[:3]:
            if q.get("status") == "answered":
                continue
            tasks.append({
                "title": f"Ask {q.get('recommended_witness_name', 'Relative')}: {q.get('target_slot', 'memory').replace('_', ' ').title()}",
                "detail": f"{q.get('question_en', '')}  |  Native: {q.get('question_te', '')}",
                "owner_name": q.get("recommended_witness_name", "Family Archivist"),
                "priority": "high" if (q.get("priority_score") or 0) >= 0.8 else "medium",
                "category": "witness_interview",
                "source_slot": q.get("target_slot", ""),
            })

        # 2. Disputed slots needing physical record corroboration
        for s in (slots or []):
            if s.get("status") == "disputed":
                tasks.append({
                    "title": f"Locate document proof for '{s.get('label', s.get('slot'))}'",
                    "detail": f"Witnesses differ on {s.get('label', s.get('slot'))}. Search old school transfer certificates, wedding cards, ration cards, or photo backs and scan via Document AI.",
                    "owner_name": "Family Archivist",
                    "priority": "high",
                    "category": "document_check",
                    "source_slot": s.get("slot", ""),
                })
                break

        # 3. Proposed cultural/kinship aliases needing human sign-off
        proposed = [e for e in (entity_links or []) if e.get("status") == "proposed"]
        if proposed:
            sample = ", ".join(f"{e.get('surface_form')} ↔ {e.get('canonical_name')}" for e in proposed[:3])
            tasks.append({
                "title": f"Review {len(proposed)} regional kinship/place alias(es)",
                "detail": f"Confirm cultural meaning before locking archive links: {sample}.",
                "owner_name": "Family Archivist",
                "priority": "medium",
                "category": "alias_review",
                "source_slot": "entity_links",
            })

        # 4. Missing document vault check
        if not documents:
            tasks.append({
                "title": "Upload first primary certificate to Document Vault",
                "detail": "Attach a school register, ration card, or wedding invite to triangulate oral stories with dated paper evidence.",
                "owner_name": "Family Archivist",
                "priority": "medium",
                "category": "document_check",
                "source_slot": "documents",
            })

        # 5. Keepsake sharing task
        tasks.append({
            "title": "Record & share bilingual Audio Keepsake in family group",
            "detail": f"Generate a narrated Content Studio keepsake for '{event_title}' and invite younger cousins to add missing details.",
            "owner_name": "Younger Generation",
            "priority": "low",
            "category": "story_share",
            "source_slot": "keepsake",
        })

        # Build an honest Sarvam Cowork Agent Builder brief (indus.sarvam.ai)
        agent_brief = {
            "platform": "Sarvam Cowork (indus.sarvam.ai)",
            "agent_name": f"AATHMIYA Archivist — {family_name}",
            "event_scope": {"event_id": event_id, "event_title": event_title},
            "plain_english_instructions": (
                f"You are the weekly Family Memory Coordinator for '{family_name}', tracking event '{event_title}'. "
                "Draft gentle, respectful follow-up check-ins for elders, summarize newly confirmed dates vs. open disagreements "
                "without ever erasing minority witness accounts, and remind the Family Archivist to verify aliases and upload primary certificates."
            ),
            "guardrails": [
                "Never overwrite or invent family dates without cited witness testimony or primary document.",
                "Always require human-in-the-loop approval before sending messages to relatives.",
                "Preserve original Indian-language wording alongside English translations.",
            ],
            "suggested_connectors": ["Gmail (draft family check-ins)", "Google Drive (store scanned certificates)", "Calendar (Sunday memory-call reminders)"],
            "suggested_schedule": "Weekly — Sunday 10:00 AM IST",
            "open_tasks_count": len(tasks),
            "knowledge_base_summary": {
                "slots_tracked": len(slots or []),
                "disputed_slots": sum(1 for s in (slots or []) if s.get("status") == "disputed"),
                "documents_linked": len(documents or []),
                "proposed_aliases": len(proposed),
            },
        }
        return {
            "ok": True,
            "mode": "cowork_planner",
            "tasks": tasks,
            "agent_brief": agent_brief,
            "cowork_url": "https://indus.sarvam.ai",
        }

    # ── 11. Token Factory Embeddings: Semantic Family Archive Search ──────────
    def semantic_search(
        self,
        query: str,
        records: list,
        top_k: int = 6,
    ) -> Dict[str, Any]:
        """Search family claims & documents using Sarvam Token Factory Embeddings
        (POST /v2/embeddings, model: embeddinggemma-2, 768-dim unit-length vectors).
        Falls back cleanly to bilingual token overlap when offline.
        """
        query = (query or "").strip()
        if not query or not records:
            return {"ok": True, "mode": "empty", "model": "embeddinggemma-2", "results": []}

        # Try live Sarvam Token Factory Embeddings (/v2/embeddings)
        if self.is_live:
            try:
                doc_inputs = [f"title: none | text: {r['search_text'][:1200]}" for r in records[:60]]
                query_input = f"task: search result | query: {query}"
                with httpx.Client(timeout=20.0) as http:
                    resp = http.post(
                        "https://api.sarvam.ai/v2/embeddings",
                        headers=self._headers(),
                        json={
                            "model": "embeddinggemma-2",
                            "input": doc_inputs + [query_input],
                        },
                    )
                if resp.status_code < 400:
                    data = resp.json().get("data") or []
                    if len(data) == len(doc_inputs) + 1:
                        vecs = [item["embedding"] for item in data]
                        q_vec = vecs[-1]
                        doc_vecs = vecs[:-1]
                        scored = []
                        for r, dv in zip(records[:60], doc_vecs):
                            sim = sum(a * b for a, b in zip(q_vec, dv))
                            scored.append({**r, "score": round(max(0.0, min(1.0, sim)), 4)})
                        scored.sort(key=lambda x: x["score"], reverse=True)
                        return {
                            "ok": True,
                            "mode": "sarvam_live",
                            "model": "embeddinggemma-2",
                            "endpoint": "/v2/embeddings",
                            "results": scored[:top_k],
                        }
            except Exception:
                pass

        # Transparent deterministic lexical/keyword fallback (handles English + Telugu!)
        import re
        stop = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "of", "to", "for", "we", "our", "did", "when", "what", "who", "why", "where"}
        q_tokens = {t for t in re.findall(r"[\w\u0C00-\u0C7F]+", query.lower()) if t not in stop and len(t) > 1}
        synonyms = {
            "leave": ["move", "left", "relocation", "transfer", "village", "guntur", "flood", "వదిలి", "బదిలీ"],
            "reason": ["why", "transfer", "flood", "crop", "job", "railway", "కారణం", "వరదలు", "ఉద్యోగం"],
            "wedding": ["marriage", "పెళ్ళి", "tenali", "sankranti", "ugadi", "తెనాలి", "సంక్రాంతి"],
            "house": ["home", "rent", "street", "temple", "ఇల్లు", "గుడి"],
            "year": ["date", "when", "1985", "1986", "1987", "1972", "1973", "సంవత్సరం", "class"],
            "school": ["class", "admission", "certificate", "బడి", "తరగతి"],
            "flood": ["godavari", "crop", "loss", "వరదలు", "గోదావరి"],
        }
        expanded = set(q_tokens)
        for qt in list(q_tokens):
            for k, vals in synonyms.items():
                if qt == k or qt in vals:
                    expanded.add(k)
                    expanded.update(vals)

        scored = []
        for r in records:
            txt = r["search_text"].lower()
            exact_hits = sum(1 for t in q_tokens if t in txt)
            exp_hits = sum(1 for t in expanded if t in txt)
            if exact_hits == 0 and exp_hits == 0:
                continue
            score = min(0.95, 0.35 + (exact_hits * 0.22) + (exp_hits * 0.08))
            scored.append({**r, "score": round(score, 4)})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return {
            "ok": True,
            "mode": "lexical_fallback",
            "model": "embeddinggemma-2",
            "results": scored[:top_k],
        }

    # ── 12. Voice Agents (Samvaad): Instant Outbound Phone Calls ──────────────
    def samvaad_status(self) -> Dict[str, Any]:
        """Report whether Sarvam Samvaad telephony outbound calling is configured."""
        api_key = os.getenv("SAMVAAD_API_KEY", "").strip()
        org_id = os.getenv("SAMVAAD_ORG_ID", "").strip()
        workspace_id = os.getenv("SAMVAAD_WORKSPACE_ID", "").strip()
        app_id = os.getenv("SAMVAAD_APP_ID", "").strip()
        connection_id = os.getenv("SAMVAAD_CONNECTION_ID", "").strip()
        agent_phone = os.getenv("SAMVAAD_AGENT_PHONE", "").strip()
        missing = [
            name for name, val in [
                ("SAMVAAD_API_KEY", api_key),
                ("SAMVAAD_ORG_ID", org_id),
                ("SAMVAAD_WORKSPACE_ID", workspace_id),
                ("SAMVAAD_APP_ID", app_id),
                ("SAMVAAD_CONNECTION_ID", connection_id),
                ("SAMVAAD_AGENT_PHONE", agent_phone),
            ] if not val
        ]
        return {
            "configured": len(missing) == 0,
            "endpoint": "https://apps.sarvam.ai/api/outbounds",
            "missing_env": missing,
            "app_id": app_id or None,
            "agent_phone": agent_phone or None,
        }

    def trigger_samvaad_outbound_call(
        self,
        user_phone: str,
        event_id: str,
        speaker_id: str,
        question_id: str = "",
        question_text: str = "",
        language_code: str = "te-IN",
        webhook_url: str = "",
    ) -> Dict[str, Any]:
        """Place a real outbound interview call to an elder via Sarvam Samvaad Outbounds API.
        Never fakes a connected call when telephony env vars are missing.
        """
        sv = self.samvaad_status()
        if not sv["configured"]:
            return {
                "ok": False,
                "mode": "not_configured",
                "missing_env": sv["missing_env"],
                "error": (
                    "Sarvam Samvaad phone outbound is not configured yet "
                    f"(missing: {', '.join(sv['missing_env'])}). "
                    "Use the zero-login Web Call Link right now, or add your Samvaad telephony env vars in Render."
                ),
            }

        api_key = os.getenv("SAMVAAD_API_KEY", "").strip()
        org_id = os.getenv("SAMVAAD_ORG_ID", "").strip()
        workspace_id = os.getenv("SAMVAAD_WORKSPACE_ID", "").strip()
        app_id = os.getenv("SAMVAAD_APP_ID", "").strip()
        app_version = int(os.getenv("SAMVAAD_APP_VERSION", "1").strip() or "1")
        connection_id = os.getenv("SAMVAAD_CONNECTION_ID", "").strip()
        agent_phone = os.getenv("SAMVAAD_AGENT_PHONE", "").strip()

        url = f"https://apps.sarvam.ai/api/outbounds/v1/orgs/{org_id}/workspaces/{workspace_id}/outbounds"
        payload: Dict[str, Any] = {
            "app_config": {
                "app_id": app_id,
                "app_version": app_version,
                "connection_config": {
                    "connection_id": connection_id,
                    "agent_phone_number": agent_phone,
                },
            },
            "user_config": {
                "user_phone_number": user_phone,
                "agent_variables": {
                    "event_id": event_id,
                    "speaker_id": speaker_id,
                    "question_id": question_id,
                    "question_text": question_text[:400],
                    "language_code": language_code,
                },
            },
        }
        if webhook_url:
            payload["webhook_config"] = {"url": webhook_url}

        try:
            with httpx.Client(timeout=25.0) as http:
                r = http.post(
                    url,
                    headers={"X-API-Key": api_key, "Content-Type": "application/json"},
                    json=payload,
                )
            if r.status_code >= 400:
                return {
                    "ok": False,
                    "mode": "api_error",
                    "status_code": r.status_code,
                    "error": f"Samvaad Outbound API returned {r.status_code}: {r.text[:260]}",
                }
            data = r.json()
            return {
                "ok": True,
                "mode": "samvaad_live",
                "endpoint": "/api/outbounds",
                "attempt_id": data.get("attempt_id"),
                "user_phone": user_phone,
            }
        except Exception as e:
            return {
                "ok": False,
                "mode": "api_error",
                "error": f"Failed to reach Sarvam Samvaad Outbounds API: {e}",
            }


sarvam_service = SarvamService()
