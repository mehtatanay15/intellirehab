# IntelliRehab - AI-Powered Rehabilitation Platform

## Project Structure

```
backend/        → FastAPI backend (deploy on Render)
smart-rehab-/   → React + Vite frontend (deploy on Vercel)
```

## Quick Start (Local Development)

### Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd smart-rehab-
npm install
npm run dev
```

## Deployment

- **Backend**: Render (Python Web Service)
- **Frontend**: Vercel (Vite/React)
- **Database**: MongoDB Atlas
