# ─── Engagement Thresholds ───────────────────────────────────────────────────
EAR_THRESHOLD        = 0.22   # Eye Aspect Ratio — below this = eyes closed / drowsy
MAR_THRESHOLD        = 0.60   # Mouth Aspect Ratio — above this = yawning
GAZE_THRESHOLD       = 0.25   # Normalised horizontal iris offset
HEAD_TURN_THRESHOLD  = 0.20   # Normalised nose-centre offset

# ─── Scoring Penalties ───────────────────────────────────────────────────────
PENALTY_DROWSY       = 35
PENALTY_YAWN         = 25
PENALTY_GAZE         = 30
PENALTY_HEAD         = 25

# ─── Alert & History Settings ────────────────────────────────────────────────
DISTRACTED_SECONDS   = 10     # Consecutive low-score seconds before alert fires
HISTORY_LENGTH       = 150    # Data points kept in memory (~5 min at 2-sec writes)
WRITE_INTERVAL       = 2      # Seconds between JSON writes

# ─── Fake-Video / Static-Feed Detection ──────────────────────────────────────
STATIC_FRAME_THRESHOLD  = 0.997  # Must be nearly pixel-identical to flag (sitting still won't trigger)
STATIC_FRAME_WINDOW     = 90     # ~3 seconds of identical frames before flagging
BLINK_ABSENCE_SECONDS   = 45     # No blink for 45 sec → suspicious (people blink every 4-6 sec normally)

# ─── File Paths ──────────────────────────────────────────────────────────────
import os
BASE_DIR        = os.path.dirname(os.path.abspath(__file__))
DATA_DIR        = os.path.join(BASE_DIR, "data")
SESSION_JSON    = os.path.join(DATA_DIR, "session_data.json")
SESSION_LOG_CSV = os.path.join(DATA_DIR, "session_log.csv")
os.makedirs(DATA_DIR, exist_ok=True)

# ─── Supabase ────────────────────────────────────────────────────────────────
from dotenv import load_dotenv
load_dotenv(os.path.join(BASE_DIR, ".env"))
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
