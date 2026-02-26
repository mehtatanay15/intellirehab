from fastapi import APIRouter, BackgroundTasks, HTTPException
from app.db.session import db
from app.services.genai_service import generate_weekly_report_summary
from bson import ObjectId
from datetime import datetime

router = APIRouter()

async def create_and_save_report(user_id: str, injury_id: str, progress_summary: str):
    """Background task to generate and save a weekly report."""
    report_text = await generate_weekly_report_summary(progress_summary)
    
    # In a real app, you'd generate a PDF and upload to a cloud storage
    # For now, we simulate a URL.
    pdf_url = f"simulated_storage/weekly_report_{user_id}_{datetime.utcnow().date()}.pdf"
    
    report_doc = {
        "user_id": user_id,
        "injury_id": injury_id,
        "week_range": f"{datetime.utcnow().isocalendar().year}-W{datetime.utcnow().isocalendar().week}",
        "summary_text": progress_summary,
        "ai_report_text": report_text,
        "pdf_url": pdf_url,
        "created_at": datetime.utcnow()
    }
    
    await db.reports.insert_one(report_doc)

@router.get("/{user_id}")
async def get_progress_data(user_id: str):
    """Gets the latest weekly progress data for a user."""
    try:
        user_oid = ObjectId(user_id)
    except Exception:
        user_oid = user_id
    user_query = {"$in": [user_oid, user_id]}
    progress_cursor = db.progress_data.find({"user_id": user_query}).sort("created_at", -1).limit(1)
    latest_progress = await progress_cursor.to_list(1)
    
    if not latest_progress:
        # Return empty defaults instead of 404 so frontend can still render
        return {
            "pain_trend": [],
            "mobility_trend": [],
            "adherence": 0,
            "sessions_this_week": 0,
            "weekly_data": []
        }
        
    # Assuming weekly_data is a list and we take the last entry
    latest_week = latest_progress[0].get("weekly_data", [])[-1] if latest_progress[0].get("weekly_data") else None

    if not latest_week:
         return {
            "pain_trend": [],
            "mobility_trend": [],
            "adherence": 0
        }

    return {
        "pain_trend": latest_week.get("pain_trend", []),
        "mobility_trend": latest_week.get("mobility_score", []),
        "adherence": latest_week.get("adherence_rate", 0)
    }

@router.post("/report/{user_id}/{injury_id}")
async def generate_progress_report(user_id: str, injury_id: str, background_tasks: BackgroundTasks):
    """Triggers the generation of a weekly progress report."""
    
    # Fetch latest progress to create a summary for the AI
    try:
        progress_data = await get_progress_data(user_id)
        
        pain_trend = progress_data.get('pain_trend', [])
        mobility_trend = progress_data.get('mobility_trend', [])
        adherence = progress_data.get('adherence', 0)

        if pain_trend and len(pain_trend) > 1:
            pain_change = pain_trend[-1] - pain_trend[0]
            progress_summary = (
                f"Patient adherence this week was {adherence}%. "
                f"Pain levels changed by {pain_change} points (from {pain_trend[0]} to {pain_trend[-1]}). "
            )
            if mobility_trend and len(mobility_trend) > 1:
                mobility_change = mobility_trend[-1] - mobility_trend[0]
                progress_summary += f"Mobility score changed by {mobility_change} points."
        else:
            progress_summary = f"Patient adherence: {adherence}%. Recovery in early stages with no trend data yet."

    except HTTPException:
        # Fallback if no progress data is found
        progress_summary = "No specific progress data available for this week. Please check adherence."

    background_tasks.add_task(create_and_save_report, user_id, injury_id, progress_summary)
    
    return {"status": "Weekly report generation has started."}
