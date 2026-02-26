from datetime import datetime
from typing import Optional, Dict, Any, List

from bson import ObjectId
from pydantic import BaseModel, Field

from .utils import PyObjectId


class ParsedData(BaseModel):
    injury_story: Optional[str] = None
    recovery_timeline: Optional[str] = None
    first_week_focus: Optional[str] = None
    diagnosis: Optional[str] = None
    severity: Optional[str] = None
    recommended_exercises: Optional[List[str]] = []
    restrictions: Optional[List[str]] = []
    estimated_recovery: Optional[str] = None


class MedicalReport(BaseModel):
    id: PyObjectId = Field(default_factory=PyObjectId, alias="_id")
    user_id: str  # Changed to string to match auth system
    report_type: str = "scan"  # scan, x-ray, mri, etc.
    filename: str
    file_data: str  # base64 encoded file data
    mime_type: str
    description: Optional[str] = None
    analysis_status: str = "pending"  # pending|processing|completed|failed
    ai_summary: Optional[str] = None
    ai_analysis: Optional[Dict[str, Any]] = None  # Full AI analysis JSON
    parsed_data: Optional[ParsedData] = None
    tts_audio_url: Optional[str] = None
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)
    error: Optional[str] = None

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
