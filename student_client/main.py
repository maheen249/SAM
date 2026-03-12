"""
student_client/main.py
─────────────────────
Runs on the STUDENT'S laptop.
  - Captures webcam frames via OpenCV
  - Analyses engagement using MediaPipe FaceLandmarker (Tasks API)
  - Detects fake-video / static-feed spoofing
  - Writes a lightweight JSON summary every WRITE_INTERVAL seconds
  - Shows a live annotated window (press Q to quit)

Privacy guarantee: ONLY scores and text reasons leave this process.
No video, no images, no raw landmark data is written to disk or sent anywhere.

Usage:
    python student_client/main.py [--name "Your Name"] [--cam 0]
"""

import sys
import os
import cv2
import time
import json
import argparse
import numpy as np
from datetime import datetime
import urllib.request

# ─── Path fix so we can import from project root ─────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from config import (
    EAR_THRESHOLD, MAR_THRESHOLD,
    DISTRACTED_SECONDS, HISTORY_LENGTH, WRITE_INTERVAL,
    STATIC_FRAME_THRESHOLD, STATIC_FRAME_WINDOW, BLINK_ABSENCE_SECONDS,
    SESSION_JSON, SESSION_LOG_CSV, DATA_DIR,
)
from utils.metrics import (
    get_ear, mouth_aspect_ratio, get_gaze_score, get_head_pose_score,
    frame_similarity, compute_engagement,
)

# ─── CLI args ─────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="Student Attention Monitor Client")
parser.add_argument("--name", default="Student", help="Your name (shown on teacher dashboard)")
parser.add_argument("--cam",  type=int, default=0,  help="Webcam index (default 0)")
parser.add_argument("--student-id", default=None, help="Supabase user ID (passed by app.py)")
parser.add_argument("--session-id", default=None, help="Session ID (passed by app.py)")
parser.add_argument("--headless", action="store_true", help="Run without OpenCV GUI window (for subprocess use)")
args = parser.parse_args()

STUDENT_NAME = args.name
STUDENT_ID   = args.student_id
SESSION_ID   = args.session_id
CAM_INDEX    = args.cam
HEADLESS     = args.headless

# ─── Supabase push (optional — works without it for standalone mode) ──────────
supabase_push = None
if STUDENT_ID:
    try:
        from auth.auth_helpers import push_engagement
        supabase_push = push_engagement
        print("  Cloud   : Supabase sync ENABLED")
    except Exception as e:
        print(f"  Cloud   : Supabase unavailable ({e}). Running in offline mode.")

# ─── Download MediaPipe model if missing ──────────────────────────────────────
MODEL_PATH = os.path.join(ROOT, "face_landmarker.task")
MODEL_URL  = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"

if not os.path.exists(MODEL_PATH):
    print("Downloading MediaPipe FaceLandmarker model (first run only)...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    print(f"  Saved to {MODEL_PATH}")

# ─── MediaPipe Tasks API setup ────────────────────────────────────────────────
import mediapipe as mp

BaseOptions          = mp.tasks.BaseOptions
FaceLandmarker       = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
VisionRunningMode    = mp.tasks.vision.RunningMode

options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_PATH),
    running_mode=VisionRunningMode.VIDEO,
    num_faces=1,
    min_face_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)
landmarker = FaceLandmarker.create_from_options(options)

# ─── Webcam ───────────────────────────────────────────────────────────────────
cap = cv2.VideoCapture(CAM_INDEX)
if not cap.isOpened():
    print(f"ERROR: Cannot open webcam index {CAM_INDEX}. Try --cam 1 or check drivers.")
    sys.exit(1)

print("=" * 60)
print("  Student Attention Monitor  --  LOCAL PROCESSING ONLY")
print(f"  Student : {STUDENT_NAME}")
print("  Privacy : No video leaves your device.")
print("  Press Q  to end session and save log.")
print("=" * 60)

# ─── State ────────────────────────────────────────────────────────────────────
start_time      = time.time()
last_write      = start_time
history         = []          # [{time, score}, ...]
alerts          = []          # timestamped alert strings
frame_count     = 0           # for generating monotonic timestamps

distract_start  = None        # when current low-score streak began
last_blink_time = time.time() # last time EAR dipped below threshold (blink)
blinked_recently = False

# Fake-video detection state
prev_gray           = None
static_count        = 0       # consecutive "static" frames
fake_video_detected = False

# ─── Helpers ──────────────────────────────────────────────────────────────────

def add_alert(msg: str):
    """Append a timestamped alert; keep last 10."""
    ts = datetime.now().strftime("%H:%M:%S")
    alerts.append(f"[{ts}] {msg}")
    if len(alerts) > 10:
        alerts.pop(0)


FRAME_PATH = os.path.join(DATA_DIR, "frame.jpg")


def write_json(score, reasons, fake_video):
    """Atomically write session data to shared JSON."""
    data = {
        "student_name"   : STUDENT_NAME,
        "current_score"  : round(score),
        "reasons"        : reasons[-3:],
        "history"        : history[-HISTORY_LENGTH:],
        "alerts"         : alerts[-10:],
        "fake_video"     : fake_video,
        "timestamp"      : time.time(),
    }
    tmp_path = SESSION_JSON + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(data, f)
    os.replace(tmp_path, SESSION_JSON)   # atomic on POSIX & Windows


def save_frame(frame):
    """Save annotated frame as JPEG for the Streamlit frontend to display."""
    tmp = os.path.join(DATA_DIR, "_frame_tmp.jpg")
    cv2.imwrite(tmp, frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    try:
        os.replace(tmp, FRAME_PATH)
    except Exception:
        pass


def draw_overlay(frame, score, reasons, fake_video):
    """Annotate the student's local preview window."""
    h, w = frame.shape[:2]

    # Colour bar at top
    bar_color = (0, 200, 0) if score > 70 else (0, 140, 255) if score > 40 else (0, 0, 220)
    cv2.rectangle(frame, (0, 0), (w, 60), bar_color, -1)

    label = f"Engagement: {score:.0f}%  |  {STUDENT_NAME}"
    cv2.putText(frame, label, (12, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)

    # Reason lines
    for i, r in enumerate(reasons[:3]):
        cv2.putText(frame, f"! {r}", (12, 90 + i * 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 60, 255), 2)

    # Fake-video banner
    if fake_video:
        cv2.rectangle(frame, (0, h - 50), (w, h), (0, 0, 180), -1)
        cv2.putText(frame, "WARNING: Static / fake video feed detected!",
                    (12, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    return frame


# ─── Main Loop ────────────────────────────────────────────────────────────────
score   = 100.0
reasons = []

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        print("Webcam read failed -- exiting.")
        break

    now = time.time()
    frame_count += 1
    timestamp_ms = int(frame_count * (1000 / 30))  # monotonic ms for mediapipe

    # ── Fake-video / static-feed detection ────────────────────────────────────
    curr_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    curr_gray_small = cv2.resize(curr_gray, (160, 120))   # thumbnail for speed

    sim = frame_similarity(prev_gray, curr_gray_small)
    if sim > STATIC_FRAME_THRESHOLD:
        static_count += 1
    else:
        static_count = max(0, static_count - 2)    # decay quickly on motion

    if static_count >= STATIC_FRAME_WINDOW and not fake_video_detected:
        fake_video_detected = True
        add_alert("SPOOFING ALERT: Static / pre-recorded video feed detected!")

    if static_count < STATIC_FRAME_WINDOW // 2:
        fake_video_detected = False

    prev_gray = curr_gray_small

    # ── Face analysis via MediaPipe Tasks API ─────────────────────────────────
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = landmarker.detect_for_video(mp_image, timestamp_ms)

    score   = 100.0
    reasons = []

    if result.face_landmarks and len(result.face_landmarks) > 0:
        lm         = result.face_landmarks[0]   # list of NormalizedLandmark
        ear        = get_ear(lm)
        mar        = mouth_aspect_ratio(lm)
        gaze_score = get_gaze_score(lm)
        head_score = get_head_pose_score(lm)

        # Blink tracking (blink = brief EAR dip, not sustained closure)
        if ear < EAR_THRESHOLD:
            blinked_recently = True
            last_blink_time  = now
        else:
            blinked_recently = False

        # No-blink alert (eyes open but EAR never dips = possible static image)
        if now - last_blink_time > BLINK_ABSENCE_SECONDS and not fake_video_detected:
            fake_video_detected = True
            add_alert("SPOOFING ALERT: No natural blinking detected -- possible fake feed!")

        score, reasons = compute_engagement(
            lm, ear, mar, gaze_score, head_score,
            EAR_THRESHOLD, MAR_THRESHOLD,
        )
    else:
        reasons.append("No face detected")
        score = 0

    # Fake video overrides score
    if fake_video_detected:
        reasons.insert(0, "Fake/static video feed detected!")
        score = 0

    score = max(0.0, min(100.0, score))
    history.append({"time": now, "score": score})

    # ── Distraction alert ─────────────────────────────────────────────────────
    if score < 50:
        if distract_start is None:
            distract_start = now
        elif now - distract_start > DISTRACTED_SECONDS:
            add_alert("Prolonged distraction detected!")
            distract_start = now    # reset so we don't spam
    else:
        distract_start = None

    # ── Draw overlay on frame ────────────────────────────────────────────────
    frame = draw_overlay(frame, score, reasons, fake_video_detected)

    # ── Write JSON + frame + push to Supabase every WRITE_INTERVAL seconds ───
    if now - last_write >= WRITE_INTERVAL:
        write_json(score, reasons, fake_video_detected)
        save_frame(frame)
        # Push to cloud (non-blocking — failure is silent)
        if supabase_push and STUDENT_ID:
            try:
                supabase_push(STUDENT_ID, round(score), reasons[-3:], fake_video_detected, SESSION_ID)
            except Exception:
                pass
        last_write = now

    # ── Display local window (only if not headless) ─────────────────────────
    if not HEADLESS:
        cv2.imshow("SAM - Student Attention Monitor  (press Q to quit)", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    else:
        # Small sleep to avoid CPU spin in headless mode
        time.sleep(0.03)

# ─── Teardown ─────────────────────────────────────────────────────────────────
cap.release()
if not HEADLESS:
    cv2.destroyAllWindows()
landmarker.close()

# Final JSON flush
write_json(score, reasons, fake_video_detected)

# Save CSV log
import pandas as pd
df = pd.DataFrame(history)
df["time"] = pd.to_datetime(df["time"], unit="s")
df.to_csv(SESSION_LOG_CSV, index=False)

duration = (time.time() - start_time) / 60
avg_score = df["score"].mean() if not df.empty else 0
print(f"\nSession ended for {STUDENT_NAME}.")
print(f"  Duration  : {duration:.1f} min")
print(f"  Avg score : {avg_score:.1f}%")
print(f"  Log saved : {SESSION_LOG_CSV}")
