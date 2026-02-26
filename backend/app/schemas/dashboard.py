from pydantic import BaseModel
from typing import List, Optional, Dict

# These schemas define the structure of the data returned by the dashboard endpoint.

class ExerciseSchema(BaseModel):
    exercise_name: str
    description: str = ""
    sets: int = 3
    reps: int = 10
    duration: str = "10 min"
    difficulty: str = "moderate"
    target_area: str = ""
    completed: bool = False

class ProgressSchema(BaseModel):
    pain_reduction_percentage: float

class DashboardData(BaseModel):
    user_id: str
    today_exercises: List[ExerciseSchema]
    nutrition: Optional[str]
    mental_tip: str
    progress: ProgressSchema
    xp: int
