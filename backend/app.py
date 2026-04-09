"""
IntelliRehab — FastAPI Backend
Serves the web UI, WebSocket live tracking, and video upload endpoints.
Uses step2_dtw_scoring.py for full rich scoring (shape_score, ROM, DTW, verdict).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import shutil, json, base64
from pathlib import Path
from urllib import request, error

import cv2
import numpy as np
from ultralytics import YOLO

# Full scoring engine (same as step3_webcam_test.py)
from step2_dtw_scoring import (
    score_repetition, load_template, canonical_exercise_name, EXERCISE_SETTINGS
)
from local_config import get_groq_api_key, get_groq_model

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="IntelliRehab API")

# Serve static web frontend
_static_dir = Path(__file__).resolve().parent.parent / "static"
if _static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")

@app.get("/")
async def root():
    return FileResponse(str(_static_dir / "index.html"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── YOLO ─────────────────────────────────────────────────────────────────────
print("Loading YOLO11-Pose model...")
_model_path = Path(__file__).parent.parent / "yolo11n-pose.pt"
yolo = YOLO(str(_model_path))
print("YOLO ready.")

# Keypoint indices
KP_L_HIP, KP_R_HIP = 11, 12
KP_L_SHOULDER, KP_R_SHOULDER = 5, 6
KP_L_ELBOW, KP_R_ELBOW = 7, 8
KP_L_KNEE, KP_R_KNEE = 13, 14
KP_L_ANKLE, KP_R_ANKLE = 15, 16
MIN_CONF = 0.3
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def angle_3pts(a, b, c):
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    cos_a = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-8)
    return float(np.degrees(np.arccos(np.clip(cos_a, -1, 1))))


def get_joint_angle(kps, side, exercise):
    ex = canonical_exercise_name(exercise)
    if ex in ("SHOULDER_ABDUCTION", "ARM_CIRCUMDUCTION"):
        if side == "LEFT":
            h, s, e = kps[KP_L_HIP], kps[KP_L_SHOULDER], kps[KP_L_ELBOW]
        else:
            h, s, e = kps[KP_R_HIP], kps[KP_R_SHOULDER], kps[KP_R_ELBOW]
        if h[2] < MIN_CONF or s[2] < MIN_CONF or e[2] < MIN_CONF:
            return None
        return angle_3pts((h[0], h[1]), (s[0], s[1]), (e[0], e[1]))
    else:  # ANKLE
        if side == "LEFT":
            k, a = kps[KP_L_KNEE], kps[KP_L_ANKLE]
        else:
            k, a = kps[KP_R_KNEE], kps[KP_R_ANKLE]
        if k[2] < MIN_CONF or a[2] < MIN_CONF:
            return None
        anchor = (a[0], a[1] + 120.0)
        return angle_3pts((k[0], k[1]), (a[0], a[1]), anchor)


def get_best_kps(result):
    if result.keypoints is None or len(result.keypoints) == 0:
        return None
    areas = result.boxes.xywh.cpu().numpy()[:, 2] * result.boxes.xywh.cpu().numpy()[:, 3]
    return result.keypoints.data.cpu().numpy()[int(np.argmax(areas))]


def sample_seq(seq, n=20):
    if not seq:
        return []
    step = max(1, len(seq) // n)
    return [round(float(v), 1) for v in seq[::step][:n]]


def build_llm_prompt(exercise, side, score, verdict, verdict_reason, details,
                     user_angles, template):
    report = details or {}
    user_sample = sample_seq(user_angles)
    tmpl_sample = sample_seq(template)
    peak_user = report.get("peak_angle_user_deg", "?")
    peak_tmpl = report.get("peak_angle_template_deg", "?")
    rom_user  = report.get("range_of_motion_deg", "?")
    rom_tmpl  = report.get("range_of_motion_template_deg", "?")
    dtw_norm  = report.get("normalized_dtw_distance", "?")
    shape     = report.get("shape_score", "?")

    return (
        "You are an expert physiotherapy coach analyzing rehabilitation exercise data.\n"
        "Return ONLY strict JSON — no markdown, no explanation:\n"
        "{\"title\": ..., \"score\": <int 0-100>, \"verdict\": \"PROPER\" or \"NEEDS WORK\","
        " \"summary\": ..., \"strengths\": [...], \"issues\": [...], \"next_step\": ..., \"coach_note\": ...}\n\n"
        f"Exercise: {exercise}  |  Side: {side}\n"
        f"DTW score: {score}/100  |  Verdict: {verdict}  |  Reason: {verdict_reason}\n"
        f"Shape score: {shape}/100  |  DTW normalized: {dtw_norm}\n"
        f"Peak angle — Patient: {peak_user}°, Template: {peak_tmpl}°\n"
        f"ROM — Patient: {rom_user}°, Template: {rom_tmpl}°\n\n"
        f"Patient trajectory (sampled °): {user_sample}\n"
        f"Template trajectory (sampled °): {tmpl_sample}\n\n"
        "Scoring rules:\n"
        "1. Patient peak > template peak = EXCELLENT ROM, reward it.\n"
        "2. Assess trajectory shape similarity (up-down pattern).\n"
        "3. score >= 70 → PROPER, 55-69 → borderline PROPER, < 55 → NEEDS WORK.\n"
        "4. Return 2-3 strengths and 0-2 issues. Keep summary <= 25 words.\n"
    )


def call_groq(prompt, api_key, model="llama-3.1-8b-instant"):
    body = json.dumps({
        "model": model,
        "temperature": 0.3,
        "max_tokens": 400,
        "messages": [
            {"role": "system", "content": "You are an expert physio coach. Return ONLY valid JSON, no markdown."},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = request.Request(
        GROQ_URL, data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = raw["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0]
        parsed = json.loads(content)
        llm_score = parsed.get("score")
        return parsed, int(llm_score) if isinstance(llm_score, (int, float)) else None
    except (error.URLError, error.HTTPError, json.JSONDecodeError, KeyError) as e:
        print(f"  [LLM] Error: {e}")
        return None, None


def fallback_llm(score, verdict, verdict_reason, exercise, details):
    peak_user = (details or {}).get("peak_angle_user_deg", 0)
    peak_tmpl = (details or {}).get("peak_angle_template_deg", 0)
    if verdict == "PROPER":
        summary = "Good repetition — movement closely matches the reference template."
        strengths = ["Correct peak range achieved", "Motion pattern matches template", "Good timing"]
        issues = []
        next_step = "Maintain consistency and increase reps gradually."
    else:
        summary = f"Rep needs improvement. {verdict_reason}."
        strengths = ["Motion was detected", "Attempt completed"]
        gap = peak_user - peak_tmpl if peak_user and peak_tmpl else 0
        if gap > 20:
            issues = ["Peak angle significantly exceeds template — check for trunk compensation"]
        elif gap < -20:
            issues = ["Insufficient range of motion — raise arm higher", "Complete the full arc of movement"]
        else:
            issues = [verdict_reason or "Motion pattern differs from template"]
        next_step = "Focus on matching the template's smooth arc."
    return {
        "title": "AI Coach Summary",
        "score": score,
        "verdict": verdict,
        "summary": summary,
        "strengths": strengths,
        "issues": issues,
        "next_step": next_step,
        "coach_note": "Keep it up — every rep improves your recovery!",
    }, None


def enrich_result(result, user_angles, template, exercise, side, api_key):
    """Add LLM coaching and blend scores into the full result dict."""
    score = result.get("score", 0)
    verdict = result.get("verdict", "NEEDS WORK")
    verdict_reason = result.get("verdict_reason", "")
    details = result.get("details", {})

    if score > 0 and api_key:
        prompt = build_llm_prompt(exercise, side, score, verdict, verdict_reason,
                                  details, user_angles, template)
        llm_parsed, llm_score = call_groq(prompt, api_key)
        if llm_parsed:
            llm_dict = llm_parsed
            if llm_score is not None:
                blended = int(round(0.40 * score + 0.60 * llm_score))
                result["score"] = max(blended, 1)
                llm_dict["score"] = llm_score
                llm_dict["verdict"] = llm_parsed.get("verdict", "PROPER" if llm_score >= 55 else "NEEDS WORK")
        else:
            llm_dict, _ = fallback_llm(score, verdict, verdict_reason, exercise, details)
    else:
        llm_dict, _ = fallback_llm(score, verdict, verdict_reason, exercise, details)

    result["llm"] = llm_dict
    result["exercise_label"] = exercise
    # Flatten for frontend convenience
    result.setdefault("normalized_dtw_distance", details.get("normalized_dtw_distance"))
    return result


# ── WebSocket Live Stream ─────────────────────────────────────────────────────
@app.websocket("/api/stream")
async def websocket_stream(websocket: WebSocket):
    await websocket.accept()
    user_angles, smoothed_angle = [], None
    total_frames = valid_frames = 0
    exercise, side = "Shoulder Abduction", "RIGHT"
    template, api_key = [], None

    try:
        # Config message
        cfg = json.loads(await websocket.receive_text())
        if cfg.get("type") == "start":
            exercise = cfg.get("exercise", "Shoulder Abduction")
            side = cfg.get("side", "RIGHT").upper()
            api_key = cfg.get("api_key") or get_groq_api_key()
            ex_canon = canonical_exercise_name(exercise)
            template = load_template(side, exercise=ex_canon)
            await websocket.send_text(json.dumps({
                "type": "info",
                "message": f"Session started: {exercise} ({side}) — {len(template)} frame template loaded"
            }))

        while True:
            msg = json.loads(await websocket.receive_text())

            if msg.get("type") == "frame":
                total_frames += 1
                b64 = msg.get("image", "")
                if "," in b64:
                    b64 = b64.split(",")[1]
                img_data = base64.b64decode(b64)
                frame = cv2.imdecode(np.frombuffer(img_data, np.uint8), cv2.IMREAD_COLOR)

                if frame is not None:
                    results = yolo(frame, verbose=False, imgsz=416)
                    kps = get_best_kps(results[0]) if results else None
                    if kps is not None:
                        angle = get_joint_angle(kps, side, exercise)
                        if angle is not None:
                            valid_frames += 1
                            smoothed_angle = angle if smoothed_angle is None else (0.75 * smoothed_angle + 0.25 * angle)
                            user_angles.append(smoothed_angle)
                            await websocket.send_text(json.dumps({
                                "type": "live_angle", "angle": round(smoothed_angle, 1)
                            }))
                            await websocket.send_text(json.dumps({
                                "type": "tracking_status",
                                "message": f"Tracking {exercise} ({side}) — {len(user_angles)} frames captured"
                            }))
                        else:
                            await websocket.send_text(json.dumps({
                                "type": "tracking_status",
                                "message": "Low joint confidence — move closer or face camera directly"
                            }))
                    else:
                        await websocket.send_text(json.dumps({
                            "type": "tracking_status", "message": "No person detected — stand fully in frame"
                        }))

            elif msg.get("type") == "stop":
                tracking_ratio = valid_frames / max(total_frames, 1)
                if len(user_angles) < 10 or tracking_ratio < 0.2:
                    result = {
                        "score": 0, "verdict": "ERROR", "shape_score": 0,
                        "dtw_distance": 0, "normalized_dtw_distance": 0,
                        "verdict_reason": "Too few tracked frames — keep upper body visible",
                        "feedback": "Not enough data to score. Try again with better lighting.",
                        "details": {},
                    }
                else:
                    # Full rich scoring — same engine as Python script
                    ex_canon = canonical_exercise_name(exercise)
                    result = score_repetition(user_angles, side, exercise=ex_canon, template=template)

                result = enrich_result(result, user_angles, template, exercise, side, api_key)

                await websocket.send_text(json.dumps({
                    "type": "final_result", "result": result
                }))
                break

    except WebSocketDisconnect:
        print("Client disconnected.")
    except Exception as e:
        import traceback; traceback.print_exc()
        try:
            await websocket.send_text(json.dumps({"type": "error", "message": str(e)}))
        except:
            pass


# ── Video Upload ──────────────────────────────────────────────────────────────
@app.post("/api/upload")
async def upload_video(
    file: UploadFile = File(...),
    exercise: str = Form("Shoulder Abduction"),
    side: str = Form("RIGHT"),
    api_key: str = Form(""),
):
    try:
        tmp = Path("temp_upload.mp4")
        with open(tmp, "wb") as f:
            shutil.copyfileobj(file.file, f)

        api_key = api_key or get_groq_api_key()
        side = side.upper()
        ex_canon = canonical_exercise_name(exercise)
        template = load_template(side, exercise=ex_canon)

        # Process video with YOLO
        cap = cv2.VideoCapture(str(tmp))
        angles = []
        smoothed = None
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            results = yolo(frame, verbose=False, imgsz=416)
            kps = get_best_kps(results[0]) if results else None
            if kps is not None:
                ang = get_joint_angle(kps, side, exercise)
                if ang is not None:
                    smoothed = ang if smoothed is None else (0.75 * smoothed + 0.25 * ang)
                    angles.append(smoothed)
        cap.release()
        if tmp.exists():
            tmp.unlink()

        if len(angles) < 10:
            return {"error": "Too few frames detected in video — ensure clear lighting and visible upper body"}

        result = score_repetition(angles, side, exercise=ex_canon, template=template)
        result = enrich_result(result, angles, template, exercise, side, api_key)
        return {"type": "final_result", "result": result}
    except Exception as e:
        import traceback; traceback.print_exc()
        return {"error": str(e)}
