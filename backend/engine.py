import json
import numpy as np
import urllib.request
import cv2
from ultralytics import YOLO
from fastdtw import fastdtw
from scipy.spatial.distance import euclidean
from pathlib import Path
import os

# COCO-Pose keypoint indices (17-keypoint model)
KP_MAP = {
    "LEFT":  (11, 5, 7),   # L_Hip, L_Shoulder, L_Elbow
    "RIGHT": (12, 6, 8),   # R_Hip, R_Shoulder, R_Elbow
}

# ==============================================================================
# 1. MATHEMATICAL CALCULATION LAYER
# ==============================================================================
def calculate_joint_angle(a: tuple, b: tuple, c: tuple) -> float:
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    norm_ba = np.linalg.norm(ba)
    norm_bc = np.linalg.norm(bc)
    if norm_ba < 1e-6 or norm_bc < 1e-6:
        return 0.0
    cos_angle = np.dot(ba, bc) / (norm_ba * norm_bc)
    return float(np.degrees(np.arccos(np.clip(cos_angle, -1.0, 1.0))))

# ==============================================================================
# 2. DETERMINISTIC SCORING ALGORITHM
# ==============================================================================
def score_repetition_dtw(user_angles: list[float], master_angles: list[float]) -> dict:
    if len(user_angles) < 5 or len(master_angles) < 5:
        return {
            "score": 0,
            "verdict": "ERROR",
            "reason": "Insufficient tracking data.",
            "metrics": {
                "user_peak_deg": 0.0,
                "master_peak_deg": 0.0,
                "peak_variance_deg": 0.0,
                "dtw_normalized": 0.0,
            },
        }

    a = np.array(user_angles, dtype=np.float32).reshape(-1, 1)
    b = np.array(master_angles, dtype=np.float32).reshape(-1, 1)
    raw_distance, _ = fastdtw(a, b, dist=euclidean)

    norm_dist = float(raw_distance) / max(len(user_angles), len(master_angles))
    MAX_TOLERABLE_DIST = 35.0  
    score = 100.0 * (1.0 - (norm_dist / MAX_TOLERABLE_DIST))
    score = int(np.clip(round(score), 0, 100))
    
    user_peak = float(np.max(user_angles))
    master_peak = float(np.max(master_angles))
    peak_delta = user_peak - master_peak
    
    verdict = "PROPER" if score >= 70 and abs(peak_delta) <= 25 else "NEEDS WORK"
    
    return {
        "score": score,
        "verdict": verdict,
        "metrics": {
            "user_peak_deg": round(user_peak, 1),
            "master_peak_deg": round(master_peak, 1),
            "peak_variance_deg": round(peak_delta, 1),
            "dtw_normalized": round(norm_dist, 2)
        }
    }

# ==============================================================================
# 3. LLM FORMATTING LAYER
# ==============================================================================
def generate_llm_prompt(score_data: dict, exercise_name: str) -> str:
    metrics = score_data.get("metrics", {})
    return (
        "You are an encouraging physiotherapy coach for a gamified rehab app.\n"
        "Important Rule: DO NOT calculate or estimate any scores. The score and verdict "
        "have already been calculated deterministically by our tracking engine.\n\n"
        f"Exercise Evaluated: {exercise_name}\n"
        f"Final Computed Score: {score_data['score']}/100\n"
        f"Verdict: {score_data['verdict']}\n\n"
        "Mathematical Deviations Tracked:\n"
        f"- The user's maximum flex was {metrics.get('user_peak_deg', 0)} degrees.\n"
        f"- The master template max flex is {metrics.get('master_peak_deg', 0)} degrees.\n"
        f"- Variance: {metrics.get('peak_variance_deg', 0)} degrees.\n\n"
        "Task: Based strictly on these metrics, provide 2 short sentences of coaching. "
        "If the variance is negative, tell them to stretch further; if positive, tell them to not hyperextend. "
        "Keep it positive, gamified, and human-readable. Do not output anything but the coaching text."
    )

def get_llm_coaching(prompt: str, api_key: str) -> str:
    if not api_key:
        return "Local Fallback: Good effort! Try to match the template range closer next time."

    body = json.dumps({
        "model": "llama-3.1-8b-instant", 
        "temperature": 0.2,
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST"
    )
    
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            return data["choices"][-1]["message"]["content"]
    except Exception as e:
        return f"Coaching unreachable at the moment. Focus on range matching! Error: {e}"

# ==============================================================================
# 4. MAIN VIDEO PIPELINE (For API usage)
# ==============================================================================
def load_template(exercise: str, side: str) -> list[float]:
    # Try different combinations, default to left/right master template
    ex_formatted = exercise.lower().replace(" ", "_")
    side_formatted = side.lower()
    
    proj_dir = Path(__file__).parent.parent
    templates_dir = proj_dir / "templates"
    
    candidates = [
        f"{ex_formatted}_{side_formatted}_master_template.json",
        f"{side_formatted}_master_template.json",
        "right_master_template.json" # Fallback
    ]
    
    for c in candidates:
        p = templates_dir / c
        if p.exists():
            with open(p, "r") as f:
                data = json.load(f)
                return data["angle_sequence"]
    
    # Fallback dummy logic if templates not found
    print("Warning: Template not found, using dummy.")
    return [40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0, 90.0, 80.0, 60.0, 40.0]

def analyze_video(video_path: str, exercise: str, side: str, api_key: str = None) -> dict:
    side = side.upper()
    if side not in KP_MAP:
        side = "RIGHT"
        
    master_template = load_template(exercise, side)
    
    cap = cv2.VideoCapture(video_path)
    # yolo11n-pose.pt needs to be in project root
    model_path = Path(__file__).parent.parent / "yolo11n-pose.pt"
    model = YOLO(str(model_path))
    
    user_tracked_angles = []
    
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        
        results = model(frame, verbose=False)
        
        if results and results[0].keypoints is not None and len(results[0].keypoints) > 0:
            boxes = results[0].boxes.xywh.cpu().numpy()
            areas = boxes[:, 2] * boxes[:, 3]
            best_idx = int(np.argmax(areas))
            
            kps = results[0].keypoints.data.cpu().numpy()[best_idx]
            
            h_idx, s_idx, e_idx = KP_MAP[side]
            hip, shoulder, elbow = kps[h_idx], kps[s_idx], kps[e_idx]
            
            if hip[2] > 0.3 and shoulder[2] > 0.3 and elbow[2] > 0.3:
                angle = calculate_joint_angle(
                    (hip[0], hip[1]), 
                    (shoulder[0], shoulder[1]), 
                    (elbow[0], elbow[1])
                )
                user_tracked_angles.append(angle)
                
    cap.release()
    
    scoring_result = score_repetition_dtw(user_tracked_angles, master_template)
    
    if scoring_result["score"] > 0:
        llm_prompt = generate_llm_prompt(scoring_result, exercise)
        final_feedback = get_llm_coaching(llm_prompt, api_key)
        scoring_result["feedback"] = final_feedback
    else:
        scoring_result["feedback"] = "Could not track the exercise in the video. Please try again."
        
    return scoring_result
