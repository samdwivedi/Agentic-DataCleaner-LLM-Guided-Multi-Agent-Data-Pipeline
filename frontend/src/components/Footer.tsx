'use client'

import React from 'react'
import Link from 'next/link'
import { Sparkles, ShieldCheck, Cpu } from 'lucide-react'

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white py-10 px-4 sm:px-6 lg:px-8 mt-auto text-xs text-slate-500">
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-6">
        
        {/* Brand & Mission */}
        <div className="flex flex-col items-center md:items-start gap-2">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-lg bg-indigo-50 border border-indigo-200 flex items-center justify-center shrink-0">
              <Sparkles className="w-3.5 h-3.5 text-indigo-600" />
            </div>
            <span className="font-semibold text-slate-800">AgenticData Studio</span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-mono border border-slate-200">MIT</span>
          </div>
          <p className="text-slate-500 max-w-sm text-center md:text-left">
            LLM-Guided Multi-Agent Pipeline for automated data profiling, deterministic cleaning, and autonomous research.
          </p>
        </div>

        {/* Quick Links */}
        <div className="flex flex-wrap items-center justify-center gap-6 text-slate-600 font-medium">
          <Link href="/pipeline" className="hover:text-indigo-600 transition-colors">
            Data Pipeline
          </Link>
          <Link href="/research" className="hover:text-indigo-600 transition-colors">
            AI Research Agent
          </Link>
          <Link href="/datasets" className="hover:text-indigo-600 transition-colors">
            Datasets
          </Link>
          <Link href="/settings" className="hover:text-indigo-600 transition-colors">
            Settings
          </Link>
          <Link href="/login" className="hover:text-indigo-600 transition-colors">
            Google Auth
          </Link>
        </div>

        {/* System Meta */}
        <div className="flex items-center gap-4 text-[11px] font-medium text-slate-500">
          <div className="flex items-center gap-1.5">
            <Cpu className="w-4 h-4 text-indigo-600 shrink-0" />
            <span>FastAPI + Next.js</span>
          </div>
          <span className="text-slate-300">•</span>
          <div className="flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>100% Deterministic Execution</span>
          </div>
        </div>

      </div>
    </footer>
  )
}
