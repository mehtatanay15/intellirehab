from pydantic import BaseModel
from typing import List
from app.models.rehab_plan import Exercise, NutritionPlan

class RehabPlanCreate(BaseModel):
    user_id: str
    injury_id: str
    exercises: List[Exercise]
    nutrition_plan: NutritionPlan
    wellness_plan: List[str]
