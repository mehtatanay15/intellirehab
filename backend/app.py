from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import cv2
import numpy as np
import base64
import json
from pathlib import Path
from ultralytics import YOLO

from backend.engine import calculate_joint_angle, score_repetition_dtw, generate_llm_prompt, get_llm_coaching, load_template, KP_MAP

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load Model Once globally
print("Loading YOLO11-Pose model into memory...")
TARGET_MODEL = Path(__file__).parent.parent / "yolo11n-pose.pt"
model = YOLO(str(TARGET_MODEL))

@app.websocket("/api/stream")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    print("Client connected to stream!")
    
    user_angles = []
    total_frames_received = 0
    valid_joint_frames = 0
    smoothed_angle = None
    exercise = "Shoulder Abduction" # Defaults
    side = "RIGHT"
    api_key = None
    
    try:
        # First message should be configuration
        config_data = await websocket.receive_text()
        config = json.loads(config_data)
        
        if config.get("type") == "start":
            exercise = config.get("exercise", "Shoulder Abduction")
            side = config.get("side", "RIGHT").upper()
            api_key = config.get("api_key", None)
            master_template = load_template(exercise, side)
            
            await websocket.send_text(json.dumps({"type": "info", "message": f"Started {exercise} {side} track"}))
            print(f"Began session: {exercise} {side}")
            
            # Start streaming loop
            while True:
                data = await websocket.receive_text()
                msg = json.loads(data)
                
                if msg.get("type") == "frame":
                    total_frames_received += 1
                    base64_str = msg.get("image")
                    if base64_str.startswith("data:image"):
                        base64_str = base64_str.split(",")[1]
                    
                    # Decode base64 to OpenCV image
                    img_data = base64.b64decode(base64_str)
                    nparr = np.frombuffer(img_data, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if frame is not None:
                        # Process YOLO inference
                        results = model(frame, verbose=False)
                        if results and results[0].keypoints is not None and len(results[0].keypoints) > 0:
                            boxes = results[0].boxes.xywh.cpu().numpy()
                            areas = boxes[:, 2] * boxes[:, 3]
                            best_idx = int(np.argmax(areas))
                            kps = results[0].keypoints.data.cpu().numpy()[best_idx]
                            
                            h_idx, s_idx, e_idx = KP_MAP.get(side, KP_MAP["RIGHT"])
                            hip, shoulder, elbow = kps[h_idx], kps[s_idx], kps[e_idx]
                            
                            # Simple confidence check
                            if hip[2] > 0.3 and shoulder[2] > 0.3 and elbow[2] > 0.3:
                                angle = calculate_joint_angle(
                                    (hip[0], hip[1]), 
                                    (shoulder[0], shoulder[1]), 
                                    (elbow[0], elbow[1])
                                )
                                valid_joint_frames += 1

                                # Exponential smoothing reduces jitter from mobile frame capture.
                                if smoothed_angle is None:
                                    smoothed_angle = float(angle)
                                else:
                                    smoothed_angle = 0.75 * smoothed_angle + 0.25 * float(angle)
                                user_angles.append(smoothed_angle)
                                
                                # Send real-time angle back
                                await websocket.send_text(json.dumps({
                                    "type": "live_angle",
                                    "angle": round(smoothed_angle, 1)
                                }))
                                await websocket.send_text(json.dumps({
                                    "type": "tracking_status",
                                    "message": f"Tracking active ({len(user_angles)} frames)"
                                }))
                            else:
                                await websocket.send_text(json.dumps({
                                    "type": "tracking_status",
                                    "message": "Person detected, but joint confidence is low. Move closer and face camera."
                                }))
                        else:
                            await websocket.send_text(json.dumps({
                                "type": "tracking_status",
                                "message": "No person detected. Stand fully in frame."
                            }))
                    else:
                        await websocket.send_text(json.dumps({
                            "type": "tracking_status",
                            "message": "Camera frame decode failed."
                        }))
                                
                elif msg.get("type") == "stop":
                    print("Received STOP signal from client. Calculating score...")

                    tracking_ratio = valid_joint_frames / max(total_frames_received, 1)
                    if len(user_angles) < 12 or tracking_ratio < 0.25:
                        scoring_result = {
                            "score": 0,
                            "verdict": "ERROR",
                            "reason": "Tracking quality too low. Keep full upper body visible and retry.",
                            "metrics": {
                                "user_peak_deg": round(float(np.max(user_angles)), 1) if user_angles else 0.0,
                                "master_peak_deg": round(float(np.max(master_template)), 1) if master_template else 0.0,
                                "peak_variance_deg": 0.0,
                                "dtw_normalized": 0.0,
                                "tracked_frames": int(valid_joint_frames),
                                "tracking_ratio": round(float(tracking_ratio), 2),
                            },
                        }
                    else:
                        scoring_result = score_repetition_dtw(user_angles, master_template)

                    scoring_result.setdefault("metrics", {})
                    scoring_result["metrics"]["tracked_frames"] = int(valid_joint_frames)
                    scoring_result["metrics"]["tracking_ratio"] = round(float(tracking_ratio), 2)
                    
                    if scoring_result["score"] > 0:
                        llm_prompt = generate_llm_prompt(scoring_result, exercise)
                        scoring_result["feedback"] = get_llm_coaching(llm_prompt, api_key)
                    else:
                        scoring_result["feedback"] = "Could not detect enough movement. Stand clearly in frame and try again."
                        
                    await websocket.send_text(json.dumps({
                        "type": "final_result",
                        "result": scoring_result
                    }))
                    break
                    
    except WebSocketDisconnect:
        print("Client disconnected.")
    except Exception as e:
        print(f"WS Error: {e}")
        try:
            await websocket.send_text(json.dumps({"type": "error", "message": str(e)}))
        except:
            pass
