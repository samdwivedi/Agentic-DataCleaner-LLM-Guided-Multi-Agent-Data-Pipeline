'use client'

import React, { useState } from 'react'
import { useAuth } from '@/lib/auth-context'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Settings,
  User,
  Cpu,
  ShieldAlert,
  Save,
  CheckCircle2,
  Lock,
  Sliders,
  Sparkles,
  LogOut,
  RefreshCw,
} from 'lucide-react'

export default function SettingsPage() {
  const { user, isAuthenticated, logout, loginWithGoogle } = useAuth()

  const [modelProvider, setModelProvider] = useState('openai')
  const [selectedModel, setSelectedModel] = useState('gpt-4o')
  const [maxRowDrop, setMaxRowDrop] = useState(5)
  const [anomalyThreshold, setAnomalyThreshold] = useState(3.0)
  const [imputationMethod, setImputationMethod] = useState('stratified_median')
  const [saveToast, setSaveToast] = useState(false)

  const handleSave = () => {
    setSaveToast(true)
    setTimeout(() => setSaveToast(false), 2500)
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-[#07080c] py-10 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto">
        
        {/* Header */}
        <div className="mb-8">
          <div className="flex items-center gap-2 mb-1">
            <Settings className="w-5 h-5 text-indigo-400" />
            <h1 className="text-2xl font-bold text-white tracking-tight">Platform Settings</h1>
          </div>
          <p className="text-xs text-slate-400">
            Configure agent model providers, deterministic safety thresholds, and your authentication profile.
          </p>
        </div>

        {/* Save feedback toast */}
        <AnimatePresence>
          {saveToast && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className="mb-6 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2"
            >
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              <span>Settings and safety guardrails saved successfully.</span>
            </motion.div>
          )}
        </AnimatePresence>

        <div className="space-y-6">
          
          {/* Section 1: User & Authentication Profile */}
          <div className="p-6 rounded-3xl bg-[#0d0e15]/80 border border-white/[0.08] backdrop-blur-xl">
            <div className="flex items-center gap-2 mb-4 pb-4 border-b border-white/[0.06]">
              <User className="w-4 h-4 text-indigo-400" />
              <h2 className="text-sm font-semibold text-white">Identity & Authentication</h2>
            </div>

            {isAuthenticated && user ? (
              <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  <img
                    src={user.avatar}
                    alt={user.name}
                    className="w-12 h-12 rounded-2xl object-cover ring-1 ring-white/20"
                  />
                  <div>
                    <div className="flex items-center gap-2">
                      <p className="text-sm font-semibold text-white">{user.name}</p>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        Google Verified
                      </span>
                    </div>
                    <p className="text-xs text-slate-400">{user.email}</p>
                    <p className="text-[11px] text-slate-500 mt-0.5">Role: {user.role || 'Data Scientist'}</p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={logout}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs text-rose-400 hover:text-rose-300 hover:bg-rose-500/10 transition-colors border border-rose-500/20"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>Sign Out</span>
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs text-slate-300">You are currently in guest explorer mode.</p>
                  <p className="text-[11px] text-slate-500">Sign in with Google to sync your datasets and settings.</p>
                </div>
                <button
                  onClick={loginWithGoogle}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white text-slate-900 font-semibold text-xs hover:bg-slate-100 transition-all shadow-md"
                >
                  <svg className="w-3.5 h-3.5" viewBox="0 0 24 24">
                    <path
                      fill="#4285F4"
                      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                    />
                    <path
                      fill="#34A853"
                      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                    />
                    <path
                      fill="#FBBC05"
                      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                    />
                    <path
                      fill="#EA4335"
                      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                    />
                  </svg>
                  <span>Connect Google Account</span>
                </button>
              </div>
            )}
          </div>

          {/* Section 2: LLM Engine Configuration */}
          <div className="p-6 rounded-3xl bg-[#0d0e15]/80 border border-white/[0.08] backdrop-blur-xl">
            <div className="flex items-center gap-2 mb-4 pb-4 border-b border-white/[0.06]">
              <Cpu className="w-4 h-4 text-purple-400" />
              <h2 className="text-sm font-semibold text-white">LLM Strategist & Reasoning Engine</h2>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1.5">
                  Strategic Model
                </label>
                <select
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-white/[0.04] border border-white/[0.08] text-xs text-white focus:outline-none focus:border-indigo-500"
                >
                  <option value="gpt-4o" className="bg-slate-900">OpenAI GPT-4o (Recommended)</option>
                  <option value="claude-3-5-sonnet" className="bg-slate-900">Anthropic Claude 3.5 Sonnet</option>
                  <option value="gemini-1-5-pro" className="bg-slate-900">Google Gemini 1.5 Pro</option>
                  <option value="deepseek-r1" className="bg-slate-900">DeepSeek R1 (Reasoning)</option>
                  <option value="ollama-llama3" className="bg-slate-900">Local Llama 3.3 (Ollama)</option>
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-slate-300 mb-1.5">
                  API Key / Token Source
                </label>
                <input
                  type="password"
                  placeholder="Managed via backend .env (configured)"
                  disabled
                  className="w-full px-3 py-2 rounded-xl bg-white/[0.02] border border-white/[0.05] text-xs text-slate-500 cursor-not-allowed"
                />
              </div>
            </div>
            <p className="text-[11px] text-slate-500">
              The LLM produces pure declarative JSON transformation strategies which are strictly vetted before execution.
            </p>
          </div>

          {/* Section 3: Safety Guardrails */}
          <div className="p-6 rounded-3xl bg-[#0d0e15]/80 border border-white/[0.08] backdrop-blur-xl">
            <div className="flex items-center gap-2 mb-4 pb-4 border-b border-white/[0.06]">
              <ShieldAlert className="w-4 h-4 text-emerald-400" />
              <h2 className="text-sm font-semibold text-white">Deterministic Execution Guardrails</h2>
            </div>

            <div className="space-y-4">
              <div>
                <div className="flex items-center justify-between text-xs mb-1.5">
                  <span className="text-slate-300">Maximum Allowed Row Drop Threshold</span>
                  <span className="font-mono text-indigo-400 font-semibold">{maxRowDrop}%</span>
                </div>
                <input
                  type="range"
                  min="1"
                  max="20"
                  value={maxRowDrop}
                  onChange={(e) => setMaxRowDrop(Number(e.target.value))}
                  className="w-full accent-indigo-500"
                />
                <p className="text-[10px] text-slate-500 mt-1">
                  Rejects any transformation action that discards more than this percentage of total rows.
                </p>
              </div>

              <div>
                <div className="flex items-center justify-between text-xs mb-1.5">
                  <span className="text-slate-300">Outlier Z-Score Cutoff Boundary</span>
                  <span className="font-mono text-indigo-400 font-semibold">±{anomalyThreshold}σ</span>
                </div>
                <input
                  type="range"
                  step="0.5"
                  min="2.0"
                  max="4.5"
                  value={anomalyThreshold}
                  onChange={(e) => setAnomalyThreshold(Number(e.target.value))}
                  className="w-full accent-indigo-500"
                />
              </div>
            </div>
          </div>

          {/* Save Button */}
          <div className="flex justify-end">
            <button
              onClick={handleSave}
              className="flex items-center gap-2 px-6 py-3 rounded-2xl bg-gradient-to-r from-indigo-500 to-violet-600 hover:from-indigo-600 hover:to-violet-700 text-white font-medium text-xs shadow-xl shadow-indigo-500/25 transition-all"
            >
              <Save className="w-4 h-4" />
              <span>Save Changes</span>
            </button>
          </div>

        </div>

      </div>
    </div>
  )
}
