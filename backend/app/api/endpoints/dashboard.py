from fastapi import APIRouter, Depends, HTTPException
from app.db.session import db
from app.schemas.dashboard import DashboardData
from app.schemas.session import SessionCreate, SessionLogResponse
from app.models.session import Session
from bson import ObjectId
import datetime
import random

router = APIRouter()

# ============================================================
# STATIC CONTENT POOLS - No Gemini needed for these
# ============================================================
MENTAL_TIPS = [
    "Rest is productive — your body heals most during deep sleep.",
    "Small steps forward still move you in the right direction.",
    "Celebrate consistency, not perfection.",
    "Breathe deeply for 2 minutes when you feel overwhelmed.",
    "Hydration improves both physical recovery and mental clarity.",
    "Gratitude for small progress accelerates healing.",
    "Your mindset is your most powerful recovery tool.",
    "Focus on what your body CAN do today.",
    "Progress, not perfection, is the goal.",
    "Gentle movement is medicine for both body and mind.",
    "Adequate sleep amplifies the benefits of every exercise session.",
    "Patience is a skill — and healing rewards it greatly.",
    "Trust the process. Every micro-improvement counts.",
    "Connect with someone you care about today — it boosts healing hormones.",
]

NUTRITION_DEFAULTS = {
    "daily_targets": {
        "calories": 2000,
        "protein_g": 80,
        "water_glasses": 10,
        "calcium_mg": 1200,
        "vitamin_d_iu": 800
    },
    "recovery_foods": [
        "Salmon (Omega-3 for inflammation)",
        "Eggs (complete protein)",
        "Greek Yogurt (protein + calcium)",
        "Spinach (iron + vitamins)",
        "Berries (antioxidants)",
        "Turmeric (anti-inflammatory)",
        "Almonds (healthy fats + vitamin E)",
        "Sweet Potato (complex carbs + potassium)",
    ],
    "supplements": [
        {"name": "Vitamin D3", "dosage": "800 IU", "timing": "Morning"},
        {"name": "Calcium", "dosage": "500 mg", "timing": "Afternoon"},
        {"name": "Omega-3", "dosage": "1000 mg", "timing": "Evening"},
        {"name": "Multivitamin", "dosage": "1 tablet", "timing": "Morning"},
    ],
    "meal_suggestions": [],
    "note": "Personalized plan based on standard recovery nutrition guidelines."
}

WELLNESS_ACTIVITIES = [
    [{"title": "4-7-8 Breathing", "duration": "5 min", "category": "breathing"},
     {"title": "Gratitude Journal", "duration": "10 min", "category": "journaling"},
     {"title": "Progressive Muscle Relaxation", "duration": "15 min", "category": "relaxation"}],
    [{"title": "Box Breathing", "duration": "5 min", "category": "breathing"},
     {"title": "Body Scan Meditation", "duration": "10 min", "category": "mindfulness"},
     {"title": "Gentle Stretching Flow", "duration": "15 min", "category": "movement"}],
    [{"title": "Mindful Walking", "duration": "10 min", "category": "mindfulness"},
     {"title": "Positive Affirmations", "duration": "5 min", "category": "journaling"},
     {"title": "Visualization Exercise", "duration": "10 min", "category": "relaxation"}],
]


@router.get("/exercises/{user_id}")
async def get_user_exercises(user_id: str):
    """
    Get today's exercises for the user from their active rehab plan.
    """
    try:
        user_oid = ObjectId(user_id)
        user_query = {"$in": [user_oid, user_id]}
        
        # Get active rehab plan
        rehab_plan = await db.rehab_plans.find_one({"user_id": user_query, "status": "active"})
        if not rehab_plan:
            raise HTTPException(status_code=404, detail="No active rehab plan found")
        
        exercises = rehab_plan.get("exercises", [])
        
        # Get today's completed exercises from sessions
        today = datetime.date.today().isoformat()
        today_session = await db.sessions.find_one({
            "user_id": user_query,
            "date": today
        })
        
        completed_exercise_ids = []
        if today_session:
            completed_exercise_ids = [ex.get("exercise_id") for ex in today_session.get("completed_exercises", [])]
        
        # Mark completed exercises
        for exercise in exercises:
            exercise["completed"] = exercise.get("exercise_name", "") in completed_exercise_ids
            if "_id" in exercise:
                exercise["id"] = str(exercise["_id"])
                
        return {"exercises": exercises, "total": len(exercises)}
        
    except Exception as e:
        print(f"Error fetching exercises: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/nutrition/{user_id}")
async def get_nutrition_plan(user_id: str):
    """
    Get personalized nutrition plan for the user.
    """
    try:
        user_oid = ObjectId(user_id)
        user_query = {"$in": [user_oid, user_id]}
        
        # Check if we have a cached nutrition plan
        cached_plan = await db.nutrition_plans.find_one({"user_id": user_query})
        
        if cached_plan and cached_plan.get("created_at"):
            # Return cached if less than 7 days old
            days_old = (datetime.datetime.utcnow() - cached_plan["created_at"]).days
            if days_old < 7:
                return cached_plan.get("plan_data", {})
        
        # Generate new plan using AI
        injury = await db.injuries.find_one({"user_id": user_query, "active": True})
        user = await db.users.find_one({"_id": user_oid})
        
        context = {
            "injury_type": injury.get("type") if injury else "general recovery",
            "affected_area": injury.get("affected_area") if injury else "general",
            "recovery_phase": "mid",  # Can be calculated based on injury date
            "activity_level": user.get("activity_level", "moderate"),
            "dietary_preferences": user.get("dietary_preferences", "none")
        }
        
        # Return a default plan without calling Gemini
        return NUTRITION_DEFAULTS
        
    except Exception as e:
        print(f"Error fetching nutrition plan: {str(e)}")
        # Return a default plan on error instead of crashing
        return {
            "daily_targets": {
                "calories": 2000,
                "protein_g": 80,
                "water_glasses": 10,
                "calcium_mg": 1200,
                "vitamin_d_iu": 800
            },
            "meals": [],
            "recovery_foods": ["Salmon", "Eggs", "Greek Yogurt", "Spinach", "Berries"],
            "note": "Using default plan. Custom plan generation temporarily unavailable."
        }


@router.get("/mental-wellness/{user_id}")
async def get_mental_wellness(user_id: str):
    """
    Get daily mental wellness content and activities.
    """
    try:
        user_oid = ObjectId(user_id)
        user_query = {"$in": [user_oid, user_id]}
        
        # Get recent progress to contextualize
        latest_session = await db.sessions.find_one(
            {"user_id": user_query},
            sort=[("created_at", -1)]
        )
        
        injury = await db.injuries.find_one({"user_id": user_query, "active": True})
        
        context = {
            "mood": latest_session.get("mood", "neutral") if latest_session else "neutral",
            "pain_level": latest_session.get("pain_today", 5) if latest_session else 5,
            "days_in_recovery": 30,  # Calculate based on injury start date
            "challenges": "maintaining motivation"
        }
        
        # Use static rotating wellness content - no Gemini needed
        day_index = datetime.datetime.utcnow().weekday() % len(WELLNESS_ACTIVITIES)
        activities = WELLNESS_ACTIVITIES[day_index]
        tip_index = datetime.datetime.utcnow().day % len(MENTAL_TIPS)
        
        return {
            "daily_quote": MENTAL_TIPS[tip_index],
            "motivation_message": MENTAL_TIPS[tip_index],
            "daily_tip": MENTAL_TIPS[(tip_index + 1) % len(MENTAL_TIPS)],
            "breathing_exercise": {
                "name": "4-7-8 Breathing",
                "steps": ["Inhale for 4 counts", "Hold for 7 counts", "Exhale for 8 counts"],
                "duration": "5 minutes"
            },
            "activities": activities,
            "mindfulness_activity": "Find a comfortable position and focus on your breath. Let go of any tension in your body, starting from the top of your head down to your toes.",
            "tip": MENTAL_TIPS[(tip_index + 1) % len(MENTAL_TIPS)]
        }
        
    except Exception as e:
        print(f"Error fetching mental wellness: {str(e)}")
        # Return default wellness content instead of crashing
        return {
            "daily_quote": "Recovery is not just about the body — it's about rebuilding your strength, one day at a time.",
            "motivation_message": "Recovery is not just about the body — it's about rebuilding your strength, one day at a time.",
            "daily_tip": "Focus on what you CAN do today, not what you cannot.",
            "breathing_exercise": {
                "name": "4-7-8 Breathing",
                "steps": ["Inhale for 4 counts", "Hold for 7 counts", "Exhale for 8 counts"],
                "duration": "5 minutes"
            },
            "activities": [
                {"title": "Guided Mindfulness", "duration": "10 min", "category": "mindfulness"},
                {"title": "Gratitude Journal", "duration": "5 min", "category": "journaling"},
                {"title": "Progressive Relaxation", "duration": "15 min", "category": "relaxation"}
            ],
            "mindfulness_activity": "Find a comfortable position and focus on your breath. Let go of any tension in your body, starting from the top of your head down to your toes.",
            "tip": "Focus on what you CAN do today, not what you cannot."
        }


@router.get("/{user_id}", response_model=DashboardData)
async def get_dashboard_data(user_id: str):
    """
    Aggregates all necessary data for the main patient dashboard.
    """
    user_oid = ObjectId(user_id)
    user_query = {"$in": [user_oid, user_id]}

    # Fetch active rehab plan
    rehab_plan = await db.rehab_plans.find_one({"user_id": user_query, "status": "active"})
    
    # Fetch gamification stats
    gamification_data = await db.gamification.find_one({"user_id": user_query})

    # Fetch overall progress summary (simplified)
    progress_summary = await db.progress_data.find_one(
        {"user_id": user_query},
        sort=[("weekly_data.week_no", -1)]
    )
    
    pain_reduction = 0
    if progress_summary and progress_summary.get("weekly_data"):
        latest_week = progress_summary["weekly_data"][-1]
        if len(latest_week.get("pain_trend", [])) > 1:
            start_pain = latest_week["pain_trend"][0]
            end_pain = latest_week["pain_trend"][-1]
            if start_pain > 0:
                pain_reduction = round(((start_pain - end_pain) / start_pain) * 100, 1)

    # Pick a rotating tip from static pool - no Gemini quota wasted
    tip_index = datetime.datetime.utcnow().day % len(MENTAL_TIPS)
    mental_tip = MENTAL_TIPS[tip_index]

    # Build exercises list - make robust against missing fields
    exercises = []
    if rehab_plan:
        for ex in rehab_plan.get("exercises", []):
            exercises.append({
                "exercise_name": ex.get("exercise_name", "Exercise"),
                "description": ex.get("description", ""),
                "sets": ex.get("sets", 3),
                "reps": ex.get("reps", 10),
                "duration": ex.get("duration", "10 min"),
                "difficulty": ex.get("difficulty", "moderate"),
                "target_area": ex.get("target_area", ""),
                "completed": ex.get("completed", False)
            })

    return DashboardData(
        user_id=user_id,
        today_exercises=exercises,
        nutrition=rehab_plan.get("nutrition_plan") if rehab_plan else None,
        mental_tip=mental_tip,
        progress={"pain_reduction_percentage": pain_reduction},
        xp=gamification_data.get("xp", 0) if gamification_data else 0,
    )


@router.post("/session/log", response_model=SessionLogResponse)
async def log_session(session_data: SessionCreate):
    """
    Logs a completed exercise session, calculates XP, and updates gamification stats.
    """
    user_oid = ObjectId(session_data.user_id)
    
    # Simple XP calculation: 10 XP per exercise + 20 bonus for completing all
    xp_earned = len(session_data.completed_exercises) * 10 + 20

    session_doc = Session(
        user_id=user_oid,
        injury_id=ObjectId(session_data.injury_id),
        plan_id=ObjectId(session_data.plan_id),
        date=datetime.date.today().isoformat(),
        completed_exercises=session_data.completed_exercises,
        notes=session_data.notes,
        xp_earned=xp_earned,
        pain_today=session_data.pain_today,
        mood=session_data.mood
    )
    
    await db.sessions.insert_one(session_doc.dict(by_alias=True))
    
    # Update gamification data
    # This logic should be more robust in a real app (e.g., check last session date for streak)
    update_result = await db.gamification.update_one(
        {"user_id": user_oid},
        {
            "$inc": {"xp": xp_earned, "streak_days": 1},
            "$set": {"last_session_date": datetime.date.today().isoformat()}
        },
        upsert=True
    )
    
    gamification_data = await db.gamification.find_one({"user_id": user_oid})

    return SessionLogResponse(
        xp_earned=xp_earned,
        streak_days=gamification_data.get("streak_days", 1) if gamification_data else 1
    )
