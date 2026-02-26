from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class MedicalReportCreate(BaseModel):
    user_id: str
    injury_id: str

class ReportResponse(BaseModel):
    id: str
    message: str
    status: str

class ParsedDataSchema(BaseModel):
    injury_story: str
    recovery_timeline: str
    first_week_focus: str
    diagnosis: Optional[str] = None
    severity: Optional[str] = None
    recommended_exercises: Optional[List[str]] = []
    restrictions: Optional[List[str]] = []
    estimated_recovery: Optional[str] = None

class ReportStatus(BaseModel):
    id: str
    status: str
    ai_summary: Optional[str] = None
    ai_analysis: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
