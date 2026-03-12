"""
metrics.py — Core engagement signal computations.

All functions accept MediaPipe FaceMesh landmark objects and return
normalised float scores or boolean flags. No OpenCV or I/O here.
"""

import numpy as np


# ─── Eye Aspect Ratio (EAR) ──────────────────────────────────────────────────
# Standard Soukupová & Čech formula (CVPR 2016).
# Index order: [outer, top1, top2, inner, bot2, bot1]

LEFT_EYE_IDX  = [33,  160, 158, 133, 153, 144]
RIGHT_EYE_IDX = [362, 385, 387, 263, 373, 380]


def _lm(landmarks, idx):
    """Return (x, y) ndarray for a single landmark index."""
    return np.array([landmarks[idx].x, landmarks[idx].y])


def eye_aspect_ratio(landmarks, eye_indices):
    A = np.linalg.norm(_lm(landmarks, eye_indices[1]) - _lm(landmarks, eye_indices[5]))
    B = np.linalg.norm(_lm(landmarks, eye_indices[2]) - _lm(landmarks, eye_indices[4]))
    C = np.linalg.norm(_lm(landmarks, eye_indices[0]) - _lm(landmarks, eye_indices[3]))
    return (A + B) / (2.0 * C + 1e-6)


def get_ear(landmarks):
    """Average EAR across both eyes."""
    return (eye_aspect_ratio(landmarks, LEFT_EYE_IDX) +
            eye_aspect_ratio(landmarks, RIGHT_EYE_IDX)) / 2.0


# ─── Mouth Aspect Ratio (MAR) ─────────────────────────────────────────────────

def mouth_aspect_ratio(landmarks):
    """
    Vertical mouth opening normalised by horizontal mouth width.
    MediaPipe indices: 13 (upper inner lip), 14 (lower inner lip),
                       78 (left corner), 308 (right corner).
    """
    vertical   = abs(landmarks[13].y - landmarks[14].y)
    horizontal = abs(landmarks[78].x - landmarks[308].x)
    return vertical / (horizontal + 1e-6)


# ─── Gaze Score ───────────────────────────────────────────────────────────────

def get_gaze_score(landmarks):
    """
    Score 0–1 measuring whether the student is looking at the screen.
    Uses left iris centre (landmark 468) relative to the eye corner midpoint.
    Falls back to head pose if iris landmarks are unavailable.
    Returns 1.0 = looking straight, 0.0 = looking far away.
    """
    if len(landmarks) <= 468:
        # No iris landmarks — fall back to head pose as proxy
        return get_head_pose_score(landmarks)
    iris_x      = landmarks[468].x
    eye_mid_x   = (landmarks[33].x + landmarks[133].x) / 2.0
    offset      = abs(iris_x - eye_mid_x)
    if offset < 0.25:
        return 1.0
    return max(0.0, 1.0 - (offset - 0.25) / 0.15)


# ─── Head Pose Score ──────────────────────────────────────────────────────────

def get_head_pose_score(landmarks):
    """
    Score 0–1 measuring whether the head is facing forward.
    Uses nose tip (landmark 1) horizontal deviation from 0.5 (centre).
    """
    nose_x = landmarks[1].x
    offset = abs(nose_x - 0.5)
    if offset < 0.20:
        return 1.0
    return max(0.0, 1.0 - (offset - 0.20) / 0.15)


# ─── Static / Fake-Video Detection ───────────────────────────────────────────

def frame_similarity(prev_gray, curr_gray):
    """
    Normalised pixel-difference similarity between two grayscale frames.
    Returns 1.0 if frames are identical, 0.0 if completely different.
    Uses simple normalised absolute difference (fast, no scipy needed).
    """
    if prev_gray is None or curr_gray is None:
        return 0.0
    if prev_gray.shape != curr_gray.shape:
        return 0.0
    diff = np.abs(prev_gray.astype(np.float32) - curr_gray.astype(np.float32))
    return 1.0 - (diff.mean() / 255.0)


# ─── Composite Engagement Score ───────────────────────────────────────────────

def compute_engagement(landmarks, ear, mar, gaze_score, head_score,
                       ear_thresh, mar_thresh):
    """
    Returns (score: float 0–100, reasons: list[str]).
    Deductions are independent and additive.
    """
    from config import PENALTY_DROWSY, PENALTY_YAWN, PENALTY_GAZE, PENALTY_HEAD

    score   = 100.0
    reasons = []

    if ear < ear_thresh:
        score -= PENALTY_DROWSY
        reasons.append("Eyes closed / drowsy")

    if mar > mar_thresh:
        score -= PENALTY_YAWN
        reasons.append("Yawning detected")

    if gaze_score < 0.7:
        score -= PENALTY_GAZE
        reasons.append("Looking away (phone / other screen)")

    if head_score < 0.7:
        score -= PENALTY_HEAD
        reasons.append("Head turned away")

    return max(0.0, min(100.0, score)), reasons
