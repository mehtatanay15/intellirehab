from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class AIAnalysis(BaseModel):
    suggestions: List[str] = Field(default_factory=list)


class Feedback(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    injury_id: PyObjectId
    pain_feedback: int
    mood: str
    difficulty: str
    notes: Optional[str] = None
    ai_analysis: Optional[AIAnalysis] = None
    applied: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
