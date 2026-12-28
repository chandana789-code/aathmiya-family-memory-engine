"""SQLite persistence layer for AATHMIYA.

Zero external database setup required for hackathon demos — stores speakers,
interviews, extracted claims, human-in-the-loop entity links, follow-up questions,
and an immutable evidence audit log in a single local SQLite file.
"""
#Used SQLite as Database
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

DB_PATH = Path(__file__).resolve().parent / "aathmiya.db"


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS speakers (
                speaker_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                telugu_label TEXT NOT NULL,
                relation TEXT NOT NULL,
                birth_year INTEGER,
                role_note TEXT DEFAULT '',
                color TEXT DEFAULT '#9a3412'
            );

            CREATE TABLE IF NOT EXISTS interviews (
                interview_id TEXT PRIMARY KEY,
                speaker_id TEXT NOT NULL,
                title TEXT NOT NULL,
                language TEXT DEFAULT 'te-IN',
                transcript TEXT NOT NULL,
                translation_en TEXT,
                source_audio TEXT,
                segments_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY(speaker_id) REFERENCES speakers(speaker_id)
            );

            CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY,
                interview_id TEXT NOT NULL,
                speaker_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                event_title TEXT NOT NULL,
                claim_type TEXT NOT NULL,
                slot TEXT NOT NULL,
                value TEXT NOT NULL,
                normalized_value TEXT,
                original_text TEXT NOT NULL,
                english_gloss TEXT NOT NULL,
                language TEXT DEFAULT 'te-IN',
                source_audio TEXT,
                start_time REAL DEFAULT 0.0,
                end_time REAL DEFAULT 0.0,
                epistemic_status TEXT NOT NULL DEFAULT 'direct',
                confidence REAL DEFAULT 0.8,
                derivation_note TEXT,
                year_range_json TEXT,
                human_verified INTEGER DEFAULT 0,
                human_note TEXT,
                FOREIGN KEY(interview_id) REFERENCES interviews(interview_id)
            );

            CREATE TABLE IF NOT EXISTS entity_links (
                link_id TEXT PRIMARY KEY,
                canonical_name TEXT NOT NULL,
                canonical_type TEXT NOT NULL,
                surface_form TEXT NOT NULL,
                transliteration TEXT NOT NULL,
                english_meaning TEXT NOT NULL,
                cultural_note TEXT NOT NULL,
                source_speakers_json TEXT DEFAULT '[]',
                confidence REAL DEFAULT 0.85,
                status TEXT DEFAULT 'proposed'
            );

            CREATE TABLE IF NOT EXISTS questions (
                question_id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                target_slot TEXT NOT NULL,
                priority_score REAL NOT NULL,
                uncertainty_reason TEXT NOT NULL,
                recommended_witness_id TEXT NOT NULL,
                recommended_witness_name TEXT NOT NULL,
                why_this_witness TEXT NOT NULL,
                question_te TEXT NOT NULL,
                question_en TEXT NOT NULL,
                status TEXT DEFAULT 'open'
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                action TEXT NOT NULL,
                target_id TEXT NOT NULL,
                detail TEXT NOT NULL,
                actor_name TEXT DEFAULT 'System',
                actor_role TEXT DEFAULT 'system'
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                telugu_label TEXT DEFAULT '',
                relation TEXT DEFAULT 'Family Member',
                birth_year INTEGER,
                role TEXT NOT NULL DEFAULT 'member',
                bio TEXT DEFAULT '',
                allow_ai_processing INTEGER DEFAULT 1,
                linked_speaker_id TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS families (
                family_id TEXT PRIMARY KEY,
                family_name TEXT NOT NULL,
                invite_code TEXT UNIQUE NOT NULL,
                created_by TEXT DEFAULT 'System',
                is_demo INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                family_id TEXT DEFAULT 'FAM-DEMO',
                title TEXT NOT NULL,
                title_te TEXT DEFAULT '',
                description TEXT DEFAULT '',
                created_by TEXT DEFAULT 'System',
                is_sample INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS documents (
                doc_id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                title TEXT NOT NULL,
                doc_type TEXT DEFAULT 'certificate',
                filename TEXT NOT NULL,
                extracted_text TEXT NOT NULL,
                extracted_year TEXT,
                engine TEXT DEFAULT 'doc-ai:v1/parse',
                uploaded_by TEXT DEFAULT 'Guest Demo',
                is_sample INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS keepsakes (
                keepsake_id TEXT PRIMARY KEY,
                family_id TEXT DEFAULT 'FAM-DEMO',
                event_id TEXT NOT NULL,
                title TEXT NOT NULL,
                language_code TEXT DEFAULT 'te-IN',
                narrator_voice TEXT DEFAULT 'warm_grandparent',
                script_native TEXT NOT NULL,
                script_en TEXT NOT NULL,
                audio_base64 TEXT,
                mime_type TEXT,
                engine TEXT DEFAULT 'content-studio (sarvam-105b + bulbul)',
                created_by TEXT DEFAULT 'Guest Demo',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cowork_tasks (
                task_id TEXT PRIMARY KEY,
                family_id TEXT DEFAULT 'FAM-DEMO',
                event_id TEXT NOT NULL,
                title TEXT NOT NULL,
                detail TEXT DEFAULT '',
                owner_name TEXT DEFAULT 'Family Archivist',
                priority TEXT DEFAULT 'medium',
                status TEXT DEFAULT 'open',
                category TEXT DEFAULT 'follow_up',
                source_slot TEXT DEFAULT '',
                created_by TEXT DEFAULT 'Guest Demo',
                created_at TEXT NOT NULL
            );
            """
        )
        # Safe migrations for pre-existing databases
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(audit_log)").fetchall()}
        if "actor_name" not in cols:
            conn.execute("ALTER TABLE audit_log ADD COLUMN actor_name TEXT DEFAULT 'System'")
        if "actor_role" not in cols:
            conn.execute("ALTER TABLE audit_log ADD COLUMN actor_role TEXT DEFAULT 'system'")
        ucols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "family_id" not in ucols:
            conn.execute("ALTER TABLE users ADD COLUMN family_id TEXT DEFAULT 'FAM-DEMO'")
        ecols = {r["name"] for r in conn.execute("PRAGMA table_info(events)").fetchall()}
        if "family_id" not in ecols:
            conn.execute("ALTER TABLE events ADD COLUMN family_id TEXT DEFAULT 'FAM-DEMO'")
        scols = {r["name"] for r in conn.execute("PRAGMA table_info(speakers)").fetchall()}
        if "family_id" not in scols:
            conn.execute("ALTER TABLE speakers ADD COLUMN family_id TEXT DEFAULT 'FAM-DEMO'")


def log_audit(
    action: str,
    target_id: str,
    detail: str,
    actor_name: str = "System",
    actor_role: str = "system",
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_log (timestamp, action, target_id, detail, actor_name, actor_role)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (datetime.now(timezone.utc).isoformat(), action, target_id, detail, actor_name, actor_role),
        )


def get_audit_log(limit: int = 25) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def clear_all_data(keep_users: bool = True) -> None:
    with get_conn() as conn:
        for table in ("audit_log", "questions", "entity_links", "claims", "interviews", "speakers", "documents", "keepsakes", "cowork_tasks", "events"):
            conn.execute(f"DELETE FROM {table}")
        if not keep_users:
            conn.execute("DELETE FROM sessions")
            conn.execute("DELETE FROM users")
            conn.execute("DELETE FROM families")


# ── Multi-Family Spaces (strict family_id isolation!) ─────────────────────────
def upsert_family(f: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO families
            (family_id, family_name, invite_code, created_by, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                f["family_id"],
                f["family_name"].strip(),
                f["invite_code"].strip().upper(),
                f.get("created_by", "System"),
                1 if f.get("is_demo") else 0,
                f.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def get_family(family_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM families WHERE family_id = ?", (family_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["is_demo"] = bool(d.get("is_demo"))
    return d


def get_family_by_invite_code(invite_code: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM families WHERE UPPER(invite_code) = ?",
            (invite_code.strip().upper(),),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["is_demo"] = bool(d.get("is_demo"))
    return d


# ── Primary Evidence Documents (Sarvam Document AI) ───────────────────────────
def insert_document(d: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO documents
            (doc_id, event_id, title, doc_type, filename, extracted_text, extracted_year, engine, uploaded_by, is_sample, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                d["doc_id"],
                d["event_id"],
                d["title"].strip(),
                d.get("doc_type", "certificate"),
                d.get("filename", "document.pdf"),
                d["extracted_text"].strip(),
                d.get("extracted_year"),
                d.get("engine", "doc-ai:v1/parse"),
                d.get("uploaded_by", "Guest Demo"),
                1 if d.get("is_sample") else 0,
                d.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def list_documents(event_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if event_id:
            rows = conn.execute(
                "SELECT * FROM documents WHERE event_id = ? ORDER BY created_at DESC",
                (event_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["is_sample"] = bool(d.get("is_sample"))
        out.append(d)
    return out


def delete_document_and_claims(doc_id: str) -> Optional[str]:
    """Remove a document record and its associated extracted claims/interview. Returns event_id."""
    with get_conn() as conn:
        row = conn.execute("SELECT event_id FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        if not row:
            return None
        ev_id = row["event_id"]
        iv_id = f"IV-{doc_id}"
        conn.execute("DELETE FROM claims WHERE interview_id = ?", (iv_id,))
        conn.execute("DELETE FROM interviews WHERE interview_id = ?", (iv_id,))
        conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
    return ev_id


def reset_family_data(family_id: str) -> None:
    """Safely wipe ONLY one family's events, claims, documents, interviews, and questions."""
    with get_conn() as conn:
        ev_ids = [r["event_id"] for r in conn.execute("SELECT event_id FROM events WHERE family_id = ?", (family_id,)).fetchall()]
        for ev_id in ev_ids:
            iv_ids = [r["interview_id"] for r in conn.execute("SELECT DISTINCT interview_id FROM claims WHERE event_id = ?", (ev_id,)).fetchall()]
            conn.execute("DELETE FROM claims WHERE event_id = ?", (ev_id,))
            conn.execute("DELETE FROM questions WHERE event_id = ?", (ev_id,))
            conn.execute("DELETE FROM documents WHERE event_id = ?", (ev_id,))
            for iv_id in iv_ids:
                conn.execute("DELETE FROM interviews WHERE interview_id = ?", (iv_id,))
        conn.execute("DELETE FROM events WHERE family_id = ?", (family_id,))
        conn.execute("DELETE FROM keepsakes WHERE family_id = ?", (family_id,))
        conn.execute("DELETE FROM cowork_tasks WHERE family_id = ?", (family_id,))
        if family_id == "FAM-DEMO":
            # Also clear demo entity links & orphan demo interviews
            conn.execute("DELETE FROM entity_links")
            conn.execute("DELETE FROM audit_log")
            conn.execute("DELETE FROM interviews WHERE speaker_id IN ('grandmother','uncle','mother','primary_document')")
            conn.execute("DELETE FROM speakers WHERE family_id = 'FAM-DEMO'")


# ── Multi-Event Family Archive ────────────────────────────────────────────────
def upsert_event(e: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO events
            (event_id, family_id, title, title_te, description, created_by, is_sample, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                e["event_id"],
                e.get("family_id", "FAM-DEMO"),
                e["title"].strip(),
                e.get("title_te", "").strip(),
                e.get("description", "").strip(),
                e.get("created_by", "Family Archivist"),
                1 if e.get("is_sample") else 0,
                e.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def list_events(family_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if family_id:
            rows = conn.execute(
                """
                SELECT e.*,
                       (SELECT COUNT(*) FROM claims c WHERE c.event_id = e.event_id) AS claim_count,
                       (SELECT COUNT(DISTINCT c.speaker_id) FROM claims c WHERE c.event_id = e.event_id) AS witness_count
                FROM events e
                WHERE e.family_id = ?
                ORDER BY e.is_sample DESC, CASE WHEN e.event_id = 'E001' THEN 0 ELSE 1 END, e.created_at ASC
                """,
                (family_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT e.*,
                       (SELECT COUNT(*) FROM claims c WHERE c.event_id = e.event_id) AS claim_count,
                       (SELECT COUNT(DISTINCT c.speaker_id) FROM claims c WHERE c.event_id = e.event_id) AS witness_count
                FROM events e
                ORDER BY e.is_sample DESC, CASE WHEN e.event_id = 'E001' THEN 0 ELSE 1 END, e.created_at ASC
                """
            ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["is_sample"] = bool(d.get("is_sample"))
        out.append(d)
    return out


def get_event(event_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["is_sample"] = bool(d.get("is_sample"))
    return d


# ── User Accounts, Profiles & Sessions ────────────────────────────────────────
def count_users() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def create_user(u: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (
                user_id, email, password_hash, display_name, telugu_label,
                relation, birth_year, role, bio, allow_ai_processing,
                linked_speaker_id, family_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                u["user_id"],
                u["email"].strip().lower(),
                u["password_hash"],
                u["display_name"].strip(),
                u.get("telugu_label", "").strip(),
                u.get("relation", "Family Member").strip(),
                u.get("birth_year"),
                u.get("role", "member"),
                u.get("bio", ""),
                1 if u.get("allow_ai_processing", True) else 0,
                u.get("linked_speaker_id"),
                u.get("family_id", "FAM-DEMO"),
                u.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_users(family_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if family_id:
            rows = conn.execute("SELECT * FROM users WHERE family_id = ? ORDER BY created_at ASC", (family_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM users ORDER BY created_at ASC").fetchall()
    return [dict(r) for r in rows]


def update_user_profile(user_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {"display_name", "telugu_label", "relation", "birth_year", "bio", "allow_ai_processing"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return get_user_by_id(user_id)
    if "allow_ai_processing" in updates:
        updates["allow_ai_processing"] = 1 if updates["allow_ai_processing"] else 0
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [user_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {set_clause} WHERE user_id = ?", vals)
    return get_user_by_id(user_id)


def update_user_role(user_id: str, role: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, user_id))
    return cur.rowcount > 0


def create_session(token: str, user_id: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_id, datetime.now(timezone.utc).isoformat()),
        )


def get_user_by_token(token: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.* FROM sessions s
            JOIN users u ON s.user_id = u.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    return dict(row) if row else None


def delete_session(token: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def get_user_stats(user: Dict[str, Any]) -> Dict[str, Any]:
    with get_conn() as conn:
        spk_id = user.get("linked_speaker_id")
        interviews_cnt = 0
        claims_cnt = 0
        if spk_id:
            interviews_cnt = int(conn.execute(
                "SELECT COUNT(*) FROM interviews WHERE speaker_id = ?", (spk_id,)
            ).fetchone()[0])
            claims_cnt = int(conn.execute(
                "SELECT COUNT(*) FROM claims WHERE speaker_id = ?", (spk_id,)
            ).fetchone()[0])
        verifications = int(conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = 'CLAIM_VERIFIED' AND actor_name = ?",
            (user["display_name"],),
        ).fetchone()[0])
        alias_reviews = int(conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = 'ENTITY_LINK_REVIEW' AND actor_name = ?",
            (user["display_name"],),
        ).fetchone()[0])
    return {
        "interviews_contributed": interviews_cnt,
        "claims_contributed": claims_cnt,
        "verifications_done": verifications,
        "alias_reviews_done": alias_reviews,
    }


def upsert_speaker(s: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO speakers
            (speaker_id, family_id, display_name, telugu_label, relation, birth_year, role_note, color)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                s["speaker_id"],
                s.get("family_id", "FAM-DEMO"),
                s["display_name"],
                s["telugu_label"],
                s["relation"],
                s.get("birth_year"),
                s.get("role_note", ""),
                s.get("color", "#9a3412"),
            ),
        )


def list_speakers(family_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if family_id:
            rows = conn.execute("SELECT * FROM speakers WHERE family_id = ? ORDER BY birth_year ASC", (family_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM speakers ORDER BY birth_year ASC").fetchall()
    return [dict(r) for r in rows]


def get_speaker(speaker_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM speakers WHERE speaker_id = ?", (speaker_id,)
        ).fetchone()
    return dict(row) if row else None


def insert_interview(iv: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO interviews
            (interview_id, speaker_id, title, language, transcript, translation_en, source_audio, segments_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                iv["interview_id"],
                iv["speaker_id"],
                iv["title"],
                iv.get("language", "te-IN"),
                iv["transcript"],
                iv.get("translation_en"),
                iv.get("source_audio"),
                json.dumps(iv.get("segments", []), ensure_ascii=False),
                iv.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def list_interviews() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT i.*, s.display_name AS speaker_name, s.telugu_label, s.relation, s.color
            FROM interviews i
            JOIN speakers s ON i.speaker_id = s.speaker_id
            ORDER BY i.created_at ASC
            """
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["segments"] = json.loads(d.pop("segments_json") or "[]")
        out.append(d)
    return out


def insert_claims(claims: List[Dict[str, Any]]) -> None:
    with get_conn() as conn:
        for c in claims:
            conn.execute(
                """
                INSERT OR REPLACE INTO claims (
                    claim_id, interview_id, speaker_id, event_id, event_title,
                    claim_type, slot, value, normalized_value, original_text,
                    english_gloss, language, source_audio, start_time, end_time,
                    epistemic_status, confidence, derivation_note, year_range_json,
                    human_verified, human_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    c["claim_id"],
                    c["interview_id"],
                    c["speaker_id"],
                    c["event_id"],
                    c["event_title"],
                    c["claim_type"],
                    c["slot"],
                    c["value"],
                    c.get("normalized_value"),
                    c["original_text"],
                    c["english_gloss"],
                    c.get("language", "te-IN"),
                    c.get("source_audio"),
                    c.get("start_time", 0.0),
                    c.get("end_time", 0.0),
                    c.get("epistemic_status", "direct"),
                    c.get("confidence", 0.8),
                    c.get("derivation_note"),
                    json.dumps(c["year_range"]) if c.get("year_range") else None,
                    1 if c.get("human_verified") else 0,
                    c.get("human_note"),
                ),
            )


def list_claims(event_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if event_id:
            rows = conn.execute(
                """
                SELECT c.*, s.display_name AS speaker_name, s.color AS speaker_color, s.birth_year
                FROM claims c JOIN speakers s ON c.speaker_id = s.speaker_id
                WHERE c.event_id = ?
                ORDER BY c.slot ASC, c.start_time ASC
                """,
                (event_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT c.*, s.display_name AS speaker_name, s.color AS speaker_color, s.birth_year
                FROM claims c JOIN speakers s ON c.speaker_id = s.speaker_id
                ORDER BY c.slot ASC, c.start_time ASC
                """
            ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["year_range"] = json.loads(d.pop("year_range_json")) if d.get("year_range_json") else None
        d["human_verified"] = bool(d.get("human_verified"))
        out.append(d)
    return out


def update_claim_status(claim_id: str, epistemic_status: str, derivation_note: Optional[str] = None) -> None:
    with get_conn() as conn:
        if derivation_note is not None:
            conn.execute(
                "UPDATE claims SET epistemic_status = ?, derivation_note = ? WHERE claim_id = ?",
                (epistemic_status, derivation_note, claim_id),
            )
        else:
            conn.execute(
                "UPDATE claims SET epistemic_status = ? WHERE claim_id = ?",
                (epistemic_status, claim_id),
            )


def verify_claim(claim_id: str, verified: bool, note: Optional[str]) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE claims SET human_verified = ?, human_note = ? WHERE claim_id = ?",
            (1 if verified else 0, note, claim_id),
        )
    return cur.rowcount > 0


def upsert_entity_link(link: Dict[str, Any]) -> None:
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT link_id, source_speakers_json, status FROM entity_links WHERE canonical_name = ? AND surface_form = ?",
            (link["canonical_name"], link["surface_form"]),
        ).fetchone()
        if existing:
            spks = set(json.loads(existing["source_speakers_json"] or "[]"))
            spks.update(link.get("source_speakers", []))
            conn.execute(
                "UPDATE entity_links SET source_speakers_json = ? WHERE link_id = ?",
                (json.dumps(sorted(spks), ensure_ascii=False), existing["link_id"]),
            )
            return
        conn.execute(
            """
            INSERT INTO entity_links (
                link_id, canonical_name, canonical_type, surface_form,
                transliteration, english_meaning, cultural_note,
                source_speakers_json, confidence, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                link["link_id"],
                link["canonical_name"],
                link["canonical_type"],
                link["surface_form"],
                link["transliteration"],
                link["english_meaning"],
                link["cultural_note"],
                json.dumps(sorted(set(link.get("source_speakers", []))), ensure_ascii=False),
                link.get("confidence", 0.85),
                link.get("status", "proposed"),
            ),
        )


def list_entity_links() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM entity_links ORDER BY canonical_type ASC, canonical_name ASC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["source_speakers"] = json.loads(d.pop("source_speakers_json") or "[]")
        out.append(d)
    return out


def update_entity_link_status(link_id: str, status: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE entity_links SET status = ? WHERE link_id = ?", (status, link_id))
    return cur.rowcount > 0


def replace_questions(event_id: str, questions: List[Dict[str, Any]]) -> None:
    with get_conn() as conn:
        # Preserve status of already-answered questions by target_slot
        answered_slots = {
            r["target_slot"]
            for r in conn.execute(
                "SELECT target_slot FROM questions WHERE event_id = ? AND status = 'answered'",
                (event_id,),
            ).fetchall()
        }
        conn.execute("DELETE FROM questions WHERE event_id = ? AND status != 'answered'", (event_id,))
        for q in questions:
            if q["target_slot"] in answered_slots:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO questions (
                    question_id, event_id, target_slot, priority_score,
                    uncertainty_reason, recommended_witness_id, recommended_witness_name,
                    why_this_witness, question_te, question_en, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    q["question_id"],
                    q["event_id"],
                    q["target_slot"],
                    q["priority_score"],
                    q["uncertainty_reason"],
                    q["recommended_witness_id"],
                    q["recommended_witness_name"],
                    q["why_this_witness"],
                    q["question_te"],
                    q["question_en"],
                    q.get("status", "open"),
                ),
            )


def list_questions(event_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if event_id:
            rows = conn.execute(
                "SELECT * FROM questions WHERE event_id = ? ORDER BY status DESC, priority_score DESC",
                (event_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM questions ORDER BY status DESC, priority_score DESC"
            ).fetchall()
    return [dict(r) for r in rows]


def mark_question_answered(question_id: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE questions SET status = 'answered' WHERE question_id = ?", (question_id,))


# ── Content Studio Keepsakes ──────────────────────────────────────────────────
def insert_keepsake(k: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO keepsakes
            (keepsake_id, family_id, event_id, title, language_code, narrator_voice,
             script_native, script_en, audio_base64, mime_type, engine, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                k["keepsake_id"],
                k.get("family_id", "FAM-DEMO"),
                k["event_id"],
                k["title"].strip(),
                k.get("language_code", "te-IN"),
                k.get("narrator_voice", "warm_grandparent"),
                k["script_native"],
                k["script_en"],
                k.get("audio_base64"),
                k.get("mime_type"),
                k.get("engine", "content-studio (sarvam-105b + bulbul)"),
                k.get("created_by", "Guest Demo"),
                k.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def list_keepsakes(family_id: str, event_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if event_id:
            rows = conn.execute(
                "SELECT * FROM keepsakes WHERE family_id = ? AND event_id = ? ORDER BY created_at DESC",
                (family_id, event_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM keepsakes WHERE family_id = ? ORDER BY created_at DESC",
                (family_id,),
            ).fetchall()
    return [dict(r) for r in rows]


def delete_keepsake(keepsake_id: str, family_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM keepsakes WHERE keepsake_id = ? AND family_id = ?",
            (keepsake_id, family_id),
        )
    return cur.rowcount > 0


# ── Cowork Collaborative Family Tasks ─────────────────────────────────────────
def upsert_cowork_task(t: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO cowork_tasks
            (task_id, family_id, event_id, title, detail, owner_name, priority,
             status, category, source_slot, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                t["task_id"],
                t.get("family_id", "FAM-DEMO"),
                t["event_id"],
                t["title"].strip(),
                (t.get("detail") or "").strip(),
                (t.get("owner_name") or "Family Archivist").strip(),
                t.get("priority", "medium"),
                t.get("status", "open"),
                t.get("category", "follow_up"),
                t.get("source_slot", ""),
                t.get("created_by", "Guest Demo"),
                t.get("created_at", datetime.now(timezone.utc).isoformat()),
            ),
        )


def list_cowork_tasks(family_id: str, event_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if event_id:
            rows = conn.execute(
                """
                SELECT * FROM cowork_tasks
                WHERE family_id = ? AND event_id = ?
                ORDER BY
                    CASE status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END,
                    CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                    created_at DESC
                """,
                (family_id, event_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM cowork_tasks WHERE family_id = ? ORDER BY created_at DESC",
                (family_id,),
            ).fetchall()
    return [dict(r) for r in rows]


def update_cowork_task(task_id: str, family_id: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    allowed = {"status", "owner_name", "priority", "title", "detail"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM cowork_tasks WHERE task_id = ? AND family_id = ?", (task_id, family_id)).fetchone()
        return dict(row) if row else None
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [task_id, family_id]
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE cowork_tasks SET {set_clause} WHERE task_id = ? AND family_id = ?", vals)
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM cowork_tasks WHERE task_id = ? AND family_id = ?", (task_id, family_id)).fetchone()
    return dict(row) if row else None


def delete_cowork_task(task_id: str, family_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM cowork_tasks WHERE task_id = ? AND family_id = ?",
            (task_id, family_id),
        )
    return cur.rowcount > 0
