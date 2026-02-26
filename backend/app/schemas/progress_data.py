from pydantic import BaseModel

class ProgressDataCreate(BaseModel):
    user_id: str
    injury_id: str
