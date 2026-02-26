from fastapi import APIRouter, HTTPException
from app.db.session import db
from app.models.user import PyObjectId
from app.services.genai_service import generate_gamification_content
from bson import ObjectId

router = APIRouter()


@router.get("/{user_id}")
async def get_gamification_data(user_id: str):
    """
    Get gamification data including XP, level, streaks, badges, and achievements.
    """
    try:
        user_oid = ObjectId(user_id)
    except Exception:
        user_oid = user_id
    user_query = {"$in": [user_oid, user_id]}
    gamification = await db.gamification.find_one({"user_id": user_query})
    if not gamification:
        # Initialize gamification data if not exists
        initial_data = {
            "user_id": user_oid,
            "xp": 0,
            "level": 1,
            "streak_days": 0,
            "badges": [],
            "achievements": [],
            "last_session_date": None
        }
        await db.gamification.insert_one(initial_data)
        gamification = initial_data
        
    # Add story stage based on level
    level = gamification.get("level", 1)
    story_stage = "Mobility Valley"
    if level > 3:
        story_stage = "Flexibility Forest"
    if level > 5:
        story_stage = "Strength Summit"
    if level > 8:
        story_stage = "Stability Plains"
    if level > 10:
        story_stage = "Recovery Peak"
        
    gamification["story_stage"] = story_stage
    
    # Convert ObjectId to string for JSON serialization
    if "_id" in gamification:
        gamification["_id"] = str(gamification["_id"])
    if "user_id" in gamification:
        gamification["user_id"] = str(gamification["user_id"])
    
    return gamification


@router.get("/{user_id}/content")
async def get_gamification_dynamic_content(user_id: str):
    """
    Generate dynamic gamification content using AI (quests, NPC dialogues, etc.).
    """
    try:
        user_oid = ObjectId(user_id)
        gamification = await db.gamification.find_one({"user_id": user_oid})
        
        context = {
            "level": gamification.get("level", 1) if gamification else 1,
            "xp": gamification.get("xp", 0) if gamification else 0,
            "chapter": gamification.get("story_stage", "Flexibility Forest") if gamification else "Flexibility Forest",
            "recent_achievement": gamification.get("badges", [])[-1] if gamification and gamification.get("badges") else "none"
        }
        
        content = await generate_gamification_content(context)
        return content
        
    except Exception as e:
        print(f"Error generating gamification content: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{user_id}/update-xp")
async def update_user_xp(user_id: str, xp_to_add: int):
    """
    Update user XP and calculate level progression.
    """
    try:
        user_oid = ObjectId(user_id)
        
        gamification = await db.gamification.find_one({"user_id": user_oid})
        
        if not gamification:
            gamification = {
                "user_id": user_oid,
                "xp": 0,
                "level": 1,
                "streak_days": 0,
                "badges": [],
                "achievements": []
            }
            await db.gamification.insert_one(gamification)
        
        new_xp = gamification.get("xp", 0) + xp_to_add
        
        # Calculate new level (100 XP per level)
        new_level = max(1, new_xp // 100)
        leveled_up = new_level > gamification.get("level", 1)
        
        await db.gamification.update_one(
            {"user_id": user_oid},
            {"$set": {"xp": new_xp, "level": new_level}}
        )
        
        return {
            "new_xp": new_xp,
            "new_level": new_level,
            "leveled_up": leveled_up,
            "xp_added": xp_to_add
        }
        
    except Exception as e:
        print(f"Error updating XP: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{user_id}/unlock-badge")
async def unlock_badge(user_id: str, badge_id: str):
    """
    Unlock a new badge for the user.
    """
    try:
        user_oid = ObjectId(user_id)
        
        result = await db.gamification.update_one(
            {"user_id": user_oid},
            {"$addToSet": {"badges": badge_id}}
        )
        
        return {"success": True, "badge_unlocked": badge_id}
        
    except Exception as e:
        print(f"Error unlocking badge: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
