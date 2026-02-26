from pydantic import BaseModel
from typing import List, Optional

class MedicalReportFile(BaseModel):
    name: str
    size: int
    type: str
    url: str  # This will be a base64 data URL or file path

class OnboardingData(BaseModel):
    affectedArea: str
    condition: str
    medicalReports: List[MedicalReportFile] = []
    painLevel: int
    mobilityLevel: int
    activityLevel: str
    dailyAvailability: str
    recoveryStyle: str
    goals: List[str]

class OnboardingResponse(BaseModel):
    success: bool
    message: str
    injury_id: Optional[str] = None
    rehab_plan_id: Optional[str] = None
