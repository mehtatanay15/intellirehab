from pydantic import BaseModel

class InjuryCreate(BaseModel):
    body_part: str
    severity: str
    pain_level: int
    mobility_score: int
    preferred_mode: str
