from pydantic import BaseModel
from typing import List

class ProfileCreate(BaseModel):
    full_name: str
    dob: str
    gender: str
    height_cm: int
    weight_kg: int
    blood_group: str
    contact_no: str
    medical_history: List[str]
