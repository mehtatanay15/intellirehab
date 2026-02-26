from pydantic import BaseModel
from typing import Optional, List
from app.models.doctor_note import PlanChanges

class DoctorNoteCreate(BaseModel):
    doctor_id: str
    patient_id: str
    message: str
    attachments: List[str] = []
    plan_changes: Optional[PlanChanges]
