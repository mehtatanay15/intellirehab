import os
import json
from typing import Dict, Any

import google.generativeai as genai
from google.generativeai import GenerativeModel

from app.core.config import settings

genai.configure(api_key=settings.GEMINI_API_KEY)

async def analyze_medical_report(files_data: list) -> Dict[str, Any]:
    """
    Analyzes medical report(s) (images or PDFs) using Gemini Pro Vision
    and returns a structured analysis with injury story, recovery timeline, and first week focus.
    files_data should be a list of dicts: [{"mime_type": "image/jpeg", "data": "base64..."}]
    """
    try:
        model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
        
        # Create image parts for all uploaded files
        image_parts = []
        for file_info in files_data:
            image_parts.append({
                "mime_type": file_info["mime_type"],
                "data": file_info["data"]
            })
        
        prompt = """Analyze this medical report. Provide a simple, easy-to-understand explanation for a patient.
        Return your response as a JSON object with these fields:
        1. "injury_story": Explain what happened to the body in layman's terms (e.g., "Your ACL is like a rubber band that helps your knee stay stable, and it got stretched too far.")
        2. "recovery_timeline": Give a general, visual-friendly timeline of what to expect
        3. "first_week_focus": What are the immediate goals for the first week of recovery?
        4. "diagnosis": The medical diagnosis from the report
        5. "severity": The severity level (mild, moderate, severe)
        6. "recommended_exercises": Array of recommended exercises
        7. "restrictions": Array of activity restrictions
        8. "estimated_recovery": Estimated recovery time
        
        Keep the language very simple, encouraging, and clear.
        
        Example response format:
        {
          "injury_story": "Your knee's ACL (anterior cruciate ligament) is like a strong rubber band that keeps your knee stable. It got overstretched during a twisting motion.",
          "recovery_timeline": "Week 1-2: Rest and ice. Week 3-4: Gentle exercises. Week 5-8: Strength building. Week 9-12: Return to activities.",
          "first_week_focus": "Rest your knee, apply ice 3-4 times daily for 15 minutes, and do gentle ankle pumps to prevent stiffness.",
          "diagnosis": "ACL sprain",
          "severity": "moderate",
          "recommended_exercises": ["gentle range of motion", "ankle pumps", "quad sets"],
          "restrictions": ["no pivoting", "no jumping", "avoid twisting motions"],
          "estimated_recovery": "8-12 weeks"
        }
        """
        
        response = await model.generate_content_async([prompt, *image_parts])
        
        # Parse JSON response
        try:
            # Clean markdown formatting if present
            cleaned_text = response.text.strip()
            if "```json" in cleaned_text:
                cleaned_text = cleaned_text.split("```json")[1].split("```")[0].strip()
            elif "```" in cleaned_text:
                cleaned_text = cleaned_text.split("```")[1].strip()
            
            return json.loads(cleaned_text)
        except (json.JSONDecodeError, AttributeError) as e:
            print(f"JSON parsing error: {e}")
            # Fallback structure
            return {
                "injury_story": response.text,
                "recovery_timeline": "Please consult your healthcare provider for a detailed timeline.",
                "first_week_focus": "Follow your doctor's initial care instructions.",
                "diagnosis": "See full analysis",
                "severity": "moderate",
                "recommended_exercises": [],
                "restrictions": [],
                "estimated_recovery": "Consult healthcare provider"
            }
    except Exception as e:
        print(f"Error analyzing medical report: {str(e)}")
        import traceback
        traceback.print_exc()
        raise Exception(f"Failed to analyze medical report: {str(e)}")


async def generate_weekly_report_summary(progress_data: str) -> str:
    """
    Generates a comprehensive weekly progress report.
    Uses a powerful model to analyze progress data and create a structured summary.
    """
    model = GenerativeModel("gemini-2.5-flash")
    prompt = f"""
    Based on the following weekly data, generate a summary report for a doctor or physiotherapist.
    Data: {progress_data}
    
    Report should include:
    1. **Pain Trend Analysis:** Comment on the trend of pain levels.
    2. **Mobility Score Change:** Highlight changes in mobility.
    3. **Adherence Rate:** Calculate and comment on exercise completion.
    4. **Suggested Focus for Next Week:** Provide AI-driven recommendations.
    
    Keep it professional but encouraging. Use markdown formatting.
    """
    response = await model.generate_content_async(prompt)
    return response.text


async def generate_quick_content(prompt: str) -> str:
    """
    Generates a short, quick piece of content, like a daily tip.
    Uses a fast, lightweight model for low-latency responses.
    """
    model = GenerativeModel("gemini-2.5-flash")
    response = await model.generate_content_async(prompt)
    return response.text


async def generate_adaptive_suggestions(feedback_data: str) -> Dict[str, Any]:
    """
    Based on user feedback, generate suggestions to adapt the rehab plan.
    """
    model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
    prompt = f"""
    A patient has provided the following feedback on their rehab session.
    Analyze it and provide a JSON object with a 'suggestions' key containing a list of 2-3 actionable recommendations 
    to adjust their plan. The suggestions should be specific and clear.

    Feedback:
    {feedback_data}

    Example Output:
    {{
        "suggestions": [
            "Increase Leg Raise reps from 12 to 15.",
            "Add a 5-minute warm-up cycling session before exercises.",
            "Consider swapping 'Deep Squats' for 'Half Squats' if pain persists above a 4/10."
        ]
    }}
    """
    response = await model.generate_content_async(prompt)
    try:
        cleaned_text = response.text.strip().replace("```json", "").replace("```", "").strip()
        return json.loads(cleaned_text)
    except (json.JSONDecodeError, AttributeError):
        return {"suggestions": ["Continue with the current plan and monitor pain."]}


async def generate_initial_rehab_plan(context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generates an initial rehabilitation plan based on onboarding context.
    Matches the structure from the onboarding flow.
    """
    model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
    prompt = f"""
    Create a comprehensive, personalized rehabilitation plan for a patient with the following details:

    **Injury Details:**
    - Affected Area: {context.get('affected_area')}
    - Condition: {context.get('condition')}
    - Pain Level (0-10): {context.get('pain_level')}
    - Mobility Level (0-10): {context.get('mobility_level')}
    - Activity Level: {context.get('activity_level')}
    - Daily Availability: {context.get('daily_availability')} minutes
    - Recovery Style: {context.get('recovery_style')}
    - Goals: {', '.join(context.get('goals', []))}

    You MUST return ONLY a valid JSON object matching this exact schema:
    {{
      "exercises": [
        {{
          "exercise_name": "string (name of exercise)",
          "description": "string (how to perform it)",
          "sets": number (integer),
          "reps": number (integer),
          "duration": "string (e.g. '5 minutes' or '30 seconds')",
          "difficulty": "string (Beginner, Intermediate, or Advanced)",
          "target_area": "string",
          "completed": boolean (always false)
        }}
      ],
      "nutrition_plan": "string (detailed paragraph about dietary recommendations)",
      "wellness_plan": [
        "string (mental wellness tip 1)",
        "string (mental wellness tip 2)"
      ]
    }}
    
    Ensure `exercises` has 4-6 exercises.
    Make recommendations appropriate for a {context.get('recovery_style')} recovery approach.
    """
    response = await model.generate_content_async(prompt)
    try:
        cleaned_text = response.text.strip()
        if "```json" in cleaned_text:
            cleaned_text = cleaned_text.split("```json")[1].split("```")[0].strip()
        elif "```" in cleaned_text:
            cleaned_text = cleaned_text.split("```")[1].strip()
        return json.loads(cleaned_text)
    except (json.JSONDecodeError, AttributeError) as e:
        print(f"Error parsing rehab plan: {e}")
        # Fallback plan
        return {
            "exercises": [
                {
                    "exercise_name": "Basic Range of Motion",
                    "description": "Gentle movements to maintain flexibility",
                    "sets": 2,
                    "reps": 10,
                    "duration": "5 minutes",
                    "difficulty": "Beginner",
                    "target_area": context.get('affected_area', 'general')
                }
            ],
            "nutrition_plan": "Maintain a balanced diet with adequate protein (60-80g daily) and hydration (2-3 liters water). Focus on whole foods and anti-inflammatory ingredients.",
            "wellness_plan": [
                "Practice mindful breathing for 5-10 minutes daily",
                "Set small, achievable recovery goals each week",
                "Stay positive and patient with your recovery journey"
            ]
        }


async def generate_nutrition_recommendation(user_context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generates personalized nutrition recommendations based on user's injury and recovery goals.
    """
    model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
    prompt = f"""
    Create a personalized nutrition plan for a patient recovering from {user_context.get('injury_type', 'injury')}.
    
    Patient details:
    - Affected Area: {user_context.get('affected_area')}
    - Recovery Phase: {user_context.get('recovery_phase', 'early')}
    - Activity Level: {user_context.get('activity_level')}
    - Dietary Preferences: {user_context.get('dietary_preferences', 'none specified')}
    
    Provide a JSON response with:
    1. `daily_targets`: Object with protein_g, calories, calcium_mg, vitamin_d_iu, water_glasses
    2. `meal_suggestions`: Array of meals (breakfast, lunch, dinner, snacks) with items and nutritional info
    3. `supplements`: Array of recommended supplements with dosage and timing
    4. `foods_to_avoid`: Array of foods to avoid during recovery
    5. `general_tips`: Array of 3-5 nutrition tips
    
    Focus on anti-inflammatory foods and nutrients that support tissue healing.
    """
    response = await model.generate_content_async(prompt)
    try:
        cleaned_text = response.text.strip()
        if "```json" in cleaned_text:
            cleaned_text = cleaned_text.split("```json")[1].split("```")[0].strip()
        elif "```" in cleaned_text:
            cleaned_text = cleaned_text.split("```")[1].strip()
        return json.loads(cleaned_text)
    except (json.JSONDecodeError, AttributeError) as e:
        print(f"Error parsing nutrition plan: {e}")
        return {
            "daily_targets": {"protein_g": 80, "calories": 2000, "calcium_mg": 1200, "vitamin_d_iu": 800, "water_glasses": 10},
            "meal_suggestions": [],
            "supplements": [],
            "foods_to_avoid": ["processed foods", "excessive sugar"],
            "general_tips": ["Stay hydrated", "Eat plenty of protein", "Include anti-inflammatory foods"]
        }


async def generate_mental_wellness_content(session_context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generates mental wellness activities and tips based on user's recovery progress and mood.
    """
    model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
    prompt = f"""
    Generate mental wellness support for a patient recovering from injury.
    
    Context:
    - Current Mood: {session_context.get('mood', 'neutral')}
    - Pain Level: {session_context.get('pain_level', 5)}/10
    - Days in Recovery: {session_context.get('days_in_recovery', 0)}
    - Recent Challenges: {session_context.get('challenges', 'general recovery')}
    
    Provide a JSON with:
    1. `daily_tip`: One encouraging tip for today
    2. `breathing_exercise`: A simple breathing exercise with steps
    3. `mindfulness_activity`: A 5-minute mindfulness activity
    4. `motivation_message`: An encouraging message
    5. `stress_relief_techniques`: Array of 3 quick stress relief techniques
    """
    response = await model.generate_content_async(prompt)
    try:
        cleaned_text = response.text.strip()
        if "```json" in cleaned_text:
            cleaned_text = cleaned_text.split("```json")[1].split("```")[0].strip()
        elif "```" in cleaned_text:
            cleaned_text = cleaned_text.split("```")[1].strip()
        return json.loads(cleaned_text)
    except (json.JSONDecodeError, AttributeError):
        return {
            "daily_tip": "Take recovery one day at a time. Progress isn't always linear.",
            "breathing_exercise": {"name": "4-7-8 Breathing", "steps": ["Inhale for 4 seconds", "Hold for 7 seconds", "Exhale for 8 seconds", "Repeat 4 times"]},
            "mindfulness_activity": "Spend 5 minutes doing a body scan meditation, noticing sensations without judgment.",
            "motivation_message": "Every small step forward is progress. Be patient and kind to yourself.",
            "stress_relief_techniques": ["Progressive muscle relaxation", "Guided imagery", "Gentle stretching"]
        }


async def generate_exercise_modifications(exercise_feedback: Dict[str, Any]) -> Dict[str, Any]:
    """
    Suggests exercise modifications based on user feedback about difficulty or pain.
    """
    model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
    prompt = f"""
    A patient reported the following about their exercise:
    - Exercise: {exercise_feedback.get('exercise_name')}
    - Pain Level During Exercise: {exercise_feedback.get('pain_level')}/10
    - Difficulty: {exercise_feedback.get('difficulty')}
    - Specific Issues: {exercise_feedback.get('notes', 'none')}
    
    Provide JSON with:
    1. `modifications`: Array of 2-3 specific modifications to make the exercise easier/safer
    2. `alternative_exercises`: Array of 2 alternative exercises that target the same area
    3. `progression_timeline`: When they can try the original exercise again
    4. `safety_concerns`: Any safety notes
    """
    response = await model.generate_content_async(prompt)
    try:
        cleaned_text = response.text.strip()
        if "```json" in cleaned_text:
            cleaned_text = cleaned_text.split("```json")[1].split("```")[0].strip()
        elif "```" in cleaned_text:
            cleaned_text = cleaned_text.split("```")[1].strip()
        return json.loads(cleaned_text)
    except (json.JSONDecodeError, AttributeError):
        return {
            "modifications": ["Reduce range of motion", "Decrease repetitions", "Add support/assistance"],
            "alternative_exercises": [],
            "progression_timeline": "Try again in 3-5 days",
            "safety_concerns": "If pain persists above 6/10, consult your healthcare provider"
        }


async def generate_doctor_insights(patient_data: Dict[str, Any]) -> str:
    """
    Generates insights and recommendations for doctors based on patient progress data.
    """
    model = GenerativeModel("gemini-2.5-flash")
    prompt = f"""
    Analyze this patient's recovery data and provide professional insights for their healthcare provider.
    
    Patient Data:
    - Injury: {patient_data.get('injury_type')}
    - Days in Recovery: {patient_data.get('days_in_recovery')}
    - Adherence Rate: {patient_data.get('adherence_rate')}%
    - Pain Trend: {patient_data.get('pain_trend', [])}
    - Mobility Score Trend: {patient_data.get('mobility_trend', [])}
    - Exercise Completion: {patient_data.get('exercises_completed')}/{patient_data.get('total_exercises')}
    - Recent Feedback: {patient_data.get('recent_feedback', 'none')}
    
    Provide a concise professional summary (3-4 paragraphs) covering:
    1. Overall progress assessment
    2. Areas of concern (if any)
    3. Recommended adjustments to the rehab plan
    4. When to schedule next consultation
    
    Use medical terminology appropriate for healthcare professionals.
    """
    response = await model.generate_content_async(prompt)
    return response.text


async def generate_gamification_content(achievement_context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generates gamification content like achievement descriptions, quest narratives, and motivational messages.
    """
    model = GenerativeModel("gemini-2.5-flash", generation_config={"response_mime_type": "application/json"})
    prompt = f"""
    Create engaging gamification content for a rehab platform.
    
    Context:
    - Current Level: {achievement_context.get('level', 1)}
    - XP: {achievement_context.get('xp', 0)}
    - Current Chapter: {achievement_context.get('chapter', 'Flexibility Forest')}
    - Recent Achievement: {achievement_context.get('recent_achievement', 'none')}
    
    Generate JSON with:
    1. `level_up_message`: Encouraging message for leveling up
    2. `daily_quest`: A fun daily quest description
    3. `npc_dialogue`: Motivational dialogue from a doctor NPC character
    4. `achievement_unlocked`: Description for the latest achievement
    5. `progress_narrative`: Story-based description of their progress
    """
    response = await model.generate_content_async(prompt)
    try:
        cleaned_text = response.text.strip()
        if "```json" in cleaned_text:
            cleaned_text = cleaned_text.split("```json")[1].split("```")[0].strip()
        elif "```" in cleaned_text:
            cleaned_text = cleaned_text.split("```")[1].strip()
        return json.loads(cleaned_text)
    except (json.JSONDecodeError, AttributeError):
        return {
            "level_up_message": "Congratulations! You've leveled up!",
            "daily_quest": "Complete today's exercises to earn bonus XP!",
            "npc_dialogue": "Keep up the great work! Your dedication is impressive.",
            "achievement_unlocked": "You've unlocked a new achievement!",
            "progress_narrative": "You're making excellent progress on your recovery journey!"
        }

import json
