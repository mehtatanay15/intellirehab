from pydantic import BaseModel

class ReportCreate(BaseModel):
    user_id: str
    injury_id: str
    week_range: str
