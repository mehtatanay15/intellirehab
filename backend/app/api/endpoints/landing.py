from fastapi import APIRouter

router = APIRouter()

@router.get("/")
async def get_landing_page_data():
    return {
        "hero_title": "Recover Smarter. Heal Faster.",
        "features": [
            {"title": "AI Recovery", "description": "Personalized plans powered by AI"},
            {"title": "Gamified Rehab", "description": "Earn XP as you heal"}
        ],
        "cta": "Get Started"
    }
