from fastapi import APIRouter, HTTPException
from app.schemas.feedback import FeedbackCreate, FeedbackResponse, ExerciseFeedbackCreate
from app.db.session import db
from app.services.genai_service import generate_adaptive_suggestions, generate_exercise_modifications
from app.models.feedback import Feedback
from bson import ObjectId
from datetime import datetime

router = APIRouter()


@router.post("/")
async def submit_feedback(feedback_data: FeedbackCreate):
    """
    Accepts user feedback, generates AI-driven adaptive suggestions,
    and stores the feedback session.
    Handles both the structured (pain_feedback/mood/difficulty) and
    flexible (questionnaire_answers/pain_areas/concerns) formats from the frontend.
    """
    # Extract fields from either format
    pain_val = feedback_data.pain_feedback
    mood_val = feedback_data.mood
    difficulty_val = feedback_data.difficulty
    notes_val = feedback_data.notes

    if feedback_data.questionnaire_answers:
        qa = feedback_data.questionnaire_answers
        pain_val = pain_val or qa.get("pain_level", 5)
        mood_val = mood_val or str(qa.get("mood", qa.get("mood_checkin", "neutral")))
        difficulty_val = difficulty_val or qa.get("difficulty", "moderate")
    if feedback_data.concerns:
        notes_val = notes_val or feedback_data.concerns

    feedback_prompt = (
        f"Pain: {pain_val or 5}/10, "
        f"Mood: {mood_val or 'neutral'}, "
        f"Difficulty: {difficulty_val or 'moderate'}. "
        f"Notes: '{notes_val or ''}'"
    )

    # Get adaptive suggestions from Gemini
    try:
        ai_response = await generate_adaptive_suggestions(feedback_prompt)
    except Exception as e:
        print(f"AI suggestion generation failed: {e}")
        ai_response = {"suggestions": ["Continue your current plan and monitor progress."]}

    # Store feedback in DB (use a dummy injury_id if not provided)
    try:
        injury_id_str = feedback_data.injury_id or "000000000000000000000000"
        feedback_doc = {
            "user_id": ObjectId(feedback_data.user_id) if feedback_data.user_id else None,
            "injury_id": ObjectId(injury_id_str) if ObjectId.is_valid(injury_id_str) else None,
            "pain_feedback": pain_val or 5,
            "mood": mood_val or "neutral",
            "difficulty": difficulty_val or "moderate",
            "notes": notes_val,
            "pain_areas": feedback_data.pain_areas,
            "satisfaction_score": feedback_data.satisfaction_score,
            "ai_analysis": ai_response,
            "applied": False,
            "created_at": datetime.utcnow()
        }
        await db.feedback.insert_one(feedback_doc)
    except Exception as e:
        print(f"Error storing feedback: {e}")

    return {
        "suggestions": ai_response.get("suggestions", []),
        "recommendation": ai_response
    }


@router.post("/exercise-feedback")
async def submit_exercise_feedback(data: ExerciseFeedbackCreate):
    """
    Submit feedback about a specific exercise and get AI-generated modifications.
    """
    try:
        exercise_feedback = {
            "exercise_name": data.exercise_name,
            "pain_level": data.pain_level,
            "difficulty": data.difficulty,
            "notes": data.notes
        }
        
        # Get AI-generated modifications
        try:
            modifications = await generate_exercise_modifications(exercise_feedback)
        except Exception as e:
            print(f"AI modification generation failed: {e}")
            modifications = {"suggestions": ["Continue with current form and intensity."]}
        
        # Store feedback in database
        feedback_doc = {
            "user_id": ObjectId(data.user_id),
            "exercise_name": data.exercise_name,
            "pain_level": data.pain_level,
            "difficulty": data.difficulty,
            "notes": data.notes,
            "modifications": modifications,
            "created_at": datetime.utcnow()
        }
        
        await db.exercise_feedback.insert_one(feedback_doc)
        
        return {
            "success": True,
            "exercise_name": data.exercise_name,
            "modifications": modifications
        }
        
    except Exception as e:
        print(f"Error processing exercise feedback: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history/{user_id}")
async def get_feedback_history(user_id: str, limit: int = 10):
    """
    Get feedback history for a user.
    """
    try:
        user_oid = ObjectId(user_id)
        
        feedback_list = await db.feedback.find(
            {"user_id": user_oid}
        ).sort("created_at", -1).limit(limit).to_list(limit)
        
        # Convert ObjectIds to strings
        for feedback in feedback_list:
            if "_id" in feedback:
                feedback["_id"] = str(feedback["_id"])
            if "user_id" in feedback:
                feedback["user_id"] = str(feedback["user_id"])
            if "injury_id" in feedback:
                feedback["injury_id"] = str(feedback["injury_id"])
        
        return {"feedback_history": feedback_list}
        
    except Exception as e:
        print(f"Error fetching feedback history: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/apply-suggestions/{feedback_id}")
async def apply_feedback_suggestions(feedback_id: str):
    """
    Mark feedback suggestions as applied to the rehab plan.
    """
    try:
        oid = ObjectId(feedback_id)
        
        result = await db.feedback.update_one(
            {"_id": oid},
            {"$set": {"applied": True, "applied_at": datetime.utcnow()}}
        )
        
        if result.modified_count == 0:
            raise HTTPException(status_code=404, detail="Feedback not found")
        
        return {"success": True, "message": "Suggestions applied to plan"}
        
    except Exception as e:
        print(f"Error applying suggestions: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
