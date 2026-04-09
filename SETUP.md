# IntelliRehab — Startup Scripts

## Step 1: Set Your API Key
Open the `.env` file in the project root and replace the placeholder:
```
GROQ_API_KEY=gsk_your_real_key_here
```
Get a free key at https://console.groq.com

## Step 2: Set Your PC's Local IP
Open `frontend/config.js` and update:
```js
export const BACKEND_HOST = "192.168.1.XXX";  // ← your PC's IP
```
Find your IP by running `ipconfig` in PowerShell and looking for "IPv4 Address".

## Step 3: Start the Backend
```powershell
cd "d:\Tanay IMP\ipd-master\intellirehab"
py -m uvicorn backend.app:app --host 0.0.0.0 --port 8000 --reload
```

## Step 4: Start the React Native App
```powershell
cd "d:\Tanay IMP\ipd-master\intellirehab\frontend"
npx expo start
```
Scan the QR code with **Expo Go** on your phone (Android/iOS).

## How To Test
- **Live Tab**: Hit "Start Tracking", do the exercise in front of the camera, tap "Stop & Evaluate"
- **Upload Tab**: Pick a recorded exercise video, tap "Analyze My Form"
