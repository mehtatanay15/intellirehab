"""
=============================================================================
STEP 3 - Live Webcam Test
=============================================================================
Opens your webcam, runs YOLO11-Pose in real-time, and:
  - Draws the skeleton overlay on screen
  - Shows the live shoulder angle in real-time
  - Lets you press SPACE to start recording a repetition
  - Scores the rep against the master template when done
  - Optionally asks Groq for a polished coaching summary
  - Press Q to quit

Controls:
  SPACE  - Toggle recording ON/OFF
  Q      - Quit

Usage:
    python step3_webcam_test.py --exercise shoulder_abduction --side RIGHT
    python step3_webcam_test.py --exercise arm_circumduction --side LEFT
    python step3_webcam_test.py --exercise ankle --side RIGHT --camera 0
    python step3_webcam_test.py --exercise shoulder_abduction --side RIGHT --video path_to_file.mp4
=============================================================================
"""

import argparse
import json
from urllib import error, request

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from local_config import get_groq_api_key, get_groq_model
from step2_dtw_scoring import canonical_exercise_name, load_template, score_repetition

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

MODEL_NAME = "yolo11n-pose.pt"
MIN_CONF = 0.3
INFER_IMGSZ = 640
WINDOW_TITLE = "PhysioAI - Live Exercise Tracking"
GROQ_MODEL = get_groq_model()
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

KP_NOSE = 0
KP_L_EYE = 1
KP_R_EYE = 2
KP_L_EAR = 3
KP_R_EAR = 4
KP_L_SHOULDER = 5
KP_R_SHOULDER = 6
KP_L_ELBOW = 7
KP_R_ELBOW = 8
KP_L_WRIST = 9
KP_R_WRIST = 10
KP_L_HIP = 11
KP_R_HIP = 12
KP_L_KNEE = 13
KP_R_KNEE = 14
KP_L_ANKLE = 15
KP_R_ANKLE = 16

SKELETON_PAIRS = [
    (KP_L_SHOULDER, KP_R_SHOULDER),
    (KP_L_SHOULDER, KP_L_ELBOW),
    (KP_L_ELBOW, KP_L_WRIST),
    (KP_R_SHOULDER, KP_R_ELBOW),
    (KP_R_ELBOW, KP_R_WRIST),
    (KP_L_SHOULDER, KP_L_HIP),
    (KP_R_SHOULDER, KP_R_HIP),
    (KP_L_HIP, KP_R_HIP),
    (KP_L_HIP, KP_L_KNEE),
    (KP_L_KNEE, KP_L_ANKLE),
    (KP_R_HIP, KP_R_KNEE),
    (KP_R_KNEE, KP_R_ANKLE),
    (KP_NOSE, KP_L_EYE),
    (KP_NOSE, KP_R_EYE),
    (KP_L_EYE, KP_L_EAR),
    (KP_R_EYE, KP_R_EAR),
    (KP_L_EAR, KP_L_SHOULDER),
    (KP_R_EAR, KP_R_SHOULDER),
]

COLOR_SKELETON = (0, 220, 255)
COLOR_JOINT = (255, 200, 0)
COLOR_ACTIVE_KP = (0, 255, 0)
COLOR_RECORDING = (0, 0, 255)
COLOR_READY = (0, 200, 0)
COLOR_TEXT_BG = (20, 20, 20)
COLOR_WHITE = (255, 255, 255)
COLOR_YELLOW = (0, 230, 255)


def _safe_mean(values):
    return float(np.mean(values)) if values else 0.0


def is_frame_usable(frame, min_mean=8.0, min_std=5.0):
    """Heuristic check to reject black/frozen frames from invalid camera feeds."""
    if frame is None or frame.size == 0:
        return False
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray)) >= min_mean and float(np.std(gray)) >= min_std


def open_working_camera(preferred_index):
    """Try preferred camera first, then fallback indices until a usable frame is found."""
    tried = []
    candidates = [preferred_index, 1, 2, 3, 4]
    deduped = []
    for idx in candidates:
        if idx not in deduped:
            deduped.append(idx)

    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]

    for idx in deduped:
        cap = None
        used_backend = None
        for backend in backends:
            cur = cv2.VideoCapture(idx, backend)
            if cur.isOpened():
                cap = cur
                used_backend = backend
                break
            cur.release()

        if cap is None:
            tried.append(f"{idx}:open_failed")
            continue

        ok = False
        for _ in range(20):
            ret, frame = cap.read()
            if ret and frame is not None and frame.size > 0:
                if is_frame_usable(frame):
                    ok = True
                    break

        if ok:
            if used_backend == cv2.CAP_DSHOW:
                backend_name = "DSHOW"
            elif used_backend == cv2.CAP_MSMF:
                backend_name = "MSMF"
            else:
                backend_name = "ANY"
            print(f"  [INFO] Using camera {idx} via {backend_name} backend.")
            return cap, idx, tried

        cap.release()
        tried.append(f"{idx}:black_or_invalid")

    return None, None, tried


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def angle_between_three_points(a, b, c) -> float:
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    cos_angle = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-8)
    return float(np.degrees(np.arccos(np.clip(cos_angle, -1.0, 1.0))))


def get_best_person(result):
    if result.keypoints is None or len(result.keypoints) == 0:
        return None
    boxes = result.boxes.xywh.cpu().numpy()
    kps = result.keypoints.data.cpu().numpy()
    if len(boxes) == 0:
        return None
    areas = boxes[:, 2] * boxes[:, 3]
    return kps[int(np.argmax(areas))]


def get_shoulder_angle(kp, side):
    if side == "LEFT":
        hip_idx, sh_idx, el_idx = KP_L_HIP, KP_L_SHOULDER, KP_L_ELBOW
    else:
        hip_idx, sh_idx, el_idx = KP_R_HIP, KP_R_SHOULDER, KP_R_ELBOW

    h, s, e = kp[hip_idx], kp[sh_idx], kp[el_idx]
    if h[2] < MIN_CONF or s[2] < MIN_CONF or e[2] < MIN_CONF:
        return None, None, None, None

    angle = angle_between_three_points((h[0], h[1]), (s[0], s[1]), (e[0], e[1]))
    return angle, (int(h[0]), int(h[1])), (int(s[0]), int(s[1])), (int(e[0]), int(e[1]))


def get_ankle_proxy_angle(kp, side):
    if side == "LEFT":
        knee_idx, ankle_idx = KP_L_KNEE, KP_L_ANKLE
    else:
        knee_idx, ankle_idx = KP_R_KNEE, KP_R_ANKLE

    k, a = kp[knee_idx], kp[ankle_idx]
    if k[2] < MIN_CONF or a[2] < MIN_CONF:
        return None, None, None, None

    # Proxy ankle signal: angle between shank vector (ankle->knee) and downward vertical.
    anchor = (a[0], a[1] + 120.0)
    angle = angle_between_three_points((k[0], k[1]), (a[0], a[1]), anchor)
    return angle, (int(k[0]), int(k[1])), (int(a[0]), int(a[1])), (int(anchor[0]), int(anchor[1]))


def get_exercise_signal(kp, side, exercise):
    ex = canonical_exercise_name(exercise)
    if ex in {"SHOULDER_ABDUCTION", "ARM_CIRCUMDUCTION"}:
        return get_shoulder_angle(kp, side), "Shoulder"
    return get_ankle_proxy_angle(kp, side), "Ankle"


def draw_skeleton(frame, kp):
    for i, j in SKELETON_PAIRS:
        a, b = kp[i], kp[j]
        if a[2] >= MIN_CONF and b[2] >= MIN_CONF:
            cv2.line(frame, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), COLOR_SKELETON, 2, cv2.LINE_AA)

    for k in kp:
        if k[2] >= MIN_CONF:
            cv2.circle(frame, (int(k[0]), int(k[1])), 5, COLOR_JOINT, -1, cv2.LINE_AA)


def draw_text_with_bg(frame, text, pos, font_scale=0.7, thickness=2, color=COLOR_WHITE, bg=COLOR_TEXT_BG):
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), bl = cv2.getTextSize(text, font, font_scale, thickness)
    x, y = pos
    cv2.rectangle(frame, (x - 4, y - th - 6), (x + tw + 4, y + bl), bg, -1)
    cv2.putText(frame, text, (x, y), font, font_scale, color, thickness, cv2.LINE_AA)


def draw_angle_arc(frame, shoulder_pt, angle, color, radius=60):
    cv2.ellipse(frame, shoulder_pt, (radius, radius), -90, 0, int(angle), color, 2, cv2.LINE_AA)


def shorten(text, limit=72):
    text = str(text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _resample_sequence(values, target_len):
    if not values:
        return np.zeros(target_len, dtype=np.float32)
    if len(values) == target_len:
        return np.array(values, dtype=np.float32)
    x_old = np.linspace(0.0, 1.0, len(values))
    x_new = np.linspace(0.0, 1.0, target_len)
    return np.interp(x_new, x_old, values).astype(np.float32)


def build_deterministic_deviation_report(exercise, template, live_angles, local_result):
    template_arr = np.array(template, dtype=np.float32)
    live_arr = np.array(live_angles, dtype=np.float32) if live_angles else np.array([], dtype=np.float32)

    template_peak = float(np.max(template_arr)) if template_arr.size else 0.0
    template_min = float(np.min(template_arr)) if template_arr.size else 0.0
    template_range = float(template_peak - template_min)
    template_mean = float(np.mean(template_arr)) if template_arr.size else 0.0

    live_peak = float(np.max(live_arr)) if live_arr.size else 0.0
    live_min = float(np.min(live_arr)) if live_arr.size else 0.0
    live_range = float(live_peak - live_min)
    live_mean = float(np.mean(live_arr)) if live_arr.size else 0.0

    peak_delta = live_peak - template_peak
    range_delta = live_range - template_range
    range_ratio = live_range / max(template_range, 1e-6)
    mean_delta = live_mean - template_mean
    tempo_ratio = len(live_angles) / max(len(template), 1)

    if live_arr.size and template_arr.size:
        live_resampled = _resample_sequence(live_angles, len(template))
        rmse = float(np.sqrt(np.mean((live_resampled - template_arr) ** 2)))
    else:
        rmse = 0.0

    peak_idx_template = int(np.argmax(template_arr)) if template_arr.size else 0
    peak_idx_live = int(np.argmax(live_arr)) if live_arr.size else 0
    template_peak_phase = peak_idx_template / max(len(template) - 1, 1)
    live_peak_phase = peak_idx_live / max(len(live_angles) - 1, 1)
    phase_delta = live_peak_phase - template_peak_phase

    deviation_lines = [
        f"Peak angle delta: {peak_delta:+.1f} deg (live {live_peak:.1f}, template {template_peak:.1f})",
        f"ROM delta: {range_delta:+.1f} deg (live {live_range:.1f}, template {template_range:.1f})",
        f"ROM ratio: {range_ratio:.2f}x",
        f"Mean angle delta: {mean_delta:+.1f} deg",
        f"Tempo ratio: {tempo_ratio:.2f}x",
        f"Trajectory RMSE: {rmse:.2f} deg",
        f"Peak timing delta: {phase_delta:+.2f} phase units",
    ]

    return {
        "exercise": canonical_exercise_name(exercise).replace("_", " ").title(),
        "score": int(local_result.get("score", 0) or 0),
        "shape_score": int(local_result.get("shape_score", 0) or 0),
        "verdict": str(local_result.get("verdict", "NEEDS WORK")),
        "verdict_reason": str(local_result.get("verdict_reason", "")),
        "dtw_distance": float(local_result.get("dtw_distance", 0.0) or 0.0),
        "normalized_dtw_distance": float(local_result.get("normalized_dtw_distance", 0.0) or 0.0),
        "template_length": int(len(template)),
        "live_length": int(len(live_angles)),
        "deviation_lines": deviation_lines,
        "metrics": {
            "peak_delta_deg": round(peak_delta, 2),
            "rom_delta_deg": round(range_delta, 2),
            "rom_ratio": round(range_ratio, 3),
            "mean_delta_deg": round(mean_delta, 2),
            "tempo_ratio": round(tempo_ratio, 3),
            "trajectory_rmse_deg": round(rmse, 2),
            "peak_phase_delta": round(phase_delta, 3),
        },
    }


def build_llm_prompt(report, side):
    lines = "\n".join(f"- {line}" for line in report["deviation_lines"])
    return (
        "You are a physiotherapy coach for a gamified rehab app.\n"
        "Important: Do NOT calculate or change any scores. Scores are final and already computed by deterministic math.\n"
        "Use only the provided metrics to generate concise coaching feedback.\n"
        "Return strict JSON with keys: title, verdict, summary, strengths, issues, next_step, coach_note.\n\n"
        f"Exercise: {report['exercise']}\n"
        f"Side: {side}\n"
        f"Final score (fixed): {report['score']}\n"
        f"Shape score (fixed): {report['shape_score']}\n"
        f"Verdict (fixed): {report['verdict']}\n"
        f"Verdict reason: {report['verdict_reason']}\n"
        f"Template frames: {report['template_length']}\n"
        f"Live frames: {report['live_length']}\n"
        f"DTW distance: {report['dtw_distance']:.2f}\n"
        f"Normalized DTW: {report['normalized_dtw_distance']:.2f}\n"
        "Deterministic deviations:\n"
        f"{lines}\n\n"
        "Behavioral rules:\n"
        "1) If verdict is PROPER, keep tone encouraging and mention one optimization tip.\n"
        "2) If verdict is NEEDS WORK, mention the two most impactful corrections.\n"
        "3) Keep summary <= 22 words and next_step <= 16 words.\n"
    )


def build_llm_payload(exercise, side, template, live_angles, local_result):
    exercise_label = canonical_exercise_name(exercise).replace("_", " ").title()
    report = build_deterministic_deviation_report(exercise, template, live_angles, local_result)
    return {
        "exercise": exercise_label,
        "side": side,
        "deterministic_report": report,
        "llm_prompt": build_llm_prompt(report, side),
    }


def fallback_llm_summary(payload):
    report = payload["deterministic_report"]
    local_verdict = report["verdict"]
    peak_gap = abs(report["metrics"]["peak_delta_deg"])

    exercise_label = str(payload.get("exercise", "Exercise"))

    if local_verdict == "PROPER":
        summary = "Movement broadly matches the reference pattern."
        next_step = "Keep the motion smooth and repeat it consistently."
    else:
        summary = f"The {exercise_label} rep needs cleaner range and timing to match the reference."
        if peak_gap > 20:
            next_step = "Adjust arm height to match the template peak more closely."
        elif report["metrics"]["rom_ratio"] < 0.5:
            next_step = "Increase the range of motion and finish the rep higher."
        else:
            next_step = "Keep the motion smooth and repeat with a steadier pace."

    return {
        "title": "AI Coach Summary",
        "verdict": local_verdict,
        "summary": summary,
        "strengths": ["Pose detected", "Motion captured", "Local scoring completed"],
        "issues": [report.get("verdict_reason", "Motion did not match the template")],
        "next_step": next_step,
        "coach_note": "; ".join(report["deviation_lines"][:2]),
    }


def call_groq_for_feedback(payload):
    api_key = get_groq_api_key()
    if not api_key:
        return fallback_llm_summary(payload)

    system_prompt = (
        "You are a physical-therapy exercise coach. "
        "The numeric score and verdict are fixed deterministic outputs from code. "
        "Never recompute, override, or reinterpret those values. "
        "Your only job is to convert provided deterministic metrics into concise human-friendly coaching."
    )

    user_prompt = payload["llm_prompt"]
    body = json.dumps(
        {
            "model": GROQ_MODEL,
            "temperature": 0.2,
            "max_tokens": 300,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
    ).encode("utf-8")

    req = request.Request(
        GROQ_API_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = raw["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return {
            "title": parsed.get("title", "AI Coach Summary"),
            "verdict": payload["deterministic_report"].get("verdict", "NEEDS WORK"),
            "summary": parsed.get("summary", ""),
            "strengths": parsed.get("strengths", []),
            "issues": parsed.get("issues", []),
            "next_step": parsed.get("next_step", ""),
            "coach_note": parsed.get("coach_note", ""),
        }
    except (error.URLError, error.HTTPError, json.JSONDecodeError, KeyError, IndexError):
        return fallback_llm_summary(payload)


def draw_results_overlay(frame, result_dict):
    h, w = frame.shape[:2]
    overlay = frame.copy()

    score = int(result_dict.get("score", 0))
    verdict = str(result_dict.get("llm", {}).get("verdict") or result_dict.get("verdict", "NEEDS WORK")).upper()
    details = result_dict.get("details", {})
    llm = result_dict.get("llm", {})
    exercise_label = str(result_dict.get("exercise_label", "Exercise"))

    card_x1, card_y1 = w // 7, h // 7
    card_x2, card_y2 = 6 * w // 7, 6 * h // 7
    cv2.rectangle(overlay, (card_x1, card_y1), (card_x2, card_y2), (20, 20, 30), -1)
    cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)

    if verdict == "PROPER":
        sc_color = (0, 255, 100)
    elif score >= 70:
        sc_color = (0, 200, 255)
    elif score >= 50:
        sc_color = (0, 165, 255)
    else:
        sc_color = (50, 50, 255)

    cx = (card_x1 + card_x2) // 2

    def centered_text(text, y, scale, color, thickness=2):
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, _), _ = cv2.getTextSize(text, font, scale, thickness)
        cv2.putText(frame, text, (cx - tw // 2, y), font, scale, color, thickness, cv2.LINE_AA)

    centered_text(f"{exercise_label} - {llm.get('title', 'FORM REVIEW')}", card_y1 + 42, 0.72, COLOR_WHITE)
    centered_text(f"{score} / 100", card_y1 + 118, 2.3, sc_color, 4)
    centered_text(verdict, card_y1 + 155, 1.0, sc_color, 3)

    y = card_y1 + 198
    summary = llm.get("summary") or "Local scoring finished."
    centered_text(shorten(summary, 76), y, 0.58, COLOR_YELLOW)
    y += 30

    next_step = llm.get("next_step") or result_dict.get("verdict_reason", "")
    if next_step:
        centered_text(shorten(f"Next: {next_step}", 76), y, 0.5, (200, 200, 200))
        y += 24

    coach_note = llm.get("coach_note")
    if coach_note:
        centered_text(shorten(f"Coach: {coach_note}", 76), y, 0.5, (200, 200, 200))
        y += 24

    for line in [
        f"Peak user angle: {details.get('peak_angle_user_deg', '-')}",
        f"Template peak: {details.get('peak_angle_template_deg', '-')}",
        f"ROM user: {details.get('range_of_motion_deg', '-')}",
    ]:
        centered_text(line, y, 0.48, (180, 180, 180))
        y += 22

    raw_score = result_dict.get("shape_score")
    normalized = result_dict.get("normalized_dtw_distance")
    centered_text(f"Shape score: {raw_score}  |  DTW norm: {normalized}", y, 0.44, (160, 160, 160))

    centered_text("SPACE = record rep  |  Q = quit", card_y2 - 24, 0.5, (120, 120, 120))


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main(side: str, camera_index: int, exercise: str, video_path: str | None = None):
    exercise = canonical_exercise_name(exercise)
    exercise_label = exercise.replace("_", " ").title()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"\n  Device : {device.upper()}")
    print(f"  Exercise: {exercise_label}")
    print(f"  Side   : {side}")
    if video_path:
        print(f"  Video  : {video_path}\n")
    else:
        print(f"  Camera : {camera_index}\n")

    print("  Loading YOLO model ...")
    model = YOLO(MODEL_NAME)
    model.to(device)

    print("  Loading master template ...")
    try:
        template = load_template(side, exercise=exercise)
        print(f"  Template loaded - {len(template)} frames\n")
    except FileNotFoundError as e:
        print(f"\n  [ERROR] {e}")
        return

    if video_path:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            print(f"  [ERROR] Cannot open video file: {video_path}")
            return
    else:
        cap, actual_camera_index, tried = open_working_camera(camera_index)
        if cap is None:
            print(f"  [ERROR] Could not find a usable camera. Tried: {', '.join(tried)}")
            print("  [TIP] Close other apps using webcam, then retry with --camera 1 or --camera 2.")
            print("  [TIP] Or run with --video <path_to_mp4> for an offline demo.")
            return

        if actual_camera_index != camera_index:
            print(f"  [INFO] Camera {camera_index} looked invalid. Switched to camera {actual_camera_index}.")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW_TITLE, 1280, 720)

    recording = bool(video_path)
    live_angles = []
    live_frames = []
    last_result = None
    show_result = False
    frame_count = 0
    last_signal_frame = -10_000
    bad_feed_streak = 0

    print("  Controls: SPACE = start/stop recording  |  Q = quit")
    print("  " + "-" * 30)
    if video_path:
        print("  [INFO] Video mode enabled: auto-recording this clip.")

    while True:
        ret, frame = cap.read()
        if not ret:
            if video_path:
                print("  End of video reached.")
                if len(live_angles) >= 5:
                    last_result = score_repetition(live_angles, side, exercise=exercise, template=template)
                    last_result["llm"] = call_groq_for_feedback(
                        build_llm_payload(exercise, side, template, live_angles, last_result)
                    )
                    last_result["exercise_label"] = exercise_label
                    print(f"  Score      : {last_result['score']}/100")
                    print(f"  Shape      : {last_result.get('shape_score', '-')}/100")
                    print(f"  DTW dist   : {last_result['dtw_distance']}")
                    print(f"  Verdict    : {last_result.get('verdict', 'NEEDS WORK')}")
                    print(f"  AI coach   : {last_result['llm'].get('summary', '')}")
                    print(f"  Feedback   : {last_result['feedback']}")
                    print(f"  Details    : {last_result['details']}")
                    print("  " + "-" * 30)
                else:
                    print("  [WARN] Too few tracked frames in video for scoring.")
            else:
                print("  [WARN] Frame grab failed.")
            break

        if not is_frame_usable(frame):
            bad_feed_streak += 1
        else:
            bad_feed_streak = 0

        frame_count += 1
        h, w = frame.shape[:2]

        results = model(frame, verbose=False, imgsz=INFER_IMGSZ)
        kp = get_best_person(results[0]) if results else None

        live_angle = None
        p1 = p2 = p3 = None

        if kp is not None:
            draw_skeleton(frame, kp)
            (live_angle, p1, p2, p3), signal_label = get_exercise_signal(kp, side, exercise)

            if live_angle is not None:
                last_signal_frame = frame_count
                for pt, col in [(p1, COLOR_ACTIVE_KP), (p2, COLOR_ACTIVE_KP), (p3, COLOR_ACTIVE_KP)]:
                    cv2.circle(frame, pt, 9, col, -1, cv2.LINE_AA)
                    cv2.circle(frame, pt, 9, COLOR_WHITE, 2, cv2.LINE_AA)

                draw_angle_arc(frame, p2, live_angle, COLOR_ACTIVE_KP)

                if recording:
                    live_angles.append(live_angle)
                    live_frames.append(
                        {
                            "angle": round(float(live_angle), 2),
                            "p1": [int(p1[0]), int(p1[1])],
                            "p2": [int(p2[0]), int(p2[1])],
                            "p3": [int(p3[0]), int(p3[1])],
                        }
                    )

        if live_angle is not None:
            draw_text_with_bg(frame, f"{exercise_label} ({side}) Angle: {live_angle:.1f} deg", (20, 40), 0.8, 2, COLOR_YELLOW)
        else:
            if bad_feed_streak > 20:
                draw_text_with_bg(frame, "Camera feed looks black/unavailable. Try another camera index.", (20, 40), 0.65, 2, (100, 100, 255))
            else:
                draw_text_with_bg(frame, "No person detected", (20, 40), 0.8, 2, (100, 100, 255))

        if recording:
            if (frame_count // 15) % 2 == 0:
                cv2.circle(frame, (w - 30, 30), 12, COLOR_RECORDING, -1)
            draw_text_with_bg(frame, f"RECORDING ... {len(live_angles)} frames  [SPACE to stop]", (20, 80), 0.75, 2, COLOR_RECORDING)
        else:
            draw_text_with_bg(frame, "Ready  [SPACE to start recording]", (20, 80), 0.7, 2, COLOR_READY)

        draw_text_with_bg(frame, f"Exercise: {exercise_label}  |  Side: {side}  |  Q = quit", (20, h - 20), 0.55, 1, (160, 160, 160), (0, 0, 0))

        if show_result and last_result is not None:
            draw_results_overlay(frame, last_result)

        cv2.imshow(WINDOW_TITLE, frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q") or key == 27:
            break

        if key == ord(" ") and not video_path:
            if not recording:
                if frame_count - last_signal_frame > 30:
                    print("  [WARN] No tracked person/joints yet. Stand in frame before recording.")
                    continue
                recording = True
                show_result = False
                live_angles = []
                live_frames = []
                last_result = None
                print("  Recording started ...")
            else:
                recording = False
                print(f"  Recording stopped - {len(live_angles)} frames captured")

                if len(live_angles) >= 5:
                    last_result = score_repetition(live_angles, side, exercise=exercise, template=template)
                    last_result["llm"] = call_groq_for_feedback(
                        build_llm_payload(exercise, side, template, live_angles, last_result)
                    )
                    last_result["exercise_label"] = exercise_label
                    show_result = True
                    print(f"  Score      : {last_result['score']}/100")
                    print(f"  Shape      : {last_result.get('shape_score', '-')}/100")
                    print(f"  DTW dist   : {last_result['dtw_distance']}")
                    print(f"  Verdict    : {last_result.get('verdict', 'NEEDS WORK')}")
                    print(f"  AI coach   : {last_result['llm'].get('summary', '')}")
                    print(f"  Feedback   : {last_result['feedback']}")
                    print(f"  Details    : {last_result['details']}")
                    print("  " + "-" * 30)
                else:
                    print("  [WARN] Too few frames - try a longer repetition.")

    cap.release()
    cv2.destroyAllWindows()
    print("\n  Session ended.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PhysioAI Live Webcam Exercise Tracker")
    parser.add_argument(
        "--exercise",
        type=str,
        default="shoulder_abduction",
        choices=["shoulder_abduction", "arm_circumduction", "ankle"],
        help="Exercise type (default: shoulder_abduction)",
    )
    parser.add_argument(
        "--side",
        type=str,
        default="RIGHT",
        choices=["LEFT", "RIGHT"],
        help="Which arm to track (default: RIGHT)",
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=0,
        help="OpenCV camera index (default: 0)",
    )
    parser.add_argument(
        "--video",
        type=str,
        default=None,
        help="Optional path to input video file (uses file instead of webcam)",
    )
    args = parser.parse_args()
    main(side=args.side.upper(), camera_index=args.camera, exercise=args.exercise, video_path=args.video)
