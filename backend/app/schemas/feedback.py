from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class FeedbackCreate(BaseModel):
    user_id: Optional[str] = None
    injury_id: Optional[str] = None
    pain_feedback: Optional[int] = None
    mood: Optional[str] = None
    difficulty: Optional[str] = None
    notes: Optional[str] = None
    # Fields sent by the frontend
    pain_areas: Optional[List[str]] = None
    questionnaire_answers: Optional[Dict[str, Any]] = None
    concerns: Optional[str] = None
    satisfaction_score: Optional[int] = None


class ExerciseFeedbackCreate(BaseModel):
    user_id: str
    exercise_name: str
    pain_level: int
    difficulty: str
    notes: Optional[str] = ""


class FeedbackResponse(BaseModel):
    suggestions: List[str]
