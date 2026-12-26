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
        return {
            "live_api": self.is_live,
            "mode": "sarvam_live" if self.is_live else "hybrid_demo",
            "models": {
                "stt": "saaras:v4",
                "llm": "sarvam-105b",
                "translate_conversational": "mayura:v1",
                "translate_formal": "sarvam-translate:v1",
                "tts": "bulbul:v4-flash",
                "doc_ai": "doc-ai:v1/parse",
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
    ) -> Optional[Dict[str, Any]]:
        if not self.is_live:
            return None
        try:
            payload = {
                "model": "sarvam-105b",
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
                return {
                    "ok": True,
                    "mode": "sarvam_live",
                    "model": "doc-ai:v1/parse",
                    "job_id": job_id,
                    "extracted_text": dl.text.strip(),
                }
        except Exception as e:
            return {
                "ok": False,
                "mode": "demo_fallback",
                "model": "doc-ai:v1/parse",
                "error": str(e),
            }


sarvam_service = SarvamService()
