from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Header, UploadFile, File
from typing import List, Optional
from datetime import datetime
from bson import ObjectId
import base64
import os

from app.schemas.onboarding import OnboardingData, OnboardingResponse
from app.db.session import db
from app.models.user import PyObjectId
from app.models.rehab_plan import RehabPlan
from app.models.injury import Injury
from app.services.genai_service import generate_initial_rehab_plan, analyze_medical_report
from app.services.auth_service import get_current_user

router = APIRouter()

async def get_current_user_id_from_token(current_user: dict = Depends(get_current_user)) -> str:
    """Extract user_id from current authenticated user."""
    return str(current_user["_id"])


async def create_rehab_plan(injury_dict: dict, injury_id: str, user_id: str, onboarding_data: dict):
    """Generate and save the initial rehab plan using AI synchronously."""
    try:
        # Prepare context for AI plan generation
        context = {
            "affected_area": onboarding_data["affectedArea"],
            "condition": onboarding_data["condition"],
            "pain_level": onboarding_data["painLevel"],
            "mobility_level": onboarding_data["mobilityLevel"],
            "activity_level": onboarding_data["activityLevel"],
            "daily_availability": onboarding_data["dailyAvailability"],
            "recovery_style": onboarding_data["recoveryStyle"],
            "goals": onboarding_data["goals"]
        }
        
        ai_plan_data = await generate_initial_rehab_plan(context)
        
        rehab_plan = RehabPlan(
            user_id=PyObjectId(user_id),
            injury_id=PyObjectId(injury_id),
            exercises=ai_plan_data.get("exercises", []),
            nutrition_plan=ai_plan_data.get("nutrition_plan"),
            wellness_plan=ai_plan_data.get("wellness_plan", []),
        )
        
        await db.rehab_plans.insert_one(rehab_plan.model_dump(by_alias=True, exclude=["id"]))
        print(f"Successfully created rehab plan for user {user_id}")
    except Exception as e:
        print(f"Error creating rehab plan synchronously: {str(e)}")
        import traceback
        traceback.print_exc()
        raise e


@router.post("/complete", response_model=OnboardingResponse)
async def complete_onboarding(
    data: OnboardingData,
    user_id: str = Depends(get_current_user_id_from_token)
):
    """
    Complete the onboarding process:
    1. Create injury record
    2. Trigger AI-generated rehab plan creation synchronously
    3. Mark user as onboarding_complete
    """
    try:
        # Create injury record
        injury = Injury(
            user_id=PyObjectId(user_id),
            body_part=data.affectedArea,
            severity="moderate",  # Default, can be enhanced later
            preferred_mode=data.recoveryStyle,
            baseline_metrics={
                "pain_level": data.painLevel,
                "mobility_score": data.mobilityLevel,
            }
        )
        
        injury_dict = injury.model_dump(by_alias=True, exclude=["id"])
        result = await db.injuries.insert_one(injury_dict)
        injury_id = str(result.inserted_id)
        
        # Mark user as onboarding complete
        await db.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"onboarding_complete": True, "updated_at": datetime.utcnow()}}
        )
        
        # Generate rehab plan synchronously so it's ready for the dashboard
        await create_rehab_plan(
            injury_dict, 
            injury_id, 
            user_id,
            data.model_dump()
        )
        
        return OnboardingResponse(
            success=True,
            message="Onboarding complete! Your personalized rehab plan is being generated.",
            injury_id=injury_id
        )
        
    except Exception as e:
        print(f"Onboarding error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to complete onboarding: {str(e)}"
        )


@router.post("/upload-medical-report")
async def upload_medical_report(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id_from_token)
):
    """
    Upload and analyze a medical report using Gemini AI.
    Returns AI analysis of the report.
    """
    try:
        # Read file content
        contents = await file.read()
        
        # Convert to base64 for AI analysis
        file_base64 = base64.b64encode(contents).decode('utf-8')
        
        # Get AI analysis
        analysis = await analyze_medical_report(file_base64, file.content_type)
        
        # Store medical report in database
        medical_report = {
            "user_id": ObjectId(user_id),
            "filename": file.filename,
            "content_type": file.content_type,
            "file_size": file.size if hasattr(file, 'size') else len(bytes(contents)),
            "upload_date": datetime.utcnow(),
            "ai_analysis": analysis
        }
        
        result = await db.medical_reports.insert_one(medical_report)
        
        return {
            "success": True,
            "report_id": str(result.inserted_id),
            "filename": file.filename,
            "analysis": analysis
        }
        
    except Exception as e:
        print(f"Medical report upload error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to upload medical report: {str(e)}"
        )
