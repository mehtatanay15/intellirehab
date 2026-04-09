"""
=============================================================================
STEP 1 — Clean Extraction Phase
=============================================================================
Processes only the un-augmented base videos from:
  Shoulder_Abduction/LEFT   (28 clean videos)
  Shoulder_Abduction/RIGHT  (31 clean videos)

For each video:
  1. Run YOLO11-Pose (GPU) to extract 17-keypoint skeleton per frame
  2. Compute the interior 2D shoulder angle using Hip → Shoulder → Elbow
  3. Smooth the angle sequence with a Savitzky-Golay filter
  4. Collect all sequences and average them into a "master template"

Output:
  left_master_template.json
  right_master_template.json

Usage:
  python step1_extract_master_template.py
=============================================================================
"""

import os
import cv2
import json
import numpy as np
from pathlib import Path
from scipy.signal import savgol_filter
from ultralytics import YOLO

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

DATASET_ROOT = Path(
    r"C:\Users\Lenovo\Downloads\archive\PHYIO-DATASET_blur_augment\Shoulder_Abduction"
)

OUTPUT_DIR = Path(r"C:\Users\Lenovo\Downloads\archive\templates")
OUTPUT_DIR.mkdir(exist_ok=True)

CACHE_DIR = OUTPUT_DIR / "cache"
CACHE_DIR.mkdir(exist_ok=True)

# Augmentation keywords — any file containing these is EXCLUDED
AUGMENTATION_KEYWORDS = [
    "synthetic_shadows",
    "motion_blur",
    "low_resolution",
    "low_light",
    "jitter",
    "extreme",
]

# YOLO model — will auto-download on first run
MODEL_NAME = "yolo11n-pose.pt"   # nano = fastest; swap to yolo11m-pose.pt for accuracy

# Speed optimizations
FRAME_SKIP = 3      # Process every Nth frame (3 = 3x faster, angles barely change frame-to-frame)
USE_HALF   = False  # fp16 inference on RTX GPU (2x faster, negligible accuracy loss)

# COCO-Pose keypoint indices (17-keypoint model)
KP_NOSE        = 0
KP_L_EYE       = 1
KP_R_EYE       = 2
KP_L_EAR       = 3
KP_R_EAR       = 4
KP_L_SHOULDER  = 5
KP_R_SHOULDER  = 6
KP_L_ELBOW     = 7
KP_R_ELBOW     = 8
KP_L_WRIST     = 9
KP_R_WRIST     = 10
KP_L_HIP       = 11
KP_R_HIP       = 12
KP_L_KNEE      = 13
KP_R_KNEE      = 14
KP_L_ANKLE     = 15
KP_R_ANKLE     = 16

# Minimum keypoint confidence to trust a detection
MIN_CONF = 0.3

# Savitzky-Golay smoothing parameters
SAVGOL_WINDOW  = 11   # must be odd; reduce if sequences are very short
SAVGOL_POLY    = 3

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def is_clean_video(filepath: Path) -> bool:
    """Return True if filename contains NO augmentation keywords."""
    name = filepath.name.lower()
    for kw in AUGMENTATION_KEYWORDS:
        if kw in name:
            return False
    return True


def angle_between_three_points(a, b, c) -> float:
    """
    Interior angle at point B formed by rays B→A and B→C.
    All inputs are (x, y) tuples.
    Returns angle in degrees [0, 180].
    """
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    cos_angle = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-8)
    cos_angle = np.clip(cos_angle, -1.0, 1.0)
    return float(np.degrees(np.arccos(cos_angle)))


def extract_best_person_keypoints(result):
    """
    From a YOLO result for one frame, pick the most-centered/largest person
    and return their 17 keypoints as a numpy array of shape (17, 3) [x, y, conf].
    Returns None if no person is detected.
    """
    if result.keypoints is None or len(result.keypoints) == 0:
        return None

    boxes = result.boxes.xywh.cpu().numpy()   # [N, 4] cx, cy, w, h
    kps   = result.keypoints.data.cpu().numpy()  # [N, 17, 3]

    if len(boxes) == 0:
        return None

    # Pick person with largest bounding box area (most prominent)
    areas = boxes[:, 2] * boxes[:, 3]
    best  = int(np.argmax(areas))
    return kps[best]  # (17, 3)


def get_shoulder_angle(kp: np.ndarray, side: str) -> float | None:
    """
    Compute the shoulder abduction angle for a given side.
    side: 'LEFT' or 'RIGHT'
    Angle is measured at the shoulder, formed by HIP → SHOULDER → ELBOW.
    Returns angle in degrees, or None if keypoints are not confident enough.
    """
    if side == "LEFT":
        hip_idx      = KP_L_HIP
        shoulder_idx = KP_L_SHOULDER
        elbow_idx    = KP_L_ELBOW
    else:
        hip_idx      = KP_R_HIP
        shoulder_idx = KP_R_SHOULDER
        elbow_idx    = KP_R_ELBOW

    hip      = kp[hip_idx]
    shoulder = kp[shoulder_idx]
    elbow    = kp[elbow_idx]

    # Check confidence for all three keypoints
    if hip[2] < MIN_CONF or shoulder[2] < MIN_CONF or elbow[2] < MIN_CONF:
        return None

    return angle_between_three_points(
        (hip[0], hip[1]),
        (shoulder[0], shoulder[1]),
        (elbow[0], elbow[1]),
    )


def process_video(video_path: Path, side: str, model: YOLO) -> list[float] | None:
    """
    Run YOLO on a single video file and return a smoothed angle sequence.
    Returns None if fewer than 10 valid frames are detected.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"  [WARN] Cannot open: {video_path.name}")
        return None

    raw_angles = []
    frame_idx  = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_idx += 1
        if frame_idx % FRAME_SKIP != 0:
            continue

        results = model(frame, verbose=False, half=(USE_HALF and True))
        if not results:
            continue

        kp = extract_best_person_keypoints(results[0])
        if kp is None:
            continue

        angle = get_shoulder_angle(kp, side)
        if angle is not None:
            raw_angles.append(angle)

    cap.release()

    if len(raw_angles) < 10:
        print(f"  [WARN] Too few valid frames ({len(raw_angles)}) in {video_path.name} — skipping")
        return None

    # Adaptive window: must be odd and ≤ len
    win = min(SAVGOL_WINDOW, len(raw_angles))
    if win % 2 == 0:
        win -= 1
    if win < SAVGOL_POLY + 1:
        return raw_angles   # too short to smooth

    smoothed = savgol_filter(raw_angles, window_length=win, polyorder=SAVGOL_POLY)
    return smoothed.tolist()


def build_master_template(sequences: list[list[float]]) -> list[float]:
    """
    Average multiple angle sequences of varying lengths via DTW-style
    interpolation: resample each sequence to the median length, then average.
    """
    lengths = [len(s) for s in sequences]
    target_len = int(np.median(lengths))

    resampled = []
    for seq in sequences:
        x_old = np.linspace(0, 1, len(seq))
        x_new = np.linspace(0, 1, target_len)
        resampled.append(np.interp(x_new, x_old, seq))

    averaged = np.mean(resampled, axis=0)
    # Final light smoothing pass on the averaged template
    win = min(15, len(averaged))
    if win % 2 == 0:
        win -= 1
    if win >= 4:
        averaged = savgol_filter(averaged, window_length=win, polyorder=3)

    return averaged.tolist()


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    print("=" * 70)
    print("  YOLO11-Pose Master Template Extraction")
    print("=" * 70)

    # Load model once (GPU if available, else CPU)
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"\n  Device      : {device.upper()}")
    print(f"  Frame skip  : every {FRAME_SKIP} frames")
    print(f"  fp16        : {USE_HALF}")
    print(f"  Loading model: {MODEL_NAME} ...")
    model = YOLO(MODEL_NAME)
    model.to(device)
    if USE_HALF and device == "cuda":
        model.model.half()
    print("  Model ready.\n")

    results_by_side = {}

    for side in ["LEFT", "RIGHT"]:
        side_dir = DATASET_ROOT / side
        if not side_dir.exists():
            print(f"[ERROR] Directory not found: {side_dir}")
            continue

        # Collect clean MP4s only
        clean_videos = sorted([
            p for p in side_dir.glob("*.mp4")
            if is_clean_video(p)
        ])

        print(f"{'─'*70}")
        print(f"  Processing {side} arm — {len(clean_videos)} clean videos found")
        print(f"{'─'*70}")

        all_sequences = []

        for i, vp in enumerate(clean_videos, 1):
            print(f"  [{i:02d}/{len(clean_videos):02d}] {vp.name} ...", end=" ", flush=True)

            cache_file = CACHE_DIR / f"{side}_{vp.stem}.json"
            if cache_file.exists():
                try:
                    with open(cache_file, "r") as cf:
                        seq = json.load(cf)
                    all_sequences.append(seq)
                    print(f"✓  {len(seq)} frames (cached)")
                    continue
                except Exception:
                    pass  # if cache is corrupted, re-run

            seq = process_video(vp, side, model)
            if seq is not None:
                all_sequences.append(seq)
                # Save to cache
                with open(cache_file, "w") as cf:
                    json.dump(seq, cf)
                print(f"✓  {len(seq)} frames")
            else:
                print("✗  skipped")

        if not all_sequences:
            print(f"  [ERROR] No valid sequences for {side} — cannot build template!")
            continue

        print(f"\n  Building {side} master template from {len(all_sequences)} sequences ...")
        template = build_master_template(all_sequences)
        results_by_side[side] = template

        out_name = f"{'left' if side == 'LEFT' else 'right'}_master_template.json"
        out_path = OUTPUT_DIR / out_name

        with open(out_path, "w") as f:
            json.dump({
                "side":          side,
                "num_videos":    len(all_sequences),
                "template_len":  len(template),
                "angle_sequence": template,
                "stats": {
                    "min":   round(min(template), 2),
                    "max":   round(max(template), 2),
                    "range": round(max(template) - min(template), 2),
                    "mean":  round(float(np.mean(template)), 2),
                }
            }, f, indent=2)

        print(f"  ✓  Saved → {out_path}")
        print(f"     Template length : {len(template)} frames")
        print(f"     Angle range     : {min(template):.1f}° → {max(template):.1f}°\n")

    print("=" * 70)
    print("  DONE — Templates written to:", OUTPUT_DIR)
    print("=" * 70)


if __name__ == "__main__":
    main()
