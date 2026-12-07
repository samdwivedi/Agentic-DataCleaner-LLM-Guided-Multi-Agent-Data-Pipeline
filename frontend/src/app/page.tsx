'use client'

import React from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'
import { motion } from 'framer-motion'
import {
  Sparkles,
  Database,
  Search,
  CheckCircle2,
  ArrowRight,
  ShieldAlert,
  Zap,
  BarChart3,
  Layers,
  FileSpreadsheet,
  Cpu,
  Lock,
  ChevronRight,
  FolderKanban,
} from 'lucide-react'

export default function HomePage() {
  const router = useRouter()
  const { user, isAuthenticated } = useAuth()

  const launchWithSample = (sampleType: string) => {
    // Store selected sample in sessionStorage so pipeline page picks it up immediately
    if (typeof window !== 'undefined') {
      sessionStorage.setItem('selected_sample_dataset', sampleType)
    }
    router.push('/pipeline')
  }

  return (
    <div className="min-h-screen bg-[#07080c] text-slate-200 selection:bg-indigo-500/30">
      
      {/* Background Gradients */}
      <div className="fixed inset-0 z-0 pointer-events-none overflow-hidden">
        <div className="absolute -top-[15%] left-1/2 -translate-x-1/2 w-[800px] h-[500px] bg-gradient-to-b from-indigo-600/15 via-purple-600/10 to-transparent blur-[140px]" />
        <div className="absolute top-[40%] -left-[10%] w-[500px] h-[500px] bg-indigo-950/20 rounded-full blur-[160px]" />
        <div className="absolute top-[60%] -right-[10%] w-[500px] h-[500px] bg-violet-950/20 rounded-full blur-[160px]" />
      </div>

      <div className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-16 pb-24">
        
        {/* Hero Section */}
        <div className="text-center max-w-3xl mx-auto mb-20">
          <motion.div
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-xs font-mono text-indigo-300 mb-6 backdrop-blur-xl shadow-lg"
          >
            <span className="flex h-2 w-2 rounded-full bg-indigo-400 animate-pulse" />
            <span>Multi-Agent Data Intelligence & Research Engine</span>
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1 }}
            className="text-4xl sm:text-6xl font-bold tracking-tight text-white mb-6 leading-[1.15]"
          >
            Pristine Data.{' '}
            <span className="bg-gradient-to-r from-indigo-400 via-purple-300 to-pink-400 text-transparent bg-clip-text">
              Zero Hallucinations.
            </span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
            className="text-base sm:text-lg text-slate-400 leading-relaxed mb-10 max-w-2xl mx-auto"
          >
            Pairing LLM strategic reasoning with 100% deterministic code execution. Automatically profile datasets, formulate safety-checked cleaning plans, and execute multi-tool research workflows.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.3 }}
            className="flex flex-wrap items-center justify-center gap-4"
          >
            <Link
              href="/pipeline"
              className="flex items-center gap-2 px-6 py-3.5 rounded-2xl bg-gradient-to-r from-indigo-500 to-violet-600 hover:from-indigo-600 hover:to-violet-700 text-white font-medium text-sm shadow-xl shadow-indigo-500/25 transition-all group"
            >
              <Database className="w-4 h-4" />
              <span>Launch Data Pipeline</span>
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </Link>

            <Link
              href="/research"
              className="flex items-center gap-2 px-6 py-3.5 rounded-2xl bg-white/[0.04] hover:bg-white/[0.08] text-white font-medium text-sm border border-white/[0.08] backdrop-blur-xl transition-all"
            >
              <Search className="w-4 h-4 text-indigo-400" />
              <span>AI Research Agent</span>
            </Link>

            {!isAuthenticated && (
              <Link
                href="/login"
                className="flex items-center gap-2 px-5 py-3.5 rounded-2xl bg-white/[0.02] hover:bg-white/[0.05] text-slate-300 hover:text-white font-medium text-xs border border-white/[0.06] transition-all"
              >
                {/* Google Mini Icon */}
                <svg className="w-4 h-4" viewBox="0 0 24 24">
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
                <span>Google Sign In</span>
              </Link>
            )}
          </motion.div>
        </div>

        {/* 1-Click Interactive Sample Dataset Bar */}
        <div className="mb-24 max-w-4xl mx-auto p-5 rounded-3xl bg-[#0f111a]/70 border border-white/[0.08] backdrop-blur-xl shadow-2xl">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center shrink-0">
                <FileSpreadsheet className="w-5 h-5 text-indigo-400" />
              </div>
              <div>
                <h4 className="text-xs font-semibold text-white">Instant Test Datasets</h4>
                <p className="text-[11px] text-slate-400">Test the entire pipeline in 1 click without uploading a local file.</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => launchWithSample('ecommerce')}
                className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-xs text-slate-300 hover:text-white font-medium transition-all"
              >
                🛒 E-Commerce Customers
              </button>
              <button
                onClick={() => launchWithSample('healthcare')}
                className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-xs text-slate-300 hover:text-white font-medium transition-all"
              >
                🏥 Clinical Records
              </button>
              <button
                onClick={() => launchWithSample('finance')}
                className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-xs text-slate-300 hover:text-white font-medium transition-all"
              >
                💳 Financial Ledger
              </button>
            </div>
          </div>
        </div>

        {/* Feature Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-24">
          
          {/* Card 1: Pipeline */}
          <div className="p-8 rounded-3xl bg-[#0d0e15]/70 border border-white/[0.07] hover:border-indigo-500/30 transition-all duration-300 group flex flex-col justify-between">
            <div>
              <div className="w-12 h-12 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center mb-6 text-indigo-400 group-hover:scale-105 transition-transform">
                <Database className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-semibold text-white mb-2">Automated Data Cleaner</h3>
              <p className="text-xs text-slate-400 leading-relaxed mb-6">
                Fast statistical profiling, missingness heatmaps, and anomaly detection with an LLM strategy formulation and deterministic pandas execution.
              </p>
            </div>
            <Link
              href="/pipeline"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-400 group-hover:text-indigo-300"
            >
              <span>Explore Pipeline</span>
              <ChevronRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
            </Link>
          </div>

          {/* Card 2: Research Agent */}
          <div className="p-8 rounded-3xl bg-[#0d0e15]/70 border border-white/[0.07] hover:border-purple-500/30 transition-all duration-300 group flex flex-col justify-between">
            <div>
              <div className="w-12 h-12 rounded-2xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center mb-6 text-purple-400 group-hover:scale-105 transition-transform">
                <Search className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-semibold text-white mb-2">AI Research Agent</h3>
              <p className="text-xs text-slate-400 leading-relaxed mb-6">
                Multi-tool investigative agent equipped with web search, live web scraping, database querying, code execution, and confidence scoring.
              </p>
            </div>
            <Link
              href="/research"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-purple-400 group-hover:text-purple-300"
            >
              <span>Ask Agent</span>
              <ChevronRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
            </Link>
          </div>

          {/* Card 3: Datasets & Audit */}
          <div className="p-8 rounded-3xl bg-[#0d0e15]/70 border border-white/[0.07] hover:border-emerald-500/30 transition-all duration-300 group flex flex-col justify-between">
            <div>
              <div className="w-12 h-12 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center mb-6 text-emerald-400 group-hover:scale-105 transition-transform">
                <FolderKanban className="w-6 h-6" />
              </div>
              <h3 className="text-lg font-semibold text-white mb-2">Dataset Catalog & Audit</h3>
              <p className="text-xs text-slate-400 leading-relaxed mb-6">
                Complete traceability with before/after comparisons, health radar charts, audit logs, and instant downloads in CSV, JSON, or Parquet.
              </p>
            </div>
            <Link
              href="/datasets"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-400 group-hover:text-emerald-300"
            >
              <span>View Datasets</span>
              <ChevronRight className="w-3.5 h-3.5 group-hover:translate-x-1 transition-transform" />
            </Link>
          </div>

        </div>

        {/* Architecture & Flow Diagram */}
        <div className="p-10 rounded-3xl bg-[#0c0d13]/80 border border-white/[0.08] backdrop-blur-xl">
          <div className="text-center mb-10">
            <h3 className="text-xl font-bold text-white mb-2">Deterministic Multi-Agent Architecture</h3>
            <p className="text-xs text-slate-400 max-w-lg mx-auto">
              How our system ensures complete safety, zero hallucination, and verifiable data transformation.
            </p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            {[
              { step: '01', title: 'Data Upload', desc: 'CSV, Parquet, JSON streaming parser with schema inference' },
              { step: '02', title: 'Statistical Profiler', desc: 'Missingness, z-score anomalies, data health radar' },
              { step: '03', title: 'LLM Strategist', desc: 'Structured action reasoning via GPT-4o / Claude 3.5' },
              { step: '04', title: 'Safety Validation', desc: 'Threshold checks against max row loss and data shifts' },
              { step: '05', title: 'Deterministic Run', desc: 'Pure code execution in isolated Python/Pandas sandbox' },
            ].map((item, idx) => (
              <div key={idx} className="p-4 rounded-2xl bg-white/[0.02] border border-white/[0.05] relative">
                <span className="text-[10px] font-mono font-bold text-indigo-400 block mb-2">{item.step}</span>
                <h4 className="text-xs font-semibold text-white mb-1">{item.title}</h4>
                <p className="text-[11px] text-slate-400 leading-tight">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>

      </div>
    </div>
  )
}
