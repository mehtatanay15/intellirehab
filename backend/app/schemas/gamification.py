from pydantic import BaseModel

class GamificationCreate(BaseModel):
    user_id: str
