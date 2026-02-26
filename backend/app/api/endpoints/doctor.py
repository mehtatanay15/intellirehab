from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db.session import db
from app.schemas.doctor_note import DoctorNoteCreate
from app.services.genai_service import generate_doctor_insights
from bson import ObjectId
from datetime import datetime
from typing import Optional


class SendMessageRequest(BaseModel):
    message: str
    doctor_id: str

router = APIRouter()


@router.get("/patients")
async def get_patients():
    """
    Get list of all patients with their current progress and injury information.
    """
    try:
        # Get all patient users
        patients_cursor = db.users.find({"role": "patient"})
        patients = await patients_cursor.to_list(100)
        
        patient_list = []
        for p in patients:
            user_id = p["_id"]
            
            # Get active injury
            injury = await db.injuries.find_one({"user_id": user_id, "active": True})
            
            # Get progress data
            progress = await db.progress_data.find_one({"user_id": user_id})
            
            # Get gamification stats for adherence
            gamification = await db.gamification.find_one({"user_id": user_id})
            
            # Calculate progress percentage
            progress_percent = 0
            pain_level = 0
            if progress and progress.get("weekly_data"):
                latest_week = progress["weekly_data"][-1] if progress["weekly_data"] else {}
                progress_percent = latest_week.get("adherence_rate", 0)
                pain_trend = latest_week.get("pain_trend", [])
                pain_level = pain_trend[-1] if pain_trend else 0
            
            # Get latest session for last active
            latest_session = await db.sessions.find_one(
                {"user_id": user_id},
                sort=[("created_at", -1)]
            )

            patient_list.append({
                "id": str(user_id),
                "name": p.get("fullName", p.get("full_name", p.get("email", "Unknown"))),
                "email": p.get("email"),
                "injury": injury.get("type", "N/A") if injury else "N/A",
                "affected_area": injury.get("affected_area", "N/A") if injury else "N/A",
                "progress": progress_percent,
                "pain_level": pain_level,
                "streak": gamification.get("streak_days", 0) if gamification else 0,
                "last_active": latest_session.get("created_at") if latest_session else None,
                "days_in_recovery": (datetime.utcnow() - injury.get("start_date", datetime.utcnow())).days if injury else 0
            })
        
        return {"patients": patient_list, "total": len(patient_list)}
        
    except Exception as e:
        print(f"Error fetching patients: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/patient/{patient_id}/analytics")
async def get_patient_analytics(patient_id: str):
    """
    Get detailed analytics for a specific patient using AI-generated insights.
    """
    try:
        user_oid = ObjectId(patient_id)
        
        # Gather patient data
        injury = await db.injuries.find_one({"user_id": user_oid, "active": True})
        progress = await db.progress_data.find_one({"user_id": user_oid})
        sessions = await db.sessions.find({"user_id": user_oid}).sort("date", -1).limit(10).to_list(10)
        feedback_list = await db.feedback.find({"user_id": user_oid}).sort("created_at", -1).limit(5).to_list(5)
        
        # Calculate metrics
        total_sessions = len(sessions)
        pain_trend = []
        mobility_trend = []
        
        if progress and progress.get("weekly_data"):
            for week in progress["weekly_data"]:
                pain_trend.extend(week.get("pain_trend", []))
                mobility_trend.extend(week.get("mobility_score", []))
        
        # Adherence calculation
        expected_sessions = ((datetime.utcnow() - injury.get("start_date", datetime.utcnow())).days 
                            if injury else 30)
        adherence_rate = min(100, (total_sessions / max(1, expected_sessions)) * 100)
        
        # Recent feedback summary
        recent_feedback = feedback_list[0].get("notes", "none") if feedback_list else "none"
        
        # Build context for AI
        patient_data = {
            "injury_type": injury.get("type") if injury else "unknown",
            "days_in_recovery": (datetime.utcnow() - injury.get("start_date", datetime.utcnow())).days if injury else 0,
            "adherence_rate": round(adherence_rate, 1),
            "pain_trend": pain_trend[-7:] if pain_trend else [],  # Last 7 readings
            "mobility_trend": mobility_trend[-7:] if mobility_trend else [],
            "exercises_completed": total_sessions,
            "total_exercises": expected_sessions,
            "recent_feedback": recent_feedback
        }
        
        # Generate AI insights
        ai_insights = await generate_doctor_insights(patient_data)
        
        return {
            "patient_id": patient_id,
            "injury_type": patient_data["injury_type"],
            "days_in_recovery": patient_data["days_in_recovery"],
            "adherence_rate": patient_data["adherence_rate"],
            "pain_trend": pain_trend,
            "mobility_trend": mobility_trend,
            "total_sessions": total_sessions,
            "ai_insights": ai_insights,
            "recent_feedback": recent_feedback
        }
        
    except Exception as e:
        print(f"Error fetching patient analytics: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/patient/{patient_id}/messages")
async def get_patient_messages(patient_id: str):
    """
    Get message history between doctor and patient.
    """
    try:
        user_oid = ObjectId(patient_id)
        
        messages_cursor = db.doctor_messages.find({
            "$or": [
                {"sender_id": user_oid},
                {"recipient_id": user_oid}
            ]
        }).sort("timestamp", -1).limit(50)
        messages = await messages_cursor.to_list(50)
        
        # Serialize ObjectIds for JSON response
        serialized = []
        for msg in messages:
            serialized.append({
                "id": str(msg.get("_id", "")),
                "sender_id": str(msg.get("sender_id", "")),
                "sender_type": msg.get("sender_type", "unknown"),
                "recipient_id": str(msg.get("recipient_id", "")),
                "recipient_type": msg.get("recipient_type", "unknown"),
                "message": msg.get("message", ""),
                "text": msg.get("message", ""),
                "timestamp": msg.get("timestamp").isoformat() if msg.get("timestamp") else None,
                "read": msg.get("read", False),
                "sender_name": msg.get("sender_name", "Doctor" if msg.get("sender_type") == "doctor" else "Patient")
            })
        
        return {"messages": serialized}
        
    except Exception as e:
        print(f"Error fetching messages: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/patient/{patient_id}/message")
async def send_message_to_patient(patient_id: str, body: SendMessageRequest):
    """
    Send a message from doctor to patient.
    """
    try:
        # Use a dummy ObjectId for non-ObjectId doctor_ids (e.g. 'dr_mitchell_1')
        try:
            sender_id = ObjectId(body.doctor_id)
        except Exception:
            sender_id = body.doctor_id

        message_doc = {
            "sender_id": sender_id,
            "sender_type": "doctor",
            "recipient_id": ObjectId(patient_id),
            "recipient_type": "patient",
            "message": body.message,
            "timestamp": datetime.utcnow(),
            "read": False
        }
        
        result = await db.doctor_messages.insert_one(message_doc)
        
        return {
            "success": True,
            "message_id": str(result.inserted_id),
            "timestamp": message_doc["timestamp"].isoformat()
        }
        
    except Exception as e:
        print(f"Error sending message: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/plan/override")
async def override_plan(note: DoctorNoteCreate):
    """
    Create a doctor's note to override or adjust a patient's rehab plan.
    """
    try:
        note_dict = note.dict()
        note_dict["created_at"] = datetime.utcnow()
        await db.doctor_notes.insert_one(note_dict)
        
        # If plan_changes are specified, update the rehab plan
        if note.plan_changes:
            user_oid = ObjectId(note.user_id)
            await db.rehab_plans.update_one(
                {"user_id": user_oid, "status": "active"},
                {"$set": {
                    "doctor_notes": note.notes,
                    "last_modified_by": "doctor",
                    "last_modified_at": datetime.utcnow()
                }}
            )
        
        return {"status": "plan override noted", "success": True}
        
    except Exception as e:
        print(f"Error creating doctor note: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
