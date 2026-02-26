import React from 'react';
import { motion } from 'framer-motion';

const DetailedSummary = ({ userData }) => {
    const analysis = userData.aiAnalysis || {};

    return (
        <div className="space-y-6">
            <div className="mb-8">
                <h2 className="text-2xl font-bold text-[#0f172a] mb-2">
                    Detailed Medical Summary
                </h2>
                <p className="text-gray-600">
                    A comprehensive breakdown of your AI-analyzed medical report in simple terms.
                </p>
            </div>

            {!userData.aiAnalysis ? (
                <div className="bg-yellow-50 p-6 rounded-xl border border-yellow-200 text-yellow-800">
                    <p>No detailed AI analysis found for this report yet. Please ensure the scan was clear.</p>
                </div>
            ) : (
                <div className="grid md:grid-cols-2 gap-6">
                    {/* Injury Story */}
                    <motion.div
                        initial={{ opacity: 0, scale: 0.95 }}
                        animate={{ opacity: 1, scale: 1 }}
                        className="md:col-span-2 bg-gradient-to-br from-[#f0f9ff] to-[#e0f2fe] p-6 rounded-2xl border border-[#22d3ee]/30"
                    >
                        <h3 className="text-lg font-semibold text-[#0f172a] mb-3 flex items-center gap-2">
                            <span className="text-2xl">📖</span> The Story of Your Injury
                        </h3>
                        <p className="text-gray-700 leading-relaxed whitespace-pre-wrap">
                            {analysis.injury_story || 'Your injury story is being generated.'}
                        </p>
                    </motion.div>

                    {/* Diagnosis & Severity */}
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.1 }}
                        className="bg-white p-6 rounded-2xl border border-gray-200 shadow-sm"
                    >
                        <h3 className="text-lg font-semibold text-[#0f172a] mb-4 flex items-center gap-2">
                            <span className="text-2xl">⚕️</span> Diagnosis Details
                        </h3>
                        <div className="space-y-4">
                            <div>
                                <p className="text-sm text-gray-500 mb-1">Medical Diagnosis</p>
                                <p className="font-medium text-gray-900">{analysis.diagnosis || 'Pending Review'}</p>
                            </div>
                            <div>
                                <p className="text-sm text-gray-500 mb-1">Severity Level</p>
                                <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${(analysis.severity || '').toLowerCase().includes('severe')
                                        ? 'bg-red-100 text-red-800'
                                        : (analysis.severity || '').toLowerCase().includes('moderate')
                                            ? 'bg-yellow-100 text-yellow-800'
                                            : 'bg-green-100 text-green-800'
                                    }`}>
                                    {analysis.severity || 'Unknown'}
                                </span>
                            </div>
                            <div>
                                <p className="text-sm text-gray-500 mb-1">Estimated Recovery Time</p>
                                <p className="font-medium text-gray-900 flex items-center gap-2">
                                    <span>⏳</span> {analysis.estimated_recovery || 'Consult physician'}
                                </p>
                            </div>
                        </div>
                    </motion.div>

                    {/* First Week Focus & Restrictions */}
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.2 }}
                        className="bg-white p-6 rounded-2xl border border-gray-200 shadow-sm"
                    >
                        <h3 className="text-lg font-semibold text-[#0f172a] mb-4 flex items-center gap-2">
                            <span className="text-2xl">🎯</span> Immediate Action Plan
                        </h3>
                        <div className="space-y-4">
                            <div className="bg-blue-50 p-4 rounded-xl border border-blue-100">
                                <p className="text-sm font-semibold text-blue-900 mb-2">First Week Focus</p>
                                <p className="text-sm text-blue-800 leading-relaxed">
                                    {analysis.first_week_focus || 'Rest and follow standard care protocols.'}
                                </p>
                            </div>

                            <div>
                                <p className="text-sm font-semibold text-red-900 mb-2 flex items-center gap-1">
                                    <span>⚠️</span> Activity Restrictions
                                </p>
                                <ul className="space-y-2">
                                    {(analysis.restrictions && analysis.restrictions.length > 0) ? (
                                        analysis.restrictions.map((item, idx) => (
                                            <li key={idx} className="flex items-start gap-2 text-sm text-red-700">
                                                <span className="mt-0.5">•</span>
                                                <span>{item}</span>
                                            </li>
                                        ))
                                    ) : (
                                        <li className="text-sm text-gray-500">No specific restrictions noted.</li>
                                    )}
                                </ul>
                            </div>
                        </div>
                    </motion.div>

                    {/* Recovery Timeline & Recommended Exercises */}
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.3 }}
                        className="md:col-span-2 bg-white p-6 rounded-2xl border border-gray-200 shadow-sm"
                    >
                        <div className="grid md:grid-cols-2 gap-8">
                            <div>
                                <h3 className="text-lg font-semibold text-[#0f172a] mb-3 flex items-center gap-2">
                                    <span className="text-2xl">📈</span> Recovery Timeline
                                </h3>
                                <p className="text-gray-700 leading-relaxed text-sm whitespace-pre-wrap">
                                    {analysis.recovery_timeline || 'A tailored timeline will be provided by your doctor.'}
                                </p>
                            </div>
                            <div>
                                <h3 className="text-lg font-semibold text-[#0f172a] mb-3 flex items-center gap-2">
                                    <span className="text-2xl">💪</span> Early Recommended Exercises
                                </h3>
                                <ul className="space-y-2">
                                    {(analysis.recommended_exercises && analysis.recommended_exercises.length > 0) ? (
                                        analysis.recommended_exercises.map((exercise, idx) => (
                                            <li key={idx} className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg border border-gray-100">
                                                <div className="w-6 h-6 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-600 font-bold text-xs">
                                                    {idx + 1}
                                                </div>
                                                <span className="text-sm text-gray-800 font-medium">{exercise}</span>
                                            </li>
                                        ))
                                    ) : (
                                        <li className="text-sm text-gray-500 p-3 bg-gray-50 rounded-lg">Wait for physician clearance before beginning exercises.</li>
                                    )}
                                </ul>
                            </div>
                        </div>
                    </motion.div>
                </div>
            )}
        </div>
    );
};

export default DetailedSummary;
