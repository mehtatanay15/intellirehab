from pydantic import BaseModel
from typing import List, Optional
from app.models.session import CompletedExercise

class SessionCreate(BaseModel):
    user_id: str
    injury_id: str
    plan_id: str
    date: str
    completed_exercises: List[CompletedExercise]
    notes: Optional[str]
    pain_today: int
    mood: str

class SessionLogResponse(BaseModel):
    xp_earned: int
    streak_days: int
