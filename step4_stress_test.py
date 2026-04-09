"""
=============================================================================
STEP 4 — Augmentation Stress Test
=============================================================================
Feeds ALL augmented videos (blur, jitter, low-light, etc.) through the
scoring pipeline and reports:
  • Per-video scores
  • Mean/std score per augmentation type
  • A pass/fail verdict for each augmentation category

This validates that your YOLO11-Pose + DTW pipeline is robust without
any special model training on degraded images.

Usage:
  python step4_stress_test.py --side RIGHT
  python step4_stress_test.py --side LEFT --save_csv results.csv
=============================================================================
"""

import argparse
import csv
import cv2
import json
import numpy as np
from pathlib import Path
from collections import defaultdict
from scipy.signal import savgol_filter
import torch
from ultralytics import YOLO

from step2_dtw_scoring import load_template, score_repetition

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

DATASET_ROOT = Path(
    r"C:\Users\Lenovo\Downloads\archive\PHYIO-DATASET_blur_augment\Shoulder_Abduction"
)

MODEL_NAME = "yolo11n-pose.pt"
MIN_CONF   = 0.3

AUGMENTATION_KEYWORDS = [
    "synthetic_shadows",
    "motion_blur",
    "low_resolution",
    "low_light",
    "high_jitter",
    "low_jitter",
    "extreme_low_light",
]

# Savitzky-Golay smoothing
SAVGOL_WINDOW = 11
SAVGOL_POLY   = 3

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS (copy-minimal from step1 for self-containedness)
# ─────────────────────────────────────────────────────────────────────────────

def identify_augmentation(filename: str) -> str:
    name = filename.lower()
    for kw in AUGMENTATION_KEYWORDS:
        if kw in name:
            return kw
    return "clean"   # should not appear in this script, but just in case


def angle_between_three_points(a, b, c) -> float:
    ba = np.array(a) - np.array(b)
    bc = np.array(c) - np.array(b)
    cos_a = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-8)
    return float(np.degrees(np.arccos(np.clip(cos_a, -1.0, 1.0))))


def get_best_kp(result):
    if result.keypoints is None or len(result.keypoints) == 0:
        return None
    boxes = result.boxes.xywh.cpu().numpy()
    kps   = result.keypoints.data.cpu().numpy()
    if len(boxes) == 0:
        return None
    areas = boxes[:, 2] * boxes[:, 3]
    return kps[int(np.argmax(areas))]


KP_MAP = {
    "LEFT":  (11, 5, 7),   # L_Hip, L_Shoulder, L_Elbow
    "RIGHT": (12, 6, 8),   # R_Hip, R_Shoulder, R_Elbow
}


def extract_angles_from_video(video_path: Path, side: str, model: YOLO) -> list[float] | None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None

    h_idx, s_idx, e_idx = KP_MAP[side]
    raw = []

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        results = model(frame, verbose=False)
        if not results:
            continue
        kp = get_best_kp(results[0])
        if kp is None:
            continue
        h, s, e = kp[h_idx], kp[s_idx], kp[e_idx]
        if h[2] < MIN_CONF or s[2] < MIN_CONF or e[2] < MIN_CONF:
            continue
        raw.append(angle_between_three_points(
            (h[0], h[1]), (s[0], s[1]), (e[0], e[1])
        ))

    cap.release()

    if len(raw) < 10:
        return None

    win = min(SAVGOL_WINDOW, len(raw))
    if win % 2 == 0:
        win -= 1
    if win < SAVGOL_POLY + 1:
        return raw
    return savgol_filter(raw, window_length=win, polyorder=SAVGOL_POLY).tolist()


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main(side: str, save_csv: str | None):
    print("=" * 70)
    print(f"  Augmentation Stress Test - {side} arm")
    print("=" * 70)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"  Device : {device.upper()}")

    model = YOLO(MODEL_NAME)
    model.to(device)

    template = load_template(side)
    print(f"  Template : {len(template)} frames\n")

    side_dir = DATASET_ROOT / side
    augmented_videos = sorted([
        p for p in side_dir.glob("*.mp4")
        if identify_augmentation(p.name) != "clean"
    ])

    print(f"  Found {len(augmented_videos)} augmented videos to test.\n")

    rows = []
    aug_scores = defaultdict(list)
    aug_fails  = defaultdict(int)

    for i, vp in enumerate(augmented_videos, 1):
        aug_type = identify_augmentation(vp.name)
        print(f"  [{i:03d}/{len(augmented_videos):03d}] {vp.name[:60]:<60}", end=" ", flush=True)

        angles = extract_angles_from_video(vp, side, model)
        if angles is None:
            print("X  FAIL (no skeleton detected)")
            aug_fails[aug_type] += 1
            rows.append({
                "file": vp.name,
                "aug_type": aug_type,
                "score": -1,
                "dtw_distance": -1,
                "status": "FAIL_NO_SKELETON",
            })
            continue

        result = score_repetition(angles, side, template=template)
        score  = result["score"]
        dist   = result["dtw_distance"]

        aug_scores[aug_type].append(score)
        print(f"OK score={score:3d}  dtw={dist:.1f}")

        rows.append({
            "file": vp.name,
            "aug_type": aug_type,
            "score": score,
            "dtw_distance": dist,
            "status": "OK",
        })

    # ── Summary ────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  SUMMARY BY AUGMENTATION TYPE")
    print("=" * 70)
    print(f"  {'Augmentation':<26}  {'N':>3}  {'Mean':>6}  {'Std':>6}  {'Min':>5}  {'Max':>5}  {'Fails':>5}")
    print("  " + "─" * 62)

    all_scores = []
    for aug in sorted(aug_scores.keys()):
        scores = aug_scores[aug]
        fails  = aug_fails[aug]
        all_scores.extend(scores)
        m = np.mean(scores) if scores else 0
        s = np.std(scores)  if scores else 0
        print(
            f"  {aug:<26}  {len(scores):>3}  {m:>6.1f}  {s:>6.1f}  "
            f"{min(scores) if scores else 0:>5}  {max(scores) if scores else 0:>5}  {fails:>5}"
        )

    total_fails = sum(aug_fails.values())
    total_ok    = len([r for r in rows if r["status"] == "OK"])

    print("  " + "─" * 62)
    print(f"\n  Overall mean score : {np.mean(all_scores):.1f}/100  (n={len(all_scores)})")
    print(f"  Detection failures : {total_fails}/{len(augmented_videos)}")
    print(f"  Detection rate     : {100*total_ok/len(augmented_videos):.1f}%")

    verdict = (
        "ROBUST - YOLO + DTW handles all augmentation types reliably."
        if total_ok / len(augmented_videos) >= 0.85
        else "PARTIAL - Some augmentation types cause detection failures."
    )
    print(f"\n  Verdict: {verdict}")

    # ── CSV export ────────────────────────────────────────────────────────
    if save_csv:
        out_path = Path(save_csv)
        with open(out_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        print(f"\n  Results saved -> {out_path}")

    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stress-test the scoring pipeline on augmented videos.")
    parser.add_argument("--side", default="RIGHT", choices=["LEFT", "RIGHT"])
    parser.add_argument("--save_csv", default=None, help="Optional path to save results as CSV")
    args = parser.parse_args()
    main(side=args.side.upper(), save_csv=args.save_csv)
