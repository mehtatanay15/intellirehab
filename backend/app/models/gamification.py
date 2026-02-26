from datetime import datetime
from typing import List

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class Gamification(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    xp: int = 0
    level: int = 1
    badges: List[str] = Field(default_factory=list)
    streak_days: int = 0
    last_session_date: Optional[str] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
