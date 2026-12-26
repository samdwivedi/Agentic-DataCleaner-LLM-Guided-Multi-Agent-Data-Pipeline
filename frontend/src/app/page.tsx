'use client'

import React from 'react'
import Link from 'next/link'
import { useAuth } from '@/lib/auth-context'
import { BrandLogo, AppIcon } from '@/components/branding'
import { DomainIconName } from '@/design-system/icon-map'
import {
  ArrowRight,
  FileSpreadsheet,
  Lock,
  CheckCircle2,
  GitBranch,
  Layers,
  Eye,
  FileCheck2,
  ShieldCheck,
} from 'lucide-react'

const WORKFLOW_STEPS: Array<{
  step: string
  title: string
  desc: string
  iconKey: DomainIconName
}> = [
  {
    step: '01',
    title: 'Multi-Format Ingestion',
    desc: 'Upload CSV, Excel (.xlsx/.xls), or JSON with size, encoding, sheet, and schema checks.',
    iconKey: 'ingestion',
  },
  {
    step: '02',
    title: 'Statistical Intelligence',
    desc: 'Deterministic profiling extracts null patterns, duplicates, distributions, and IQR/Z-score outliers.',
    iconKey: 'profiling',
  },
  {
    step: '03',
    title: 'Explainable LLM Strategy',
    desc: 'LLM reviews only metadata reports to propose structured, allowlisted cleaning actions.',
    iconKey: 'ai_cleaning',
  },
  {
    step: '04',
    title: 'Policy & Human Gate',
    desc: 'StrategyValidator checks row-drop thresholds and schema safety before you approve.',
    iconKey: 'validation',
  },
  {
    step: '05',
    title: 'Deterministic Audit',
    desc: 'Pure Pandas execution on a working copy with before/after scoring, rollback, and exports.',
    iconKey: 'audit_trail',
  },
]

const FORMATS = [
  { ext: 'CSV', detail: 'UTF-8 validated streaming parser' },
  { ext: 'XLSX', detail: 'Multi-sheet Excel workbooks' },
  { ext: 'XLS', detail: 'Legacy spreadsheet ingestion' },
  { ext: 'JSON', detail: 'Records, NDJSON & columnar' },
]

export default function LandingPage() {
  const { isAuthenticated, isAdmin } = useAuth()

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Hero */}
      <section className="border-b border-slate-200 bg-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 lg:py-20">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
            <div className="lg:col-span-7 space-y-6">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-violet-50 border border-violet-200 text-xs font-semibold text-violet-800">
                <ShieldCheck className="w-3.5 h-3.5 text-violet-700" />
                <span>Deterministic Execution + Explainable AI Reasoning</span>
              </div>

              <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-slate-900 leading-[1.12]">
                Understand Your Data.{' '}
                <span className="text-violet-700">Fix It With Intelligence.</span>
              </h1>

              <p className="text-base sm:text-lg text-slate-600 leading-relaxed max-w-2xl">
                An autonomous data quality platform combining AI-powered diagnostics, explainable cleaning recommendations and deterministic execution to deliver reliable, audit-ready datasets.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                {isAuthenticated ? (
                  <>
                    <Link
                      href={isAdmin ? '/admin/dashboard' : '/dashboard'}
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-sm font-semibold shadow-xs transition-colors"
                    >
                      <span>{isAdmin ? 'Open Admin Dashboard' : 'Open Dashboard'}</span>
                      <ArrowRight className="w-4 h-4" />
                    </Link>
                    <Link
                      href="/pipeline"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 text-sm font-semibold transition-colors"
                    >
                      <Eye className="w-4 h-4 text-violet-700" />
                      <span>Start Cleaning Data</span>
                    </Link>
                  </>
                ) : (
                  <>
                    <Link
                      href="/login"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-sm font-semibold shadow-xs transition-colors"
                    >
                      <span>Sign In to Workspace</span>
                      <ArrowRight className="w-4 h-4" />
                    </Link>
                    <Link
                      href="/register"
                      className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 text-sm font-semibold transition-colors"
                    >
                      <span>Create Account</span>
                    </Link>
                    <Link
                      href="/admin/login"
                      className="inline-flex items-center gap-1.5 px-4 py-3 rounded-lg text-sm font-semibold text-slate-600 hover:text-slate-900"
                    >
                      <ShieldCheck className="w-4 h-4 text-amber-600" />
                      <span>Admin Portal</span>
                    </Link>
                  </>
                )}
              </div>

              {/* Supported Formats */}
              <div className="pt-4 border-t border-slate-100">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2.5">
                  Supported Ingestion & Export Formats
                </p>
                <div className="flex flex-wrap gap-2">
                  {FORMATS.map((f) => (
                    <div
                      key={f.ext}
                      className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-xs"
                    >
                      <FileSpreadsheet className="w-3.5 h-3.5 text-violet-700" />
                      <span className="font-mono font-semibold text-slate-900">{f.ext}</span>
                      <span className="text-slate-500 hidden sm:inline">· {f.detail}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Interactive Preview Card (Explicitly labeled illustrative example) */}
            <div className="lg:col-span-5">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 shadow-sm">
                <div className="flex items-center gap-2 pb-3 mb-3 border-b border-slate-200 justify-between">
                  <div className="flex items-center gap-2">
                    <BrandLogo size="xs" showText={false} />
                    <span className="text-xs font-semibold text-slate-800">
                      Sample Audit Preview (Synthetic Example)
                    </span>
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                    Policy Verified
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-3 mb-3">
                  <div className="bg-white border border-slate-200 rounded-lg p-3">
                    <p className="text-[10px] font-semibold uppercase text-slate-400">Before Cleaning</p>
                    <p className="text-xl font-bold text-amber-600 mt-0.5">61.4 / 100</p>
                    <p className="text-[11px] text-slate-500 mt-1">7.8% nulls · 412 dupes</p>
                  </div>
                  <div className="bg-white border border-emerald-200 rounded-lg p-3">
                    <p className="text-[10px] font-semibold uppercase text-slate-400">After Deterministic Run</p>
                    <p className="text-xl font-bold text-emerald-700 mt-0.5">96.2 / 100</p>
                    <p className="text-[11px] text-slate-500 mt-1">0.0% nulls · 0 dupes</p>
                  </div>
                </div>

                <div className="bg-white border border-slate-200 rounded-lg p-3 space-y-2">
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Allowlisted Strategy Queue
                  </p>
                  {[
                    { col: 'customer_id', op: 'remove_duplicates', status: 'Approved' },
                    { col: 'age', op: 'cap_outliers', status: 'IQR Bounds' },
                    { col: 'age', op: 'median_imputation', status: 'Skew-Safe' },
                  ].map((item, i) => (
                    <div key={i} className="flex items-center justify-between text-xs py-1 border-b last:border-0 border-slate-100">
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span className="font-mono text-slate-800">{item.col}</span>
                        <span className="text-slate-400">→</span>
                        <span className="font-mono text-violet-700">{item.op}</span>
                      </div>
                      <span className="text-[10px] font-medium text-slate-500">{item.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Five-Step Workflow */}
      <section id="workflow" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14">
        <div className="mb-8">
          <p className="text-xs font-semibold uppercase tracking-wider text-violet-700 mb-1">Workflow</p>
          <h2 className="text-2xl font-bold text-slate-900">Five-Stage Governed Cleaning Pipeline</h2>
          <p className="text-sm text-slate-500 mt-1">
            Every recommendation is backed by statistical evidence, checked against safety limits, and executed deterministically.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          {WORKFLOW_STEPS.map((s) => (
            <div key={s.step} className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs hover:border-violet-200 transition-colors">
              <div className="flex items-center justify-between mb-3">
                <div className="w-9 h-9 rounded-lg bg-violet-50 border border-violet-100 text-violet-700 flex items-center justify-center">
                  <AppIcon name={s.iconKey} size="md" />
                </div>
                <span className="font-mono text-xs font-bold text-slate-400">{s.step}</span>
              </div>
              <h3 className="text-sm font-semibold text-slate-900 mb-1.5">{s.title}</h3>
              <p className="text-xs text-slate-600 leading-relaxed">{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Differentiators & Security */}
      <section id="differentiators" className="border-t border-slate-200 bg-white py-14">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <div id="security" className="p-6 rounded-xl border border-slate-200 bg-slate-50/70">
              <div className="flex items-center gap-2.5 mb-4">
                <div className="w-8 h-8 rounded-lg bg-violet-100 text-violet-700 flex items-center justify-center">
                  <Layers className="w-4 h-4" />
                </div>
                <h3 className="text-base font-bold text-slate-900">Core Product Differentiators</h3>
              </div>
              <ul className="space-y-3 text-xs text-slate-600 leading-relaxed">
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-violet-700 shrink-0 mt-0.5" />
                  <span><strong>Explainable Recommendations:</strong> Every proposed operation displays detected issue, statistical evidence, affected row count, and risk notes.</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-violet-700 shrink-0 mt-0.5" />
                  <span><strong>Dry-Run Impact Simulation:</strong> Preview exact row losses and schema diffs before approving execution.</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 text-violet-700 shrink-0 mt-0.5" />
                  <span><strong>Rollback-Safe Persistence:</strong> Original uploaded files remain immutable; execution can be rolled back to pre-cleaning state.</span>
                </li>
              </ul>
            </div>

            <div id="security" className="p-6 rounded-xl border border-slate-200 bg-slate-50/70">
              <div className="flex items-center gap-2.5 mb-4">
                <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-700 flex items-center justify-center">
                  <Lock className="w-4 h-4" />
                </div>
                <h3 className="text-base font-bold text-slate-900">Security & Data Privacy Safeguards</h3>
              </div>
              <ul className="space-y-3 text-xs text-slate-600 leading-relaxed">
                <li className="flex items-start gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <span><strong>No Arbitrary Code Execution:</strong> Zero <code className="font-mono">eval()</code> or LLM-generated Python/SQL. Only static allowlisted Pandas operations execute.</span>
                </li>
                <li className="flex items-start gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <span><strong>Metadata-Only LLM Prompts:</strong> Statistical summaries—not raw dataset rows—are passed to the Strategist model.</span>
                </li>
                <li className="flex items-start gap-2">
                  <GitBranch className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <span><strong>Audit-Ready Traceability:</strong> Download per-action execution logs and 5-dimension quality reports in JSON or CSV.</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
