"""
IntelliRehab - Interactive Launcher
====================================
Run this script for a menu-driven demo.
Just run:  py run_demo.py
"""
import subprocess
import sys
import os
import cv2

EXERCISES = {
    "1": ("shoulder_abduction", "RIGHT", "Shoulder Abduction - RIGHT arm"),
    "2": ("shoulder_abduction", "LEFT",  "Shoulder Abduction - LEFT arm"),
    "3": ("arm_circumduction",  "RIGHT", "Arm Circumduction - RIGHT arm"),
    "4": ("arm_circumduction",  "LEFT",  "Arm Circumduction - LEFT arm"),
    "5": ("ankle",              "RIGHT", "Ankle Rotation - RIGHT foot"),
    "6": ("ankle",              "LEFT",  "Ankle Rotation - LEFT foot"),
}

ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")


def read_env():
    env = {}
    try:
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    except Exception:
        pass
    return env


def write_env(env: dict):
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        for k, v in env.items():
            f.write(f"{k}={v}\n")


def find_working_camera():
    """Auto-detect the working camera index."""
    print("  Detecting camera...", end=" ", flush=True)
    for i in range(4):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            ret, frame = cap.read()
            cap.release()
            if ret and frame is not None and frame.size > 0:
                print(f"Found camera {i} ✓")
                return i
        else:
            cap.release()
    print("None found!")
    return 0


def check_and_prompt_api_key(env: dict) -> dict:
    key = env.get("GROQ_API_KEY", "").strip()
    if key and key != "your_groq_api_key_here":
        print(f"  ✅  Groq API Key loaded: {key[:12]}...")
        return env

    print()
    print("  ══════════════════════════════════════════════════════")
    print("  ⚠  GROQ API KEY MISSING — LLM scoring is disabled")
    print("  ══════════════════════════════════════════════════════")
    print("  Get a FREE key at: https://console.groq.com")
    print()
    new_key = input("  Paste your Groq API key here (or press Enter to skip): ").strip()
    if new_key and new_key.startswith("gsk_"):
        env["GROQ_API_KEY"] = new_key
        env.setdefault("GROQ_MODEL", "llama3-8b-8192")
        write_env(env)
        print("  ✅  API key saved to .env!")
    else:
        print("  ⚠  Skipping — fallback text will be used for coaching.")
    print()
    return env


def main():
    print()
    print("=" * 60)
    print("   IntelliRehab — AI Physiotherapy Demo")
    print("   Powered by YOLO11-Pose + DTW + Groq LLM")
    print("=" * 60)
    print()

    env = read_env()
    env = check_and_prompt_api_key(env)

    print("  Select exercise:")
    for k, (ex, side, label) in EXERCISES.items():
        print(f"    [{k}] {label}")
    print()

    choice = input("  Enter number (default=1): ").strip() or "1"
    if choice not in EXERCISES:
        print("  Invalid choice, defaulting to 1.")
        choice = "1"

    exercise, side, label = EXERCISES[choice]

    # Auto-detect camera
    camera = find_working_camera()

    print()
    print(f"  Starting: {label}")
    print(f"  Camera  : {camera}")
    print()
    print("=" * 60)
    print("  CONTROLS:")
    print("    SPACE — Start / Stop recording a repetition")
    print("    Q     — Quit and end session")
    print()
    print("  HOW TO USE:")
    print("    1. Stand so your full upper body is visible in the window")
    print("    2. Wait until the body skeleton appears on screen")
    print("    3. Press SPACE — red recording dot appears")
    print("    4. Perform ONE complete rep of the exercise slowly")
    print("    5. Press SPACE again — AI score + coaching appears")
    print("    6. Repeat as many times as you like, press Q to quit")
    print("=" * 60)
    print()

    subprocess.run([
        sys.executable,
        "step3_webcam_test.py",
        "--exercise", exercise,
        "--side", side,
        "--camera", str(camera),
    ])


if __name__ == "__main__":
    main()
