# Onboarding Backend API Documentation

## Overview
The onboarding system collects comprehensive user information across 5 steps and creates a personalized rehabilitation plan using AI.

## API Endpoints

### 1. Complete Onboarding
**Endpoint:** `POST /api/v1/onboarding/complete`

**Headers:**
```
Authorization: Bearer <user_id>
```

**Request Body:**
```json
{
  "affectedArea": "knee-left",
  "condition": "post-surgery",
  "medicalReports": [
    {
      "name": "report1.pdf",
      "size": 1024000,
      "type": "application/pdf",
      "url": "data:application/pdf;base64,..."
    }
  ],
  "painLevel": 6,
  "mobilityLevel": 4,
  "activityLevel": "moderate",
  "dailyAvailability": "30-60",
  "recoveryStyle": "guided",
  "goals": ["pain-reduction", "mobility-improvement", "daily-activities"]
}
```

**Response:**
```json
{
  "success": true,
  "message": "Onboarding complete! Your personalized rehab plan is being generated.",
  "injury_id": "65f8a3b2c1234567890abcde"
}
```

**What it does:**
1. Creates an injury record with baseline metrics
2. Marks user as `onboarding_complete: true`
3. Triggers AI generation of personalized rehab plan (background task)
4. Returns immediately so user isn't blocked

---

### 2. Upload Medical Report
**Endpoint:** `POST /api/v1/onboarding/upload-medical-report`

**Headers:**
```
Authorization: Bearer <user_id>
Content-Type: multipart/form-data
```

**Request Body:**
Form data with file field:
- `file`: Medical report file (PDF, image, etc.)

**Response:**
```json
{
  "success": true,
  "report_id": "65f8a3b2c1234567890abcde",
  "filename": "mri_scan.pdf",
  "analysis": {
    "diagnosis": "ACL tear with moderate joint effusion",
    "severity": "moderate",
    "recommended_exercises": ["gentle range of motion", "quadriceps sets"],
    "restrictions": ["avoid pivoting", "no jumping"],
    "estimated_recovery": "12-16 weeks"
  }
}
```

**What it does:**
1. Accepts file upload (images, PDFs, documents)
2. Converts to base64 for Gemini AI analysis
3. Uses Gemini Vision API to analyze medical reports
4. Stores report and AI analysis in database
5. Returns structured analysis to frontend

---

## Authentication Updates

### Login Response
**Endpoint:** `POST /api/v1/auth/login`

**Updated Response:**
```json
{
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "token_type": "bearer",
  "user_id": "65f8a3b2c1234567890abcde",
  "onboarding_complete": false
}
```

**Frontend Logic:**
```javascript
const response = await loginUser(credentials);
localStorage.setItem('rehabAuthToken', response.access_token);
localStorage.setItem('rehabRefreshToken', response.refresh_token);
localStorage.setItem('rehabUserId', response.user_id);

// NEW: Check onboarding status
if (response.onboarding_complete) {
  navigate('/dashboard');
} else {
  navigate('/onboarding');
}
```

---

## Database Changes

### User Model
Added field:
```python
onboarding_complete: bool = False
```

This tracks whether the user has completed onboarding.

---

## Data Flow

### Step 1: Select Condition
**Data Collected:**
- `affectedArea`: Body part (e.g., "knee-left", "spine", "shoulder-right")
- `condition`: Condition type (e.g., "post-surgery", "sports-injury", "chronic-pain")

### Step 2: Upload Reports
**Data Collected:**
- `medicalReports`: Array of medical report files

**Frontend Handling:**
- Files stored locally in browser with `URL.createObjectURL`
- Can be uploaded immediately via `/upload-medical-report` endpoint
- Or sent as base64 in final submission

### Step 3: Health Questionnaire
**Data Collected:**
- `painLevel`: 0-10 scale
- `mobilityLevel`: 0-10 scale
- `activityLevel`: "sedentary" | "light" | "moderate" | "active"
- `dailyAvailability`: "15-30" | "30-60" | "60-90" | "90+"

### Step 4: Recovery Style
**Data Collected:**
- `recoveryStyle`: "guided" | "self-paced" | "gamified"
- `goals`: Array of goal IDs (e.g., ["pain-reduction", "mobility-improvement"])

### Step 5: Profile Summary
**Action:**
- Review all collected data
- Submit to `/onboarding/complete`

---

## AI Integration

### Rehab Plan Generation
The `/onboarding/complete` endpoint triggers background AI generation using Gemini:

**Input Context:**
```python
{
  "affected_area": "knee-left",
  "condition": "post-surgery",
  "pain_level": 6,
  "mobility_level": 4,
  "activity_level": "moderate",
  "daily_availability": "30-60",
  "recovery_style": "guided",
  "goals": ["pain-reduction", "mobility-improvement"]
}
```

**AI Generates:**
- Personalized exercise list with reps, sets, duration
- Nutrition plan tailored to recovery
- Mental wellness recommendations
- Progress milestones

---

## Implementation Notes

### Frontend Changes Required
**LoginPage.jsx** needs to be updated to check `onboarding_complete`:

```jsx
const handleLogin = async (e) => {
  e.preventDefault();
  try {
    const response = await fetch('http://127.0.0.1:8000/api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({
        username: formData.email,
        password: formData.password
      })
    });
    
    const data = await response.json();
    
    localStorage.setItem('rehabAuthToken', data.access_token);
    localStorage.setItem('rehabRefreshToken', data.refresh_token);
    localStorage.setItem('rehabUserId', data.user_id);
    
    // NEW: Conditional navigation based on onboarding status
    if (data.onboarding_complete) {
      navigate('/dashboard');
    } else {
      navigate('/onboarding');
    }
  } catch (error) {
    console.error('Login failed:', error);
  }
};
```

**OnBoardingPage.jsx** `handleFinish` function needs to be updated:

```jsx
const handleFinish = async () => {
  console.log('Final Form Data:', formData);
  
  try {
    const userId = localStorage.getItem('rehabUserId');
    const response = await fetch('http://127.0.0.1:8000/api/v1/onboarding/complete', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${userId}`
      },
      body: JSON.stringify(formData)
    });
    
    const data = await response.json();
    
    if (data.success) {
      // Show success message
      alert(data.message);
      // Navigate to dashboard
      navigate('/dashboard');
    } else {
      alert('Failed to complete onboarding');
    }
  } catch (error) {
    console.error('Onboarding error:', error);
    alert('Failed to complete onboarding');
  }
};
```

---

## Testing

### Test Onboarding Complete Endpoint
```bash
# 1. Login first
curl -X POST "http://127.0.0.1:8000/api/v1/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test@example.com&password=test123"

# 2. Use returned user_id to complete onboarding
curl -X POST "http://127.0.0.1:8000/api/v1/onboarding/complete" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <user_id>" \
  -d '{
    "affectedArea": "knee-left",
    "condition": "post-surgery",
    "medicalReports": [],
    "painLevel": 6,
    "mobilityLevel": 4,
    "activityLevel": "moderate",
    "dailyAvailability": "30-60",
    "recoveryStyle": "guided",
    "goals": ["pain-reduction", "mobility-improvement"]
  }'
```

### Test Medical Report Upload
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/onboarding/upload-medical-report" \
  -H "Authorization: Bearer <user_id>" \
  -F "file=@/path/to/medical-report.pdf"
```
