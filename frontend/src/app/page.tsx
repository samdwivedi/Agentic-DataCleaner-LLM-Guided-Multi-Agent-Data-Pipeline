'use client'

import React from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'
import { motion } from 'framer-motion'
import {
  Workflow,
  Search,
  ArrowRight,
  FileSpreadsheet,
  ChevronRight,
  FolderKanban,
  ShoppingBag,
  HeartPulse,
  Landmark,
  UploadCloud,
  BarChart3,
  BrainCircuit,
  ShieldCheck,
  Terminal,
} from 'lucide-react'

export default function HomePage() {
  const router = useRouter()
  const { isAuthenticated } = useAuth()

  const launchWithSample = (sampleType: string) => {
    if (typeof window !== 'undefined') {
      sessionStorage.setItem('selected_sample_dataset', sampleType)
    }
    router.push('/pipeline')
  }

  const architectureSteps = [
    {
      step: '01',
      title: 'Data Upload',
      desc: 'CSV streaming parser with strict UTF-8 and schema inference',
      icon: UploadCloud,
      color: 'bg-sky-50 text-sky-600 border-sky-100',
    },
    {
      step: '02',
      title: 'Statistical Profiler',
      desc: 'Missingness, z-score anomalies, and data health radar',
      icon: BarChart3,
      color: 'bg-indigo-50 text-indigo-600 border-indigo-100',
    },
    {
      step: '03',
      title: 'LLM Strategist',
      desc: 'Structured declarative action plan via local or cloud LLMs',
      icon: BrainCircuit,
      color: 'bg-violet-50 text-violet-600 border-violet-100',
    },
    {
      step: '04',
      title: 'Safety Validation',
      desc: 'Threshold checks against max row loss and schema shifts',
      icon: ShieldCheck,
      color: 'bg-amber-50 text-amber-600 border-amber-100',
    },
    {
      step: '05',
      title: 'Deterministic Run',
      desc: 'Pure Pandas code execution with before/after quality audit',
      icon: Terminal,
      color: 'bg-emerald-50 text-emerald-600 border-emerald-100',
    },
  ]

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 selection:bg-indigo-100">
      
      {/* Soft Light SaaS Background Wash */}
      <div className="fixed inset-0 z-0 pointer-events-none overflow-hidden">
        <div className="absolute -top-40 left-1/2 -translate-x-1/2 w-[900px] h-[480px] bg-gradient-to-b from-indigo-100/70 via-sky-50/40 to-transparent blur-3xl" />
      </div>

      <div className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-14 pb-24">
        
        {/* Hero Section */}
        <div className="text-center max-w-3xl mx-auto mb-16">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white border border-indigo-200/80 text-xs font-semibold text-indigo-700 mb-6 shadow-xs"
          >
            <span className="flex h-2 w-2 rounded-full bg-indigo-600 animate-pulse" />
            <span>Multi-Agent Data Intelligence & Research Engine</span>
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.08 }}
            className="text-4xl sm:text-6xl font-extrabold tracking-tight text-slate-900 mb-5 leading-[1.12]"
          >
            Pristine Data.{' '}
            <span className="bg-gradient-to-r from-indigo-600 via-violet-600 to-sky-600 text-transparent bg-clip-text">
              Zero Hallucinations.
            </span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.16 }}
            className="text-base sm:text-lg text-slate-600 leading-relaxed mb-9 max-w-2xl mx-auto"
          >
            Pairing LLM strategic reasoning with 100% deterministic code execution. Automatically profile datasets, formulate safety-checked cleaning plans, and execute multi-tool research workflows.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.24 }}
            className="flex flex-wrap items-center justify-center gap-3.5"
          >
            <Link
              href="/pipeline"
              className="flex items-center gap-2 px-6 py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-sm shadow-md shadow-indigo-600/20 transition-all group"
            >
              <Workflow className="w-4 h-4 shrink-0" />
              <span>Launch Data Pipeline</span>
              <ArrowRight className="w-4 h-4 shrink-0 group-hover:translate-x-0.5 transition-transform" />
            </Link>

            <Link
              href="/research"
              className="flex items-center gap-2 px-6 py-3.5 rounded-xl bg-white hover:bg-slate-50 text-slate-800 font-semibold text-sm border border-slate-200 shadow-xs transition-all"
            >
              <Search className="w-4 h-4 text-indigo-600 shrink-0" />
              <span>AI Research Agent</span>
            </Link>

            {!isAuthenticated && (
              <Link
                href="/login"
                className="flex items-center gap-2 px-5 py-3.5 rounded-xl bg-white hover:bg-slate-50 text-slate-700 hover:text-slate-900 font-semibold text-sm border border-slate-200 shadow-xs transition-all"
              >
                <svg width="16" height="16" className="w-4 h-4 shrink-0" viewBox="0 0 24 24">
                  <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
                  <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
                  <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
                  <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
                </svg>
                <span>Google Sign In</span>
              </Link>
            )}
          </motion.div>
        </div>

        {/* 1-Click Interactive Sample Dataset Bar */}
        <div className="mb-16 max-w-4xl mx-auto p-5 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center shrink-0">
                <FileSpreadsheet className="w-5 h-5 text-indigo-600" />
              </div>
              <div>
                <h4 className="text-sm font-semibold text-slate-900">Instant Test Datasets</h4>
                <p className="text-xs text-slate-500">Test the entire pipeline in 1 click without uploading a local file.</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => launchWithSample('ecommerce')}
                className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-50 hover:bg-indigo-50 border border-slate-200 hover:border-indigo-200 text-xs text-slate-700 hover:text-indigo-700 font-semibold transition-all"
              >
                <ShoppingBag className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
                <span>E-Commerce Customers</span>
              </button>
              <button
                onClick={() => launchWithSample('healthcare')}
                className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-50 hover:bg-emerald-50 border border-slate-200 hover:border-emerald-200 text-xs text-slate-700 hover:text-emerald-700 font-semibold transition-all"
              >
                <HeartPulse className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                <span>Clinical Records</span>
              </button>
              <button
                onClick={() => launchWithSample('finance')}
                className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-50 hover:bg-amber-50 border border-slate-200 hover:border-amber-200 text-xs text-slate-700 hover:text-amber-700 font-semibold transition-all"
              >
                <Landmark className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                <span>Financial Ledger</span>
              </button>
            </div>
          </div>
        </div>

        {/* Feature Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-16">
          
          {/* Card 1: Pipeline */}
          <div className="p-7 rounded-2xl bg-white border border-slate-200 hover:border-indigo-300 shadow-xs hover:shadow-md transition-all duration-200 group flex flex-col justify-between">
            <div>
              <div className="w-11 h-11 rounded-xl bg-indigo-50 border border-indigo-100 flex items-center justify-center mb-5 text-indigo-600 group-hover:scale-105 transition-transform">
                <Workflow className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-slate-900 mb-2">Automated Data Cleaner</h3>
              <p className="text-sm text-slate-600 leading-relaxed mb-6">
                Fast statistical profiling, missingness heatmaps, and anomaly detection with an LLM strategy formulation and deterministic pandas execution.
              </p>
            </div>
            <Link
              href="/pipeline"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-700"
            >
              <span>Explore Pipeline</span>
              <ChevronRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>

          {/* Card 2: Research Agent */}
          <div className="p-7 rounded-2xl bg-white border border-slate-200 hover:border-violet-300 shadow-xs hover:shadow-md transition-all duration-200 group flex flex-col justify-between">
            <div>
              <div className="w-11 h-11 rounded-xl bg-violet-50 border border-violet-100 flex items-center justify-center mb-5 text-violet-600 group-hover:scale-105 transition-transform">
                <Search className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-slate-900 mb-2">AI Research Agent</h3>
              <p className="text-sm text-slate-600 leading-relaxed mb-6">
                Multi-tool investigative agent equipped with web search, live web scraping, database querying, code execution, and confidence scoring.
              </p>
            </div>
            <Link
              href="/research"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-violet-600 hover:text-violet-700"
            >
              <span>Ask Agent</span>
              <ChevronRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>

          {/* Card 3: Datasets & Audit */}
          <div className="p-7 rounded-2xl bg-white border border-slate-200 hover:border-emerald-300 shadow-xs hover:shadow-md transition-all duration-200 group flex flex-col justify-between">
            <div>
              <div className="w-11 h-11 rounded-xl bg-emerald-50 border border-emerald-100 flex items-center justify-center mb-5 text-emerald-600 group-hover:scale-105 transition-transform">
                <FolderKanban className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-slate-900 mb-2">Dataset Catalog & Audit</h3>
              <p className="text-sm text-slate-600 leading-relaxed mb-6">
                Complete traceability with before/after comparisons, health radar charts, audit logs, and instant downloads in CSV, Excel, JSON, or Parquet.
              </p>
            </div>
            <Link
              href="/datasets"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600 hover:text-emerald-700"
            >
              <span>View Datasets</span>
              <ChevronRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" />
            </Link>
          </div>

        </div>

        {/* Architecture & Flow Diagram */}
        <div className="p-8 sm:p-10 rounded-2xl bg-white border border-slate-200 shadow-sm">
          <div className="text-center mb-8">
            <h3 className="text-xl font-bold text-slate-900 mb-2">Deterministic Multi-Agent Architecture</h3>
            <p className="text-sm text-slate-500 max-w-lg mx-auto">
              How our system ensures complete safety, zero hallucination, and verifiable data transformation.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {architectureSteps.map((item) => {
              const Icon = item.icon
              return (
                <div key={item.step} className="p-5 rounded-2xl bg-slate-50/70 border border-slate-200/80 hover:border-indigo-200 hover:bg-white transition-all">
                  <div className="flex items-center justify-between mb-3">
                    <div className={`w-9 h-9 rounded-xl border flex items-center justify-center ${item.color}`}>
                      <Icon className="w-4 h-4" />
                    </div>
                    <span className="text-[11px] font-mono font-bold text-slate-400">{item.step}</span>
                  </div>
                  <h4 className="text-sm font-semibold text-slate-900 mb-1">{item.title}</h4>
                  <p className="text-xs text-slate-600 leading-relaxed">{item.desc}</p>
                </div>
              )
            })}
          </div>
        </div>

      </div>
    </div>
  )
}
