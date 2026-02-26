from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class PlanChanges(BaseModel):
    reps: Optional[int] = None
    sets: Optional[int] = None
    rest_days: Optional[int] = None


class DoctorNote(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    doctor_id: PyObjectId
    patient_id: PyObjectId
    message: str
    attachments: List[str] = Field(default_factory=list)
    plan_changes: Optional[PlanChanges] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
