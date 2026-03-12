# Student Attention Monitor — MVP

> Hackathon project · Domain: Software · Theme: EdTech & SkillTech
> Problem: Monitor student engagement during online classes using computer vision and provide live feedback to teachers.

---

## How it works

```
Student Laptop (Webcam)
       ↓  MediaPipe FaceMesh (runs 100% locally)
  Engagement Engine  →  score 0–100 + reasons + spoof detection
       ↓  writes every 2 seconds
  data/session_data.json
       ↓  Streamlit polls
Teacher Dashboard  (localhost:8501)
  → Live gauge · Line chart · Alerts · Session summary
```

**Privacy guarantee:** Only numbers (score + text reasons) are written to disk. No video, no images, no raw face data ever leaves the student's device.

---

## Quick start

### 1. Install dependencies (once)
```bash
pip install -r requirements.txt
```

### 2. Run — open two terminals

**Terminal 1 — Student side**
```bash
python student_client/main.py --name "Your Name"
```
Optional flags:
- `--name "Alice"` — student name shown on dashboard (default: Student)
- `--cam 1`        — use a different webcam index (default: 0)

**Terminal 2 — Teacher side**
```bash
streamlit run teacher_dashboard/app.py
```
Open `http://localhost:8501` in any browser.

---

## What gets detected

| Signal | How | Alert |
|--------|-----|-------|
| Drowsiness / eyes closed | Eye Aspect Ratio (EAR) | Score −35 |
| Yawning | Mouth Aspect Ratio (MAR) | Score −25 |
| Looking away (phone / other screen) | Iris position via MediaPipe | Score −30 |
| Head turned away | Nose-tip horizontal offset | Score −25 |
| No face visible | Face not detected | Score → 0 |
| **Fake/static video feed** | Frame similarity + blink absence | Score → 0 + spoofing alert |

### Engagement levels
| Score | Colour | Status |
|-------|--------|--------|
| 70–100 | Green | Attentive |
| 40–69  | Orange | Distracted |
| 0–39   | Red    | Not engaged |

---

## Project structure

```
student-attention-monitor-mvp/
├── config.py                  ← all thresholds & file paths
├── requirements.txt
├── utils/
│   └── metrics.py             ← EAR, MAR, gaze, head pose, fake-video logic
├── student_client/
│   └── main.py                ← webcam loop + JSON writer
├── teacher_dashboard/
│   └── app.py                 ← Streamlit live dashboard
└── data/                      ← auto-created at runtime
    ├── session_data.json      ← live shared data
    └── session_log.csv        ← saved at session end
```

---

## Tuning thresholds

Edit `config.py`:

```python
EAR_THRESHOLD       = 0.22   # lower = less sensitive to eye closure
MAR_THRESHOLD       = 0.60   # higher = less sensitive to yawning
DISTRACTED_SECONDS  = 10     # seconds before "prolonged distraction" alert
```

---

## Tech stack

| Component | Library |
|-----------|---------|
| Face + iris tracking | MediaPipe FaceMesh |
| Camera capture | OpenCV |
| Teacher UI | Streamlit + Plotly |
| Data exchange | Local JSON file |

No GPU required. Runs on any laptop with a webcam.
