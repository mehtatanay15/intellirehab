from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class Profile(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: PyObjectId
    full_name: str
    dob: str
    gender: str
    height_cm: Optional[int] = None
    weight_kg: Optional[int] = None
    blood_group: Optional[str] = None
    contact_no: Optional[str] = None
    medical_history: List[str] = Field(default_factory=list)
    injuries: List[PyObjectId] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
