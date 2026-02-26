from datetime import datetime
from typing import Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class BaselineMetrics(BaseModel):
    mobility_score: int
    pain_level: int


class Injury(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    body_part: str
    severity: str
    baseline_metrics: BaselineMetrics
    preferred_mode: str
    active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
