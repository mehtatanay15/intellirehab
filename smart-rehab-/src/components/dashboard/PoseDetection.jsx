import React, { useRef, useEffect, useState, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Pose } from '@mediapipe/pose';
import { Camera } from '@mediapipe/camera_utils';
import { drawConnectors, drawLandmarks } from '@mediapipe/drawing_utils';

const POSE_CONNECTIONS = [
    [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
    [11, 23], [12, 24], [23, 24], [23, 25], [24, 26], [25, 27], [26, 28],
    [27, 29], [28, 30], [29, 31], [30, 32], [15, 17], [16, 18], [17, 19], [18, 20]
];

function getAngle(a, b, c) {
    const radians = Math.atan2(c.y - b.y, c.x - b.x) - Math.atan2(a.y - b.y, a.x - b.x);
    let angle = Math.abs((radians * 180) / Math.PI);
    if (angle > 180) angle = 360 - angle;
    return angle;
}

const PoseDetection = ({ exercise, onComplete, onClose }) => {
    const videoRef = useRef(null);
    const canvasRef = useRef(null);
    const cameraRef = useRef(null);
    const poseRef = useRef(null);

    const [repCount, setRepCount] = useState(0);
    const [isUp, setIsUp] = useState(false);
    const [formScore, setFormScore] = useState(100);
    const [feedback, setFeedback] = useState('Position yourself in frame');
    const [isReady, setIsReady] = useState(false);
    const [cameraError, setCameraError] = useState(null);

    const targetReps = 10;
    const exerciseName = exercise?.name || 'Exercise';

    const analyzeForm = useCallback((landmarks) => {
        if (!landmarks || landmarks.length < 33) return;

        // Compute key angles
        const leftHip = landmarks[23];
        const leftKnee = landmarks[25];
        const leftAnkle = landmarks[27];
        const rightHip = landmarks[24];
        const rightKnee = landmarks[26];
        const rightAnkle = landmarks[28];
        const leftShoulder = landmarks[11];
        const rightShoulder = landmarks[12];

        const leftKneeAngle = getAngle(leftHip, leftKnee, leftAnkle);
        const rightKneeAngle = getAngle(rightHip, rightKnee, rightAnkle);
        const avgKneeAngle = (leftKneeAngle + rightKneeAngle) / 2;

        // Rep counting logic (knee flexion-based)
        if (avgKneeAngle < 100 && !isUp) {
            setIsUp(true);
            setRepCount(prev => {
                const next = prev + 1;
                if (next >= targetReps && onComplete) {
                    setTimeout(() => onComplete(next), 1000);
                }
                return next;
            });
        } else if (avgKneeAngle > 150) {
            setIsUp(false);
        }

        // Form scoring and feedback
        const shoulderDiff = Math.abs(leftShoulder.y - rightShoulder.y);
        const hipDiff = Math.abs(leftHip.y - rightHip.y);
        let score = 100;
        let tip = 'Great form! Keep going! 💪';

        if (shoulderDiff > 0.05) {
            score -= 20;
            tip = 'Keep your shoulders level';
        }
        if (hipDiff > 0.05) {
            score -= 15;
            tip = 'Keep your hips aligned';
        }
        if (avgKneeAngle < 60) {
            tip = 'Excellent depth!';
        }

        // Check visibility
        const avgVisibility = landmarks.reduce((sum, lm) => sum + (lm.visibility || 0), 0) / landmarks.length;
        if (avgVisibility < 0.5) {
            tip = 'Move back so your full body is visible';
            score -= 30;
        }

        setFormScore(Math.max(0, Math.min(100, score)));
        setFeedback(tip);
        setIsReady(true);
    }, [isUp, onComplete]);

    useEffect(() => {
        let camera;
        const initPose = async () => {
            try {
                const pose = new Pose({
                    locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/pose/${file}`,
                });

                pose.setOptions({
                    modelComplexity: 1,
                    smoothLandmarks: true,
                    enableSegmentation: false,
                    minDetectionConfidence: 0.5,
                    minTrackingConfidence: 0.5,
                });

                pose.onResults((results) => {
                    const canvas = canvasRef.current;
                    if (!canvas) return;
                    const ctx = canvas.getContext('2d');
                    canvas.width = videoRef.current.videoWidth;
                    canvas.height = videoRef.current.videoHeight;

                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                    ctx.drawImage(results.image, 0, 0, canvas.width, canvas.height);

                    if (results.poseLandmarks) {
                        // Draw skeleton
                        drawConnectors(ctx, results.poseLandmarks, POSE_CONNECTIONS, {
                            color: '#22d3ee', lineWidth: 3
                        });
                        drawLandmarks(ctx, results.poseLandmarks, {
                            color: '#a855f7', lineWidth: 1, radius: 4
                        });

                        analyzeForm(results.poseLandmarks);
                    }
                });

                poseRef.current = pose;

                if (videoRef.current) {
                    camera = new Camera(videoRef.current, {
                        onFrame: async () => {
                            if (poseRef.current) {
                                await poseRef.current.send({ image: videoRef.current });
                            }
                        },
                        width: 640,
                        height: 480,
                    });
                    cameraRef.current = camera;
                    camera.start();
                }
            } catch (err) {
                console.error('Pose detection error:', err);
                setCameraError('Could not start camera. Please check permissions.');
            }
        };

        initPose();

        return () => {
            if (cameraRef.current) {
                cameraRef.current.stop();
            }
            if (poseRef.current) {
                poseRef.current.close();
            }
        };
    }, [analyzeForm]);

    const progressPct = Math.min((repCount / targetReps) * 100, 100);

    const getScoreColor = () => {
        if (formScore >= 80) return 'text-green-400';
        if (formScore >= 50) return 'text-yellow-400';
        return 'text-red-400';
    };

    return (
        <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-[#0f172a]/95 backdrop-blur-md z-50 flex flex-col"
        >
            {/* Header */}
            <div className="flex items-center justify-between px-4 sm:px-6 py-3 bg-black/40">
                <div className="flex items-center gap-3">
                    <div className="w-10 h-10 bg-gradient-to-br from-[#22d3ee] to-[#a855f7] rounded-lg flex items-center justify-center">
                        <span className="text-white font-bold">AI</span>
                    </div>
                    <div>
                        <h2 className="text-white font-bold text-sm sm:text-lg">Pose Detection Coach</h2>
                        <p className="text-gray-400 text-xs">{exerciseName}</p>
                    </div>
                </div>
                <motion.button
                    whileHover={{ scale: 1.1 }}
                    whileTap={{ scale: 0.9 }}
                    onClick={onClose}
                    className="p-2 bg-red-500/20 hover:bg-red-500/40 rounded-lg transition-colors"
                >
                    <svg className="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                    </svg>
                </motion.button>
            </div>

            {/* Main content */}
            <div className="flex-1 flex flex-col lg:flex-row gap-4 p-3 sm:p-4 overflow-hidden">
                {/* Camera view */}
                <div className="flex-1 relative rounded-2xl overflow-hidden bg-black min-h-[300px]">
                    {cameraError ? (
                        <div className="absolute inset-0 flex items-center justify-center">
                            <div className="text-center p-6">
                                <span className="text-6xl mb-4 block">📷</span>
                                <p className="text-red-400 font-bold text-lg">{cameraError}</p>
                                <p className="text-gray-500 text-sm mt-2">Make sure camera access is allowed in your browser settings.</p>
                            </div>
                        </div>
                    ) : (
                        <>
                            <video ref={videoRef} className="hidden" playsInline />
                            <canvas ref={canvasRef} className="w-full h-full object-contain" />

                            {/* Overlay: rep counter badge */}
                            <div className="absolute top-4 left-4 bg-black/60 backdrop-blur-sm rounded-xl px-4 py-2">
                                <p className="text-xs text-gray-400">Reps</p>
                                <p className="text-3xl font-black text-white">{repCount}<span className="text-lg text-gray-400">/{targetReps}</span></p>
                            </div>

                            {/* Completed banner */}
                            <AnimatePresence>
                                {repCount >= targetReps && (
                                    <motion.div
                                        initial={{ scale: 0, opacity: 0 }}
                                        animate={{ scale: 1, opacity: 1 }}
                                        className="absolute inset-0 flex items-center justify-center bg-black/60"
                                    >
                                        <div className="text-center">
                                            <motion.div
                                                animate={{ scale: [1, 1.2, 1] }}
                                                transition={{ duration: 1, repeat: Infinity }}
                                                className="text-7xl mb-4"
                                            >🏆</motion.div>
                                            <h3 className="text-3xl font-black text-white">Exercise Complete!</h3>
                                            <p className="text-[#22d3ee] text-lg mt-2">+{exercise?.xp || 50} XP earned</p>
                                        </div>
                                    </motion.div>
                                )}
                            </AnimatePresence>

                            {/* Not ready indicator */}
                            {!isReady && !cameraError && (
                                <div className="absolute inset-0 flex items-center justify-center bg-black/40">
                                    <motion.div
                                        animate={{ opacity: [0.5, 1, 0.5] }}
                                        transition={{ duration: 2, repeat: Infinity }}
                                        className="text-center"
                                    >
                                        <div className="w-16 h-16 border-4 border-[#22d3ee] border-t-transparent rounded-full animate-spin mx-auto mb-4" />
                                        <p className="text-white font-bold">Initializing AI Pose Detection...</p>
                                        <p className="text-gray-400 text-sm mt-1">Please allow camera access</p>
                                    </motion.div>
                                </div>
                            )}
                        </>
                    )}
                </div>

                {/* Stats sidebar */}
                <div className="w-full lg:w-72 flex flex-row lg:flex-col gap-3 overflow-x-auto lg:overflow-visible">
                    {/* Form Score */}
                    <div className="min-w-[200px] lg:min-w-0 bg-white/5 backdrop-blur-md rounded-xl p-4 border border-white/10">
                        <h3 className="text-gray-400 text-xs uppercase tracking-wider mb-2">Form Score</h3>
                        <div className="flex items-end gap-2">
                            <span className={`text-4xl font-black ${getScoreColor()}`}>{formScore}</span>
                            <span className="text-gray-500 text-sm pb-1">/100</span>
                        </div>
                        <div className="h-2 bg-white/10 rounded-full mt-3 overflow-hidden">
                            <motion.div
                                animate={{ width: `${formScore}%` }}
                                className={`h-full rounded-full ${formScore >= 80 ? 'bg-green-400' : formScore >= 50 ? 'bg-yellow-400' : 'bg-red-400'}`}
                            />
                        </div>
                    </div>

                    {/* Feedback */}
                    <div className="min-w-[200px] lg:min-w-0 bg-gradient-to-br from-[#22d3ee]/10 to-[#a855f7]/10 border border-[#22d3ee]/20 rounded-xl p-4">
                        <h3 className="text-gray-400 text-xs uppercase tracking-wider mb-2">AI Feedback</h3>
                        <AnimatePresence mode="wait">
                            <motion.p
                                key={feedback}
                                initial={{ opacity: 0, y: 5 }}
                                animate={{ opacity: 1, y: 0 }}
                                exit={{ opacity: 0, y: -5 }}
                                className="text-white font-semibold text-sm"
                            >
                                {feedback}
                            </motion.p>
                        </AnimatePresence>
                    </div>

                    {/* Progress */}
                    <div className="min-w-[200px] lg:min-w-0 bg-white/5 backdrop-blur-md rounded-xl p-4 border border-white/10">
                        <h3 className="text-gray-400 text-xs uppercase tracking-wider mb-3">Progress</h3>
                        <div className="relative w-20 h-20 mx-auto">
                            <svg className="w-full h-full transform -rotate-90" viewBox="0 0 36 36">
                                <circle cx="18" cy="18" r="15.5" fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth="3" />
                                <circle
                                    cx="18" cy="18" r="15.5" fill="none"
                                    stroke="url(#progressGrad)" strokeWidth="3"
                                    strokeLinecap="round"
                                    strokeDasharray={`${progressPct} 100`}
                                />
                                <defs>
                                    <linearGradient id="progressGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                                        <stop offset="0%" stopColor="#22d3ee" />
                                        <stop offset="100%" stopColor="#a855f7" />
                                    </linearGradient>
                                </defs>
                            </svg>
                            <div className="absolute inset-0 flex items-center justify-center">
                                <span className="text-white font-black text-lg">{Math.round(progressPct)}%</span>
                            </div>
                        </div>
                    </div>

                    {/* Tips */}
                    <div className="min-w-[200px] lg:min-w-0 bg-white/5 backdrop-blur-md rounded-xl p-4 border border-white/10">
                        <h3 className="text-gray-400 text-xs uppercase tracking-wider mb-2">Quick Tips</h3>
                        <ul className="space-y-1 text-xs text-gray-300">
                            <li>• Stand 6-8 feet from camera</li>
                            <li>• Ensure good lighting</li>
                            <li>• Full body should be visible</li>
                            <li>• Move slowly and controlled</li>
                        </ul>
                    </div>
                </div>
            </div>
        </motion.div>
    );
};

export default PoseDetection;
