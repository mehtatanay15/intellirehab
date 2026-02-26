from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class CompletedExercise(BaseModel):
    exercise_name: str
    reps_done: int = 0
    pain_after: int = 0


class Session(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    injury_id: PyObjectId
    plan_id: PyObjectId
    date: str
    completed_exercises: List[CompletedExercise] = Field(default_factory=list)
    notes: Optional[str] = None
    xp_earned: int = 0
    pain_today: int
    mood: str
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
