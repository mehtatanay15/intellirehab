import base64
from fastapi import APIRouter, UploadFile, File, Depends, BackgroundTasks, HTTPException, Form, Header
from typing import List
from app.db.session import db
from app.models.medical_report import MedicalReport, ParsedData
from app.schemas.medical_report import ReportResponse, ReportStatus
from app.services.genai_service import analyze_medical_report
from app.services.auth_service import get_current_user
from bson import ObjectId
from datetime import datetime

router = APIRouter()

async def get_current_user_id(current_user: dict = Depends(get_current_user)) -> str:
    """Extract user_id from current authenticated user."""
    return str(current_user["_id"])

async def process_report_ai(report_ids: List[ObjectId], files_data: List[dict]):
    """
    Background task to process multiple uploaded medical reports with Gemini together,
    then update all database records with the same consolidated intelligence.
    """
    try:
        # Pass the array of files to Gemini
        ai_result = await analyze_medical_report(files_data)
        
        update_data = {
            "analysis_status": "completed",
            "ai_analysis": ai_result,
            "ai_summary": ai_result.get("injury_story", "Analysis completed"),
            "parsed_data": ParsedData(**ai_result).model_dump() if "injury_story" in ai_result else None
        }
        
        # Update all linked reports with the combined analysis
        await db.medical_reports.update_many(
            {"_id": {"$in": report_ids}},
            {"$set": update_data}
        )
        print(f"Successfully processed batch of {len(report_ids)} reports")
    except Exception as e:
        print(f"Error processing report AI: {str(e)}")
        await db.medical_reports.update_many(
            {"_id": {"$in": report_ids}},
            {"$set": {"analysis_status": "failed", "error": str(e)}}
        )

@router.post("/upload", response_model=ReportResponse)
async def upload_medical_report(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    report_type: str = Form("scan"),
    description: str = Form(None),
    user_id: str = Depends(get_current_user_id)
):
    """
    Upload multiple medical reports for consolidated AI analysis.
    - Stores file data (base64 in DB for simplicity)
    - Kicks off background task for Gemini analysis over ALL files together
    - Returns primary report_id to track status
    """
    from typing import List
    try:
        report_ids = []
        files_data = []
        
        for file in files:
            file_data_bytes = await file.read()
            base64data = base64.b64encode(file_data_bytes).decode("utf-8")
            mime_type = file.content_type or "image/jpeg"
            
            # Create new report record per file
            report = MedicalReport(
                user_id=user_id,
                report_type=report_type,
                filename=file.filename,
                file_data=base64data,
                mime_type=mime_type,
                description=description
            )
            
            result = await db.medical_reports.insert_one(report.model_dump(by_alias=True))
            report_ids.append(result.inserted_id)
            
            # Accumulate file structure for Gemini prompt
            files_data.append({
                "mime_type": mime_type,
                "data": base64data
            })

        # Start background AI analysis
        background_tasks.add_task(process_report_ai, report_ids, files_data)

        return ReportResponse(
            id=str(report_ids[0]) if report_ids else "",
            message=f"Upload of {len(files)} files successful. Consolidated analysis in progress.",
            status="processing"
        )
    except Exception as e:
        print(f"Error uploading reports: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@router.get("/status/{report_id}", response_model=ReportStatus)
async def get_medical_report_status(
    report_id: str,
    user_id: str = Depends(get_current_user_id)
):
    """
    Check the analysis status of a medical report.
    """
    try:
        oid = ObjectId(report_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid report ID")

    doc = await db.medical_reports.find_one({"_id": oid, "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Report not found")

    return ReportStatus(
        id=str(doc["_id"]),
        status=doc.get("analysis_status", "processing"),
        ai_summary=doc.get("ai_summary"),
        ai_analysis=doc.get("ai_analysis"),
        error=doc.get("error")
    )

@router.get("/list")
async def list_medical_reports(user_id: str = Depends(get_current_user_id)):
    """
    List all medical reports for the current user.
    """
    try:
        cursor = db.medical_reports.find({"user_id": user_id}).sort("uploaded_at", -1)
        reports = []
        async for doc in cursor:
            reports.append({
                "id": str(doc["_id"]),
                "filename": doc.get("filename"),
                "report_type": doc.get("report_type"),
                "description": doc.get("description"),
                "uploaded_at": doc.get("uploaded_at").isoformat() if doc.get("uploaded_at") else None,
                "analysis_status": doc.get("analysis_status", "processing"),
                "ai_summary": doc.get("ai_summary"),
                "ai_analysis": doc.get("ai_analysis"),  # Include full analysis object
            })
        return {"reports": reports}
    except Exception as e:
        print(f"Error listing reports: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to list reports: {str(e)}")

@router.get("/{report_id}")
async def get_medical_report(
    report_id: str,
    user_id: str = Depends(get_current_user_id)
):
    """
    Get detailed information about a specific medical report including full AI analysis.
    """
    try:
        oid = ObjectId(report_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid report ID")

    doc = await db.medical_reports.find_one({"_id": oid, "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Report not found")

    return {
        "id": str(doc["_id"]),
        "filename": doc.get("filename"),
        "report_type": doc.get("report_type"),
        "description": doc.get("description"),
        "uploaded_at": doc.get("uploaded_at").isoformat() if doc.get("uploaded_at") else None,
        "analysis_status": doc.get("analysis_status", "processing"),
        "ai_summary": doc.get("ai_summary"),
        "ai_analysis": doc.get("ai_analysis"),
        "error": doc.get("error")
    }

@router.delete("/{report_id}")
async def delete_medical_report(
    report_id: str,
    user_id: str = Depends(get_current_user_id)
):
    """
    Delete a medical report.
    """
    try:
        oid = ObjectId(report_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid report ID")

    result = await db.medical_reports.delete_one({"_id": oid, "user_id": user_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Report not found")

    return {"message": "Report deleted successfully", "id": report_id}
