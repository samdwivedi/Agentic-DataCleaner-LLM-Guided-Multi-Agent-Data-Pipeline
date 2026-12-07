'use client'

import React from 'react'
import Link from 'next/link'
import { Sparkles, Shield, Cpu } from 'lucide-react'

export function Footer() {
  return (
    <footer className="border-t border-white/[0.06] bg-[#07080c] py-12 px-4 sm:px-6 lg:px-8 mt-auto text-xs text-slate-500">
      <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-6">
        
        {/* Brand & Mission */}
        <div className="flex flex-col items-center md:items-start gap-2">
          <div className="flex items-center gap-2">
            <div className="w-5 h-5 rounded-md bg-indigo-600/30 border border-indigo-500/40 flex items-center justify-center">
              <Sparkles className="w-3 h-3 text-indigo-400" />
            </div>
            <span className="font-semibold text-slate-300">AgenticData Studio</span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-white/[0.05] text-slate-400 font-mono">MIT</span>
          </div>
          <p className="text-slate-500 max-w-sm text-center md:text-left">
            LLM-Guided Multi-Agent Pipeline for automated data profiling, deterministic cleaning, and autonomous scientific research.
          </p>
        </div>

        {/* Quick Links */}
        <div className="flex flex-wrap items-center justify-center gap-6 text-slate-400">
          <Link href="/pipeline" className="hover:text-slate-200 transition-colors">
            Data Pipeline
          </Link>
          <Link href="/research" className="hover:text-slate-200 transition-colors">
            AI Research Agent
          </Link>
          <Link href="/datasets" className="hover:text-slate-200 transition-colors">
            Datasets
          </Link>
          <Link href="/settings" className="hover:text-slate-200 transition-colors">
            Settings
          </Link>
          <Link href="/login" className="hover:text-slate-200 transition-colors">
            Google Auth
          </Link>
        </div>

        {/* System Meta */}
        <div className="flex items-center gap-4 text-[11px] font-mono text-slate-500">
          <div className="flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5 text-indigo-400" />
            <span>FastAPI + Next.js</span>
          </div>
          <span className="text-slate-700">•</span>
          <div className="flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
            <span>100% Deterministic Execution</span>
          </div>
        </div>

      </div>
    </footer>
  )
}
