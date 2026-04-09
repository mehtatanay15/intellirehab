import json
import numpy as np
import urllib.request
import cv2
from ultralytics import YOLO
from fastdtw import fastdtw
from scipy.spatial.distance import euclidean

# ==============================================================================
# 1. MATHEMATICAL CALCULATION LAYER
# ==============================================================================
def calculate_joint_angle(a: tuple, b: tuple, c: tuple) -> float:
    """
    Calculates the exact angle in degrees at joint 'b' given three coordinates: a, b, c.
    Robust error handling ensures we never divide by zero if coordinates are identical.
    """
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    
    norm_ba = np.linalg.norm(ba)
    norm_bc = np.linalg.norm(bc)
    
    # Error Handling: If points overlap/missing, return an invalid angle safely
    if norm_ba < 1e-6 or norm_bc < 1e-6:
        return 0.0
        
    cos_angle = np.dot(ba, bc) / (norm_ba * norm_bc)
    # Clip to account for floating point errors
    return float(np.degrees(np.arccos(np.clip(cos_angle, -1.0, 1.0))))


# ==============================================================================
# 2. DETERMINISTIC SCORING ALGORITHM
# ==============================================================================
def score_repetition_dtw(user_angles: list[float], master_angles: list[float]) -> dict:
    """
    Compares the user's angle sequence against a master template to return a 
    strict deterministic integer score from 0 to 100 based on DTW distance.
    Returns metrics that are fed to the LLM.
    """
    # Error Handling: Too few coordinates
    if len(user_angles) < 5 or len(master_angles) < 5:
        return {"score": 0, "verdict": "ERROR", "reason": "Insufficient tracking data."}

    # Dynamic Time Warping (DTW) - maps variances in timing/speed
    a = np.array(user_angles, dtype=np.float32).reshape(-1, 1)
    b = np.array(master_angles, dtype=np.float32).reshape(-1, 1)
    raw_distance, _ = fastdtw(a, b, dist=euclidean)

    # Normalize by sequence length
    norm_dist = float(raw_distance) / max(len(user_angles), len(master_angles))
    
    # Calculate performance score (0 to 100)
    MAX_TOLERABLE_DIST = 35.0  # Empirical threshold for total failure
    score = 100.0 * (1.0 - (norm_dist / MAX_TOLERABLE_DIST))
    score = int(np.clip(round(score), 0, 100))
    
    # Determine basic spatial deviations
    user_peak = float(np.max(user_angles))
    master_peak = float(np.max(master_angles))
    peak_delta = user_peak - master_peak
    
    verdict = "PROPER" if score >= 70 and abs(peak_delta) <= 15 else "NEEDS WORK"
    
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
    """
    Constructs the exact string to send to the LLM. Completely isolates the
    mathematical score from the LLM, leaving the LLM with the sole job of
    returning natural language formatting.
    """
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
    """Invokes standard LLM endpoint with the strictly contained prompt."""
    if not api_key:
        return "Local Fallback: Good effort! Try to match the template range closer next time."

    body = json.dumps({
        "model": "llama3-8b-8192", 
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
# 4. MAIN EXECUTION PIPELINE
# ==============================================================================
def run_live_rehab_pipeline(master_template: list[float], api_key: str = None):
    """
    Main wrapper tying live feed coordinates, mathematical calculations, logic, 
    and LLM prompt generator into a singular real-time workflow.
    """
    print("\n--- Starting Live Tracking Engine ---")
    cap = cv2.VideoCapture(0) # Captures directly from your live webcam
    model = YOLO("yolo11n-pose.pt")
    
    user_tracked_angles = []
    print("Capturing live coordinates... (Press 'Q' to end rep and evaluate)")
    
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        
        # Inference
        results = model(frame, verbose=False)
        
        if results and results[0].keypoints is not None and len(results[0].keypoints) > 0:
            kps = results[0].keypoints.data.cpu().numpy()[0]
            
            # Example: Extracting Right Hip(12), Right Shoulder(6), Right Elbow(8)
            hip, shoulder, elbow = kps[12], kps[6], kps[8]
            
            # Error Handling: Check occlusion via confidence scores > 0.4
            if hip[2] > 0.4 and shoulder[2] > 0.4 and elbow[2] > 0.4:
                # 1. Mathematical Calculation Step
                angle = calculate_joint_angle(
                    (hip[0], hip[1]), 
                    (shoulder[0], shoulder[1]), 
                    (elbow[0], elbow[1])
                )
                user_tracked_angles.append(angle)
                
                # Feedback loop on screen
                cv2.putText(frame, f"Angle: {angle:.1f}", (50, 50), 
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        
        cv2.imshow("Live Exercise Evaluation", frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    
    # 2. Scoring Algorithm Step
    print("\n[Engine] Rep finished. Running deterministic scoring...")
    scoring_result = score_repetition_dtw(user_tracked_angles, master_template)
    
    # 3. LLM Prompt Formatting
    print(f"[Engine] Validated Score: {scoring_result['score']}/100")
    print("[Engine] Generating natural language feedback...")
    llm_prompt = generate_llm_prompt(scoring_result, "Shoulder Abduction")
    
    # 4. Final Coaching Fetch
    final_feedback = get_llm_coaching(llm_prompt, api_key)
    
    print("\n================ FINAL REPORT ================")
    print(f"VERDICT: {scoring_result['verdict']}")
    print(f"SCORE:   {scoring_result['score']} / 100")
    print(f"COACH:   {final_feedback}")
    print("==============================================")


if __name__ == "__main__":
    # Smoke test structure with placeholder Master Template. 
    # Swap out `dummy_master` with your loaded template JSON sequence.
    dummy_master = [10, 30, 60, 90, 120, 150, 130, 90, 50, 20]
    run_live_rehab_pipeline(dummy_master)
