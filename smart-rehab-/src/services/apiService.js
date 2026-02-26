// API Service for RehabAI Platform
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1';

class APIService {
    constructor() {
        this.token = localStorage.getItem('authToken');
        this.userId = localStorage.getItem('userId');
    }

    setToken(token, userId) {
        this.token = token;
        this.userId = userId;
        localStorage.setItem('authToken', token);
        localStorage.setItem('userId', userId);
    }

    clearToken() {
        this.token = null;
        this.userId = null;
        localStorage.removeItem('authToken');
        localStorage.removeItem('userId');
    }

    async request(endpoint, options = {}) {
        const url = `${API_BASE_URL}${endpoint}`;
        const headers = {
            'Content-Type': 'application/json',
            ...options.headers,
        };

        if (this.token && !options.skipAuth) {
            headers['Authorization'] = `Bearer ${this.token}`;
        }

        try {
            const response = await fetch(url, {
                ...options,
                headers,
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.detail || 'API request failed');
            }

            return data;
        } catch (error) {
            console.error('API Error:', error);
            throw error;
        }
    }

    // ============ AUTH ENDPOINTS ============
    async register(email, password, fullName) {
        const data = await this.request('/auth/register', {
            method: 'POST',
            body: JSON.stringify({ email, password, fullName }),
            skipAuth: true,
        });

        this.setToken(data.access_token, data.user_id);
        return data;
    }

    async login(email, password) {
        const formData = new URLSearchParams();
        formData.append('username', email);
        formData.append('password', password);

        const data = await this.request('/auth/login', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: formData,
            skipAuth: true,
        });

        this.setToken(data.access_token, data.user_id);

        // Store user data for frontend pages
        const userData = {
            id: data.user_id,
            fullName: data.fullName || '',
            email: data.email || email,
            onboarding_complete: data.onboarding_complete,
        };
        localStorage.setItem('rehabUserData', JSON.stringify(userData));

        return data;
    }

    // ============ ONBOARDING ENDPOINTS ============
    async completeOnboarding(onboardingData) {
        return await this.request('/onboarding/complete', {
            method: 'POST',
            body: JSON.stringify(onboardingData),
        });
    }

    async uploadMedicalReport(files, reportType = 'scan', description = '') {
        const formData = new FormData();
        // Append multiple files
        if (Array.isArray(files)) {
            files.forEach(file => formData.append('files', file));
        } else {
            formData.append('files', files);
        }

        formData.append('report_type', reportType);
        formData.append('description', description);

        const url = `${API_BASE_URL}/reports/upload`;
        const response = await fetch(url, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${this.token}`,
            },
            body: formData,
        });

        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.detail || 'Upload failed');
        }
        return data;
    }

    async getReportStatus(reportId) {
        return await this.request(`/reports/status/${reportId}`);
    }

    async listMedicalReports() {
        return await this.request(`/reports/list`);
    }

    async getMedicalReport(reportId) {
        return await this.request(`/reports/${reportId}`);
    }

    // ============ DASHBOARD ENDPOINTS ============
    async getDashboard(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/dashboard/${id}`);
    }

    async getExercises(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/dashboard/exercises/${id}`);
    }

    async getNutritionPlan(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/dashboard/nutrition/${id}`);
    }

    async getMentalWellness(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/dashboard/mental-wellness/${id}`);
    }

    async logSession(sessionData) {
        return await this.request('/dashboard/session/log', {
            method: 'POST',
            body: JSON.stringify({
                user_id: this.userId,
                ...sessionData,
            }),
        });
    }

    // ============ GAMIFICATION ENDPOINTS ============
    async getGamification(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/gamification/${id}`);
    }

    async getGamificationContent(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/gamification/${id}/content`);
    }

    async updateXP(xpToAdd) {
        return await this.request(`/gamification/${this.userId}/update-xp?xp_to_add=${xpToAdd}`, {
            method: 'POST',
        });
    }

    async unlockBadge(badgeId) {
        return await this.request(`/gamification/${this.userId}/unlock-badge?badge_id=${badgeId}`, {
            method: 'POST',
        });
    }

    // ============ PROGRESS ENDPOINTS ============
    async getProgress(userId = null) {
        const id = userId || this.userId;
        return await this.request(`/progress/${id}`);
    }

    async generateProgressReport(userId = null, injuryId) {
        const id = userId || this.userId;
        return await this.request(`/progress/report/${id}/${injuryId}`, {
            method: 'POST',
        });
    }

    // ============ FEEDBACK ENDPOINTS ============
    async submitFeedback(feedbackData) {
        return await this.request('/feedback/', {
            method: 'POST',
            body: JSON.stringify({
                user_id: this.userId,
                ...feedbackData,
            }),
        });
    }

    async submitExerciseFeedback(exerciseName, painLevel, difficulty, notes = '') {
        return await this.request('/feedback/exercise-feedback', {
            method: 'POST',
            body: JSON.stringify({
                user_id: this.userId,
                exercise_name: exerciseName,
                pain_level: painLevel,
                difficulty,
                notes,
            }),
        });
    }

    async getFeedbackHistory(limit = 10) {
        return await this.request(`/feedback/history/${this.userId}?limit=${limit}`);
    }

    async applySuggestions(feedbackId) {
        return await this.request(`/feedback/apply-suggestions/${feedbackId}`, {
            method: 'POST',
        });
    }

    // ============ DOCTOR ENDPOINTS ============
    async getPatients() {
        return await this.request('/doctor/patients');
    }

    async getPatientAnalytics(patientId) {
        return await this.request(`/doctor/patient/${patientId}/analytics`);
    }

    async getPatientMessages(patientId) {
        return await this.request(`/doctor/patient/${patientId}/messages`);
    }

    async sendMessageToPatient(patientId, message, doctorId) {
        return await this.request(`/doctor/patient/${patientId}/message`, {
            method: 'POST',
            body: JSON.stringify({
                message,
                doctor_id: doctorId,
            }),
        });
    }

    async overridePlan(noteData) {
        return await this.request('/doctor/plan/override', {
            method: 'POST',
            body: JSON.stringify(noteData),
        });
    }

    // ============ LANDING PAGE ============
    async getLandingPageData() {
        return await this.request('/landing/', { skipAuth: true });
    }
}

// Create a singleton instance
const apiService = new APIService();

export default apiService;
