"""
Build master templates for supported exercises.

Supported exercises:
- shoulder_abduction (LEFT/RIGHT)
- arm_circumduction (LEFT/RIGHT)
- ankle (LEFT/RIGHT, extracted from the shared ankle folder)

Examples:
  python step1_extract_exercise_templates.py --exercise shoulder_abduction --side RIGHT
  python step1_extract_exercise_templates.py --exercise arm_circumduction --side LEFT
  python step1_extract_exercise_templates.py --exercise ankle --side RIGHT
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.signal import savgol_filter
from ultralytics import YOLO

from step2_dtw_scoring import canonical_exercise_name

DATASET_ROOT = Path(r"C:\Users\Lenovo\Downloads\archive\PHYIO-DATASET_blur_augment")
OUTPUT_DIR = Path(r"C:\Users\Lenovo\Downloads\archive\templates")
CACHE_DIR = OUTPUT_DIR / "cache"
MODEL_NAME = "yolo11n-pose.pt"
FRAME_SKIP = 3
MIN_CONF = 0.3
SAVGOL_WINDOW = 11
SAVGOL_POLY = 3

AUGMENTATION_KEYWORDS = [
    "synthetic_shadows",
    "motion_blur",
    "low_resolution",
    "low_light",
    "jitter",
    "extreme",
]

KP_L_SHOULDER = 5
KP_R_SHOULDER = 6
KP_L_ELBOW = 7
KP_R_ELBOW = 8
KP_L_HIP = 11
KP_R_HIP = 12
KP_L_KNEE = 13
KP_R_KNEE = 14
KP_L_ANKLE = 15
KP_R_ANKLE = 16


def is_clean_video(filepath: Path) -> bool:
    name = filepath.name.lower()
    for kw in AUGMENTATION_KEYWORDS:
        if kw in name:
            return False
    return True


def angle_between_three_points(a, b, c) -> float:
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    cos_angle = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-8)
    cos_angle = np.clip(cos_angle, -1.0, 1.0)
    return float(np.degrees(np.arccos(cos_angle)))


def extract_best_person_keypoints(result):
    if result.keypoints is None or len(result.keypoints) == 0:
        return None

    boxes = result.boxes.xywh.cpu().numpy()
    kps = result.keypoints.data.cpu().numpy()
    if len(boxes) == 0:
        return None

    areas = boxes[:, 2] * boxes[:, 3]
    best = int(np.argmax(areas))
    return kps[best]


def get_signal(kp: np.ndarray, side: str, exercise: str) -> float | None:
    if exercise in {"SHOULDER_ABDUCTION", "ARM_CIRCUMDUCTION"}:
        if side == "LEFT":
            hip_idx = KP_L_HIP
            shoulder_idx = KP_L_SHOULDER
            elbow_idx = KP_L_ELBOW
        else:
            hip_idx = KP_R_HIP
            shoulder_idx = KP_R_SHOULDER
            elbow_idx = KP_R_ELBOW

        hip = kp[hip_idx]
        shoulder = kp[shoulder_idx]
        elbow = kp[elbow_idx]
        if hip[2] < MIN_CONF or shoulder[2] < MIN_CONF or elbow[2] < MIN_CONF:
            return None

        return angle_between_three_points(
            (hip[0], hip[1]),
            (shoulder[0], shoulder[1]),
            (elbow[0], elbow[1]),
        )

    if side == "LEFT":
        knee_idx = KP_L_KNEE
        ankle_idx = KP_L_ANKLE
    else:
        knee_idx = KP_R_KNEE
        ankle_idx = KP_R_ANKLE

    knee = kp[knee_idx]
    ankle = kp[ankle_idx]
    if knee[2] < MIN_CONF or ankle[2] < MIN_CONF:
        return None

    vertical_anchor = (ankle[0], ankle[1] + 120.0)
    return angle_between_three_points(
        (knee[0], knee[1]),
        (ankle[0], ankle[1]),
        vertical_anchor,
    )


def process_video(video_path: Path, side: str, exercise: str, model: YOLO) -> list[float] | None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None

    raw_signal = []
    frame_idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_idx += 1
        if frame_idx % FRAME_SKIP != 0:
            continue

        results = model(frame, verbose=False)
        if not results:
            continue

        kp = extract_best_person_keypoints(results[0])
        if kp is None:
            continue

        value = get_signal(kp, side, exercise)
        if value is not None:
            raw_signal.append(value)

    cap.release()

    if len(raw_signal) < 10:
        return None

    win = min(SAVGOL_WINDOW, len(raw_signal))
    if win % 2 == 0:
        win -= 1
    if win < SAVGOL_POLY + 1:
        return raw_signal

    smoothed = savgol_filter(raw_signal, window_length=win, polyorder=SAVGOL_POLY)
    return smoothed.tolist()


def build_master_template(sequences: list[list[float]]) -> list[float]:
    lengths = [len(s) for s in sequences]
    target_len = int(np.median(lengths))

    resampled = []
    for seq in sequences:
        x_old = np.linspace(0, 1, len(seq))
        x_new = np.linspace(0, 1, target_len)
        resampled.append(np.interp(x_new, x_old, seq))

    averaged = np.mean(resampled, axis=0)
    win = min(15, len(averaged))
    if win % 2 == 0:
        win -= 1
    if win >= 4:
        averaged = savgol_filter(averaged, window_length=win, polyorder=3)

    return averaged.tolist()


def get_video_folder(exercise: str, side: str) -> Path:
    if exercise == "SHOULDER_ABDUCTION":
        return DATASET_ROOT / "Shoulder_Abduction" / side
    if exercise == "ARM_CIRCUMDUCTION":
        return DATASET_ROOT / "Arm_Circumduction" / side
    return DATASET_ROOT / "ankle"


def output_filename(exercise: str, side: str) -> str:
    if exercise == "SHOULDER_ABDUCTION":
        return f"shoulder_abduction_{side.lower()}_master_template.json"
    if exercise == "ARM_CIRCUMDUCTION":
        return f"arm_circumduction_{side.lower()}_master_template.json"
    return f"ankle_{side.lower()}_master_template.json"


def main(exercise: str, side: str):
    OUTPUT_DIR.mkdir(exist_ok=True)
    CACHE_DIR.mkdir(exist_ok=True)

    exercise = canonical_exercise_name(exercise)
    side = side.upper()

    folder = get_video_folder(exercise, side)
    if not folder.exists():
        raise FileNotFoundError(f"Exercise folder not found: {folder}")

    clean_videos = sorted([p for p in folder.glob("*.mp4") if is_clean_video(p)])
    if not clean_videos:
        raise RuntimeError(f"No clean videos found in: {folder}")

    print("=" * 70)
    print(f"Building template for {exercise} ({side})")
    print(f"Source folder: {folder}")
    print(f"Clean videos: {len(clean_videos)}")
    print("=" * 70)

    model = YOLO(MODEL_NAME)

    all_sequences = []
    for i, vp in enumerate(clean_videos, 1):
        cache_name = f"{exercise}_{side}_{vp.stem}.json"
        cache_file = CACHE_DIR / cache_name

        print(f"[{i:02d}/{len(clean_videos):02d}] {vp.name} ...", end=" ", flush=True)

        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as cf:
                    seq = json.load(cf)
                all_sequences.append(seq)
                print(f"OK cached ({len(seq)} frames)")
                continue
            except Exception:
                pass

        seq = process_video(vp, side, exercise, model)
        if seq is None:
            print("SKIP")
            continue

        all_sequences.append(seq)
        with open(cache_file, "w", encoding="utf-8") as cf:
            json.dump(seq, cf)
        print(f"OK ({len(seq)} frames)")

    if not all_sequences:
        raise RuntimeError("No valid sequences extracted; cannot build template.")

    template = build_master_template(all_sequences)
    out_name = output_filename(exercise, side)
    out_path = OUTPUT_DIR / out_name

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "exercise": exercise,
                "side": side,
                "num_source_videos": len(all_sequences),
                "template_length": len(template),
                "angle_sequence": [round(float(v), 3) for v in template],
            },
            f,
            indent=2,
        )

    print("-" * 70)
    print(f"Template saved: {out_path}")
    print(f"Template length: {len(template)}")
    print("-" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build master templates for supported exercises")
    parser.add_argument(
        "--exercise",
        type=str,
        required=True,
        choices=["shoulder_abduction", "arm_circumduction", "ankle"],
        help="Exercise name",
    )
    parser.add_argument(
        "--side",
        type=str,
        default="RIGHT",
        choices=["LEFT", "RIGHT", "left", "right"],
        help="Side to build template for",
    )
    args = parser.parse_args()
    main(exercise=args.exercise, side=args.side)
