from typing import List

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class WeeklyData(BaseModel):
    week_no: int
    pain_trend: List[int] = Field(default_factory=list)
    mobility_score: List[int] = Field(default_factory=list)
    adherence_rate: float = 0.0


class ProgressData(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    injury_id: PyObjectId
    weekly_data: List[WeeklyData] = Field(default_factory=list)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
