"""
auth/auth_helpers.py
────────────────────
Supabase Auth + profiles + session management helpers.
"""

import random
import string
from auth.supabase_client import get_supabase


# ─── Auth ─────────────────────────────────────────────────────────────────────

def sign_up(email: str, password: str, full_name: str, role: str) -> dict:
    sb = get_supabase()
    try:
        res = sb.auth.sign_up({"email": email, "password": password})
        user = res.user
        if user is None:
            return {"success": False, "error": "Registration failed. Check your email for confirmation."}
        sb.table("profiles").insert({
            "id": user.id, "email": email,
            "full_name": full_name, "role": role,
        }).execute()
        return {"success": True, "user_id": user.id}
    except Exception as e:
        msg = str(e)
        if "already registered" in msg.lower() or "already been registered" in msg.lower():
            return {"success": False, "error": "This email is already registered. Please log in."}
        return {"success": False, "error": msg}


def sign_in(email: str, password: str) -> dict:
    sb = get_supabase()
    try:
        res = sb.auth.sign_in_with_password({"email": email, "password": password})
        user = res.user
        if user is None:
            return {"success": False, "error": "Invalid email or password."}
        profile = (
            sb.table("profiles").select("full_name, role")
            .eq("id", user.id).single().execute()
        )
        data = profile.data
        return {
            "success": True, "user_id": user.id, "email": email,
            "full_name": data["full_name"], "role": data["role"],
        }
    except Exception as e:
        msg = str(e)
        if "invalid" in msg.lower() or "credentials" in msg.lower():
            return {"success": False, "error": "Invalid email or password."}
        return {"success": False, "error": msg}


def sign_out() -> None:
    try:
        get_supabase().auth.sign_out()
    except Exception:
        pass


# ─── Session Management ──────────────────────────────────────────────────────

def _generate_code(length: int = 6) -> str:
    """Generate a random alphanumeric session code (uppercase)."""
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


def create_session(teacher_id: str, name: str) -> dict:
    """
    Teacher creates a new class session.
    Returns {"success": True, "session_id": ..., "session_code": ...} or error.
    """
    sb = get_supabase()
    # End any existing active session for this teacher first
    try:
        sb.table("sessions").update({"is_active": False}).eq(
            "teacher_id", teacher_id
        ).eq("is_active", True).execute()
    except Exception:
        pass

    code = _generate_code()
    try:
        res = sb.table("sessions").insert({
            "teacher_id": teacher_id,
            "name": name,
            "session_code": code,
            "is_active": True,
        }).execute()
        row = res.data[0] if res.data else None
        if row:
            return {"success": True, "session_id": row["id"], "session_code": code}
        return {"success": False, "error": "Failed to create session."}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_active_session(teacher_id: str) -> dict | None:
    """Return the teacher's currently active session, or None."""
    sb = get_supabase()
    try:
        res = (
            sb.table("sessions").select("*")
            .eq("teacher_id", teacher_id)
            .eq("is_active", True)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None
    except Exception:
        return None


def end_session(session_id: str) -> bool:
    """End a session (set is_active = false)."""
    sb = get_supabase()
    try:
        sb.table("sessions").update({"is_active": False}).eq("id", session_id).execute()
        # Mark all participants as not monitoring
        sb.table("session_participants").update({"is_monitoring": False}).eq(
            "session_id", session_id
        ).execute()
        return True
    except Exception:
        return False


def join_session(session_code: str, student_id: str) -> dict:
    """
    Student joins a session using a 6-char code.
    Returns {"success": True, "session_id": ..., "session_name": ..., "teacher_name": ...}
    """
    sb = get_supabase()
    try:
        # Find the session
        res = (
            sb.table("sessions").select("*, profiles(full_name)")
            .eq("session_code", session_code.upper().strip())
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        if not res.data:
            return {"success": False, "error": "Invalid session code or session has ended."}

        session = res.data[0]
        session_id = session["id"]
        teacher_name = session.get("profiles", {}).get("full_name", "Teacher")

        # Check if already joined
        existing = (
            sb.table("session_participants").select("id")
            .eq("session_id", session_id)
            .eq("student_id", student_id)
            .execute()
        )
        if existing.data:
            # Re-activate monitoring
            sb.table("session_participants").update({"is_monitoring": True}).eq(
                "session_id", session_id
            ).eq("student_id", student_id).execute()
        else:
            sb.table("session_participants").insert({
                "session_id": session_id,
                "student_id": student_id,
                "is_monitoring": True,
            }).execute()

        return {
            "success": True,
            "session_id": session_id,
            "session_name": session["name"],
            "teacher_name": teacher_name,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def leave_session(session_id: str, student_id: str) -> bool:
    """Student leaves / stops monitoring in a session."""
    sb = get_supabase()
    try:
        sb.table("session_participants").update({"is_monitoring": False}).eq(
            "session_id", session_id
        ).eq("student_id", student_id).execute()
        return True
    except Exception:
        return False


def get_session_students(session_id: str) -> list:
    """
    Get all students in a session with their latest engagement score.
    Returns list of dicts: [{student_id, full_name, score, reasons, fake_video, is_monitoring, last_update}, ...]
    """
    sb = get_supabase()
    try:
        # Get participants
        parts = (
            sb.table("session_participants")
            .select("student_id, is_monitoring, profiles(full_name)")
            .eq("session_id", session_id)
            .execute()
        )
        if not parts.data:
            return []

        results = []
        for p in parts.data:
            sid = p["student_id"]
            name = p.get("profiles", {}).get("full_name", "Unknown")

            # Get latest engagement log for this student in this session
            log = (
                sb.table("engagement_logs")
                .select("score, reasons, fake_video, created_at")
                .eq("student_id", sid)
                .eq("session_id", session_id)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            latest = log.data[0] if log.data else None

            results.append({
                "student_id": sid,
                "full_name": name,
                "is_monitoring": p["is_monitoring"],
                "score": latest["score"] if latest else None,
                "reasons": latest.get("reasons", []) if latest else [],
                "fake_video": latest.get("fake_video", False) if latest else False,
                "last_update": latest["created_at"] if latest else None,
            })
        return results
    except Exception:
        return []


def get_session_engagement(session_id: str, student_id: str, limit: int = 150) -> list:
    """Fetch engagement history for a student within a specific session."""
    sb = get_supabase()
    try:
        res = (
            sb.table("engagement_logs")
            .select("score, reasons, fake_video, created_at")
            .eq("session_id", session_id)
            .eq("student_id", student_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return res.data or []
    except Exception:
        return []


# ─── Engagement Push (session-aware) ─────────────────────────────────────────

def push_engagement(student_id: str, score: int, reasons: list,
                    fake_video: bool, session_id: str | None = None) -> bool:
    """Insert one engagement data point into Supabase."""
    sb = get_supabase()
    try:
        row = {
            "student_id": student_id,
            "score": score,
            "reasons": reasons,
            "fake_video": fake_video,
        }
        if session_id:
            row["session_id"] = session_id
        sb.table("engagement_logs").insert(row).execute()
        return True
    except Exception:
        return False


# ─── Legacy (kept for backward compat) ───────────────────────────────────────

def get_live_engagement(student_id: str | None = None, limit: int = 150) -> list:
    sb = get_supabase()
    query = (
        sb.table("engagement_logs")
        .select("*, profiles(full_name, email)")
        .order("created_at", desc=True)
        .limit(limit)
    )
    if student_id:
        query = query.eq("student_id", student_id)
    res = query.execute()
    return res.data or []


def get_all_students() -> list:
    sb = get_supabase()
    res = sb.table("profiles").select("id, email, full_name").eq("role", "student").execute()
    return res.data or []
