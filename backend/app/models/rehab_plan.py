from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class Exercise(BaseModel):
    exercise_name: str
    description: str = ""
    sets: int
    reps: int
    duration: str
    difficulty: str
    target_area: str = ""
    completed: bool = False



class RehabPlan(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    injury_id: PyObjectId
    plan_version: int = 1
    created_by: str = "ai"  # ai, doctor
    exercises: List[Exercise] = Field(default_factory=list)
    nutrition_plan: Optional[str] = None
    wellness_plan: List[str] = Field(default_factory=list)
    status: str = "active"  # active, inactive
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
