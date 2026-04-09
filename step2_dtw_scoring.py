"""
=============================================================================
STEP 2 — DTW Alignment & Scoring Engine
=============================================================================
Given:
  - A "golden" master template (JSON from Step 1)
  - A new angle sequence (from live webcam or a test video)

This module provides:
    compute_dtw_distance()   — raw FastDTW distance between two sequences
    score_repetition()       — normalized 0-100 accuracy score
    get_feedback()           — human-readable coaching feedback

Usage (standalone test):
  python step2_dtw_scoring.py

Usage (as a module from other scripts):
  from step2_dtw_scoring import load_template, score_repetition, get_feedback
=============================================================================
"""

import json
import numpy as np
from pathlib import Path
from fastdtw import fastdtw
from scipy.spatial.distance import euclidean

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

EXERCISE_DEFAULT = "SHOULDER_ABDUCTION"

EXERCISE_SETTINGS = {
    "SHOULDER_ABDUCTION": {
        "max_norm_dtw": 55.0,     # Raised: real patients vary significantly
        "pass_score": 52,          # Lowered: easier to achieve PROPER
        "peak_tolerance_deg": 55.0, # Raised: allow up to 55deg over template (more ROM = good in rehab)
        "range_ratio_min": 0.40,   # Lowered: partial ROM still acceptable
        "range_floor_deg": 20.0,
        "shape_weight": 0.75,
        "range_weight": 0.15,
        "peak_weight": 0.10,       # Reduced: peak alone shouldn't destroy score
    },
    "ARM_CIRCUMDUCTION": {
        "max_norm_dtw": 60.0,
        "pass_score": 50,
        "peak_tolerance_deg": 50.0,
        "range_ratio_min": 0.40,
        "range_floor_deg": 18.0,
        "shape_weight": 0.70,
        "range_weight": 0.20,
        "peak_weight": 0.10,
    },
    "ANKLE": {
        "max_norm_dtw": 45.0,
        "pass_score": 48,
        "peak_tolerance_deg": 35.0,
        "range_ratio_min": 0.35,
        "range_floor_deg": 10.0,
        "shape_weight": 0.80,
        "range_weight": 0.12,
        "peak_weight": 0.08,
    },
}

# Score thresholds for feedback messages
SCORE_EXCELLENT = 85
SCORE_GOOD      = 70
SCORE_FAIR      = 50

# ─────────────────────────────────────────────────────────────────────────────
# CORE FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def canonical_exercise_name(exercise: str) -> str:
    alias = (exercise or EXERCISE_DEFAULT).strip().upper().replace("-", "_").replace(" ", "_")
    if alias in {"SHOULDER", "SHOULDER_ABDUCTION"}:
        return "SHOULDER_ABDUCTION"
    if alias in {"ARM_CIRCULATION", "ARM_CIRCUMDUCTION", "CIRCUMDUCTION"}:
        return "ARM_CIRCUMDUCTION"
    if alias in {"ANKLE", "ANKLE_FLEXION"}:
        return "ANKLE"
    raise ValueError(f"Unsupported exercise: {exercise}")


def _template_candidates(exercise: str, side: str) -> list[Path]:
    ex = canonical_exercise_name(exercise)
    sd = side.upper()

    if ex == "SHOULDER_ABDUCTION":
        base = "left_master_template.json" if sd == "LEFT" else "right_master_template.json"
        return [
            TEMPLATE_DIR / f"shoulder_abduction_{sd.lower()}_master_template.json",
            TEMPLATE_DIR / base,
        ]

    if ex == "ARM_CIRCUMDUCTION":
        return [
            TEMPLATE_DIR / f"arm_circumduction_{sd.lower()}_master_template.json",
        ]

    # ANKLE
    return [
        TEMPLATE_DIR / f"ankle_{sd.lower()}_master_template.json",
        TEMPLATE_DIR / "ankle_master_template.json",
    ]


def load_template(side: str, exercise: str = EXERCISE_DEFAULT) -> list[float]:
    """
    Load the master template for 'LEFT' or 'RIGHT'.
    Returns the angle_sequence list.
    """
    for path in _template_candidates(exercise, side):
        if path.exists():
            with open(path, "r") as f:
                data = json.load(f)
            return data["angle_sequence"]

    raise FileNotFoundError(
        "Template not found for exercise/side. Looked for:\n"
        + "\n".join(str(p) for p in _template_candidates(exercise, side))
        + "\nRun step1_extract_exercise_templates.py first."
    )


def compute_dtw_distance(
    sequence_a: list[float],
    sequence_b: list[float],
) -> float:
    """
    Compute FastDTW distance between two 1-D angle sequences.
    FastDTW has O(N) time/space complexity — suitable for real-time use.

    Returns a non-negative float (lower = more similar).
    """
    a = np.array(sequence_a, dtype=np.float32).reshape(-1, 1)
    b = np.array(sequence_b, dtype=np.float32).reshape(-1, 1)
    distance, _ = fastdtw(a, b, dist=euclidean)
    return float(distance)


def compute_normalized_dtw_distance(
    sequence_a: list[float],
    sequence_b: list[float],
) -> tuple[float, float]:
    """
    Return both raw DTW distance and a length-normalized DTW distance.

    Normalization is important for live reps because sequences can vary in
    duration, and raw DTW distance grows with sequence length.
    """
    raw_distance = compute_dtw_distance(sequence_a, sequence_b)
    scale = max(len(sequence_a), len(sequence_b), 1)
    normalized_distance = raw_distance / scale
    return raw_distance, float(normalized_distance)


def normalize_score(normalized_dtw_distance: float, max_distance: float) -> int:
    """
    Convert a raw DTW distance into an integer accuracy score [0, 100].

    Mapping:
      distance = 0             → score = 100  (perfect)
      distance = max_distance  → score = 0    (completely wrong)
      distance > max_distance  → clamped to 0
    """
    score = 100.0 * (1.0 - normalized_dtw_distance / max(max_distance, 1e-6))
    score = np.clip(score, 0, 100)
    return int(score)


def _value_similarity(user_value: float, template_value: float, tolerance: float) -> float:
    gap = abs(user_value - template_value)
    similarity = 100.0 * (1.0 - gap / max(tolerance, 1e-6))
    return float(np.clip(similarity, 0, 100))


def blend_score(shape_score: int, user_peak: float, template_peak: float, user_range: float, template_range: float, cfg: dict) -> int:
    peak_score = _value_similarity(user_peak, template_peak, cfg["peak_tolerance_deg"])
    effective_template_range = max(template_range, cfg.get("range_floor_deg", 1e-6))
    range_ratio = user_range / max(effective_template_range, 1e-6)
    range_score = float(np.clip(100.0 * (1.0 - abs(1.0 - range_ratio)), 0, 100))

    blended = (
        cfg["shape_weight"] * shape_score
        + cfg["range_weight"] * range_score
        + cfg["peak_weight"] * peak_score
    )
    return int(np.clip(round(blended), 0, 100))


def classify_form(
    exercise: str,
    score: int,
    user_peak: float,
    template_peak: float,
    user_range: float,
    template_range: float,
) -> tuple[str, str]:
    cfg = EXERCISE_SETTINGS[canonical_exercise_name(exercise)]
    peak_gap = user_peak - template_peak  # positive = user did MORE than template
    range_ratio = user_range / max(template_range, 1e-6)

    # If user has MORE ROM than template, that is generally good in rehab (don't penalize heavily)
    if peak_gap > 0:
        effective_peak_gap = peak_gap * 0.4  # discount upward exceedance significantly
    else:
        effective_peak_gap = abs(peak_gap)   # penalize insufficient ROM normally

    if (
        score >= cfg["pass_score"]
        and effective_peak_gap <= cfg["peak_tolerance_deg"]
        and range_ratio >= cfg["range_ratio_min"]
    ):
        if peak_gap > 30:
            return "PROPER", "excellent range of motion — exceeds template"
        return "PROPER", "good range and motion match"

    if effective_peak_gap > cfg["peak_tolerance_deg"]:
        if peak_gap > 0:
            return "NEEDS WORK", "very large peak — check for compensation or trunk lean"
        return "NEEDS WORK", "insufficient peak movement — raise arm higher"

    if range_ratio < cfg["range_ratio_min"]:
        return "NEEDS WORK", "range of motion is too small — complete the full rep"

    if score < cfg["pass_score"]:
        return "NEEDS WORK", "motion pattern does not closely match the template"

    return "NEEDS WORK", "movement needs a cleaner repetition"


def score_repetition(
    user_sequence: list[float],
    side: str,
    exercise: str = EXERCISE_DEFAULT,
    template: list[float] | None = None,
) -> dict:
    """
    Full scoring pipeline for one exercise repetition.

    Args:
        user_sequence: list of shoulder angles from the user's rep
        side:          'LEFT' or 'RIGHT'
        template:      optional pre-loaded template (avoids re-loading from disk)

    Returns dict with keys:
        score         int [0-100]
        dtw_distance  float
        feedback      str (coaching message)
        details       dict (peak_angle, range_of_motion, template_peak)
    """
    ex = canonical_exercise_name(exercise)
    cfg = EXERCISE_SETTINGS[ex]

    if template is None:
        template = load_template(side, exercise=ex)

    if len(user_sequence) < 5:
        return {
            "score": 0,
            "dtw_distance": float("inf"),
            "normalized_dtw_distance": float("inf"),
            "feedback": "Too few data points - try again.",
            "verdict": "NEEDS WORK",
            "verdict_reason": "too few data points",
            "details": {},
        }

    raw_dist, normalized_dist = compute_normalized_dtw_distance(user_sequence, template)
    shape_score = normalize_score(normalized_dist, max_distance=cfg["max_norm_dtw"])

    # Compute extra diagnostics
    user_max   = float(np.max(user_sequence))
    user_min   = float(np.min(user_sequence))
    tmpl_max   = float(np.max(template))
    tmpl_min   = float(np.min(template))
    user_range = float(user_max - user_min)
    tmpl_range = float(tmpl_max - tmpl_min)

    score = blend_score(
        shape_score=shape_score,
        user_peak=user_max,
        template_peak=tmpl_max,
        user_range=user_range,
        template_range=tmpl_range,
        cfg=cfg,
    )

    verdict, verdict_reason = classify_form(
        exercise=ex,
        score=score,
        user_peak=user_max,
        template_peak=tmpl_max,
        user_range=user_range,
        template_range=tmpl_range,
    )

    details = {
        "peak_angle_user_deg":     round(user_max, 1),
        "peak_angle_template_deg": round(tmpl_max, 1),
        "range_of_motion_template_deg": round(tmpl_range, 1),
        "range_of_motion_deg":     round(user_range, 1),
        "dtw_distance":            round(raw_dist, 2),
        "normalized_dtw_distance": round(normalized_dist, 2),
        "shape_score":             shape_score,
        "verdict":                 verdict,
    }

    feedback = get_feedback(ex, score, user_max, tmpl_max, user_range)

    return {
        "score":        score,
        "shape_score":  shape_score,
        "dtw_distance": round(raw_dist, 2),
        "normalized_dtw_distance": round(normalized_dist, 2),
        "feedback":     feedback,
        "verdict":      verdict,
        "verdict_reason": verdict_reason,
        "details":      details,
    }


def get_feedback(
    exercise: str,
    score: int,
    user_peak: float,
    template_peak: float,
    user_range: float,
) -> str:
    """
    Generate a concise coaching message based on score and movement metrics.
    """
    lines = []

    # Primary score message
    if score >= SCORE_EXCELLENT:
        lines.append(f"Excellent form! Score: {score}/100")
    elif score >= SCORE_GOOD:
        lines.append(f"Good repetition. Score: {score}/100")
    elif score >= SCORE_FAIR:
        lines.append(f"Fair - keep practicing. Score: {score}/100")
    else:
        lines.append(f"Needs improvement. Score: {score}/100")

    # Range-of-motion feedback
    ex_label = canonical_exercise_name(exercise).replace("_", " ").title()
    deficit = template_peak - user_peak
    if deficit > 20:
        lines.append(
            f"   Tip ({ex_label}): Increase peak movement. You reached {user_peak:.0f} deg, "
            f"target is ~{template_peak:.0f} deg."
        )
    elif deficit < -10:
        lines.append(
            f"   Tip ({ex_label}): Slightly over-extended ({user_peak:.0f} deg). "
            f"Target is ~{template_peak:.0f} deg."
        )
    else:
        lines.append(
            f"   {ex_label} range looks good: {user_range:.0f} deg (peak {user_peak:.0f} deg)."
        )

    return "  ".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# STANDALONE SMOKE TEST
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("  DTW Scoring Engine - Smoke Test")
    print("=" * 60)

    for side in ["LEFT", "RIGHT"]:
        try:
            tmpl = load_template(side, exercise=EXERCISE_DEFAULT)
            print(f"\n  Loaded {side} template -> {len(tmpl)} frames")

            # Simulate a slightly imperfect user rep (add noise + scale down)
            rng = np.random.default_rng(42)
            user_rep = [
                v * 0.85 + rng.uniform(-5, 5) for v in tmpl
            ]
            # Simulate different speed (drop every 3rd frame)
            user_rep = user_rep[::1] + user_rep[:10]

            result = score_repetition(user_rep, side, exercise=EXERCISE_DEFAULT, template=tmpl)

            print(f"  DTW distance : {result['dtw_distance']}")
            print(f"  Score        : {result['score']}/100")
            print(f"  Feedback     : {result['feedback']}")
            print(f"  Details      : {result['details']}")

        except FileNotFoundError as e:
            print(f"\n  [SKIP {side}] {e}")

    print("\n" + "=" * 60)
    print("  Run step1_extract_master_template.py first if templates are missing.")
    print("=" * 60)
