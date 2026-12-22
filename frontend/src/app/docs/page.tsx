import React from 'react'
import Link from 'next/link'
import { BookOpen, FileSpreadsheet, ShieldCheck, Terminal, HelpCircle, ArrowRight } from 'lucide-react'

const SUPPORTED_FORMATS = [
  { ext: '.csv', details: 'UTF-8 / Latin-1 encoding auto-detection, header validation, up to 500,000 rows and 200 columns (50 MB max).' },
  { ext: '.xlsx / .xls', details: 'Multi-sheet workbook detection with interactive sheet selection before profiling.' },
  { ext: '.json', details: 'Supports records arrays ([{...}]), newline-delimited JSON (NDJSON), and columnar dictionaries.' },
]

const ALLOWED_ACTIONS = [
  'median_imputation',
  'mean_imputation',
  'mode_imputation',
  'constant_imputation',
  'clamp_outliers',
  'cap_outliers',
  'drop_outliers',
  'remove_duplicates',
  'standardize_categories',
  'convert_datatype',
  'mask_pii',
  'drop_rows',
  'drop_column',
]

const API_GROUPS = [
  {
    prefix: '/api/auth/*',
    endpoints: 'POST /register, POST /login, POST /logout, GET /me, POST /verify-email, POST /resend-verification, POST /forgot-password, POST /reset-password, GET /admin/smtp-status, POST /admin/smtp-test',
  },
  {
    prefix: '/api/pipeline/*',
    endpoints: 'POST /upload, GET /sessions, POST /{id}/analyze, POST /{id}/strategy, POST /{id}/preview-strategy, POST /{id}/validate-strategy, POST /{id}/execute, POST /{id}/rollback, GET /{id}/audit-report, GET /{id}/download',
  },
  {
    prefix: '/api/research/*',
    endpoints: 'POST /query, GET /sessions, GET /sessions/{chat_id}, GET /sessions/{chat_id}/export',
  },
  {
    prefix: '/api/settings/*',
    endpoints: 'GET /settings, PUT /settings (Admin), POST /settings/reset (Admin), POST /settings/test-connection (Admin)',
  },
]

const FAQS = [
  {
    q: 'Does AgenticData send raw dataset rows to the LLM?',
    a: 'No. Profiling, schema validation, and anomaly detection run deterministically first. Only statistical summaries, column metadata, and safety bounds are passed to the LLM Strategist.',
  },
  {
    q: 'Can the LLM run arbitrary Python or SQL against my files?',
    a: 'No. Every recommendation must select an operation from the static ActionRegistry enum and pass Pydantic + StrategyValidator checks before deterministic Pandas execution.',
  },
  {
    q: 'Are original uploaded datasets overwritten during cleaning?',
    a: 'Never. Original uploads are stored immutably as canonical baselines, cleaned outputs are persisted separately, and sessions support rollback to pre-execution state.',
  },
]

export default function DocumentationPage() {
  return (
    <div className="bg-slate-50 py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-5xl mx-auto space-y-12">
        <header className="space-y-3 border-b border-slate-200 pb-8">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-700 border border-violet-200 text-xs font-semibold">
            <BookOpen className="w-3.5 h-3.5" />
            <span>Platform Documentation</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-bold text-slate-900 tracking-tight">
            AgenticData Documentation
          </h1>
          <p className="text-sm sm:text-base text-slate-600 max-w-2xl leading-relaxed">
            Technical reference for dataset ingestion, deterministic statistical profiling, human-approved LLM cleaning strategies, and verified API endpoints.
          </p>
        </header>

        <section id="getting-started" className="scroll-mt-20 space-y-4 bg-white border border-slate-200 rounded-xl p-6 sm:p-8 shadow-2xs">
          <h2 className="text-xl font-bold text-slate-900">1. Getting Started</h2>
          <p className="text-sm text-slate-600 leading-relaxed">
            All workspace features require an authenticated, email-verified account. Google Sign-In is temporarily unavailable. Email and password authentication are currently supported. Once signed in, follow the five-stage pipeline:
          </p>
          <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
            {[
              ['01. Upload', 'Ingest CSV, Excel, or JSON up to 50 MB without altering the original upload.'],
              ['02. Profile', 'Compute missingness, distributions, duplicates, PII indicators, and IQR/Z-score anomalies.'],
              ['03. Strategize', 'Generate structured cleaning recommendations from statistical metadata.'],
              ['04. Approve', 'Inspect affected rows, run dry-run impact simulation, and approve eligible actions.'],
              ['05. Verify', 'Run deterministic Pandas transforms, inspect 5-dimension deltas, or rollback.'],
            ].map(([title, body]) => (
              <li key={title} className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                <p className="font-semibold text-slate-900">{title}</p>
                <p className="text-slate-600 leading-relaxed">{body}</p>
              </li>
            ))}
          </ol>
          <div className="pt-2">
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-violet-700 hover:text-violet-800"
            >
              <span>Sign in to launch the Cleaning Pipeline</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </section>

        <section id="formats" className="scroll-mt-20 space-y-4 bg-white border border-slate-200 rounded-xl p-6 sm:p-8 shadow-2xs">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="w-5 h-5 text-violet-700" />
            <h2 className="text-xl font-bold text-slate-900">2. Supported File Formats</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {SUPPORTED_FORMATS.map((f) => (
              <div key={f.ext} className="p-4 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1.5">
                <p className="font-mono text-sm font-bold text-violet-700">{f.ext}</p>
                <p className="text-xs text-slate-600 leading-relaxed">{f.details}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="cleaning-guide" className="scroll-mt-20 space-y-4 bg-white border border-slate-200 rounded-xl p-6 sm:p-8 shadow-2xs">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-600" />
            <h2 className="text-xl font-bold text-slate-900">3. Data Cleaning Guide &amp; Allowlisted Actions</h2>
          </div>
          <p className="text-sm text-slate-600 leading-relaxed">
            Proposed actions are restricted to static <code className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">ActionRegistry</code> transformations and checked against configurable safety limits (max row drop percentage, max column drops, and dtype compatibility).
          </p>
          <div className="flex flex-wrap gap-2">
            {ALLOWED_ACTIONS.map((action) => (
              <span
                key={action}
                className="font-mono text-[11px] px-2.5 py-1 rounded-md bg-slate-100 text-slate-800 border border-slate-200"
              >
                {action}
              </span>
            ))}
          </div>
        </section>

        <section id="api-reference" className="scroll-mt-20 space-y-4 bg-white border border-slate-200 rounded-xl p-6 sm:p-8 shadow-2xs">
          <div className="flex items-center gap-2">
            <Terminal className="w-5 h-5 text-violet-700" />
            <h2 className="text-xl font-bold text-slate-900">4. API Reference</h2>
          </div>
          <p className="text-sm text-slate-600">
            The Next.js frontend proxies authenticated requests through <code className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">/api/*</code> to the FastAPI backend using HttpOnly session cookies and <code className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">X-CSRF-Token</code> headers.
          </p>
          <div className="space-y-3">
            {API_GROUPS.map((g) => (
              <div key={g.prefix} className="p-4 rounded-lg border border-slate-200 bg-slate-50 space-y-1">
                <p className="font-mono text-xs font-bold text-slate-900">{g.prefix}</p>
                <p className="font-mono text-[11px] text-slate-600 leading-relaxed">{g.endpoints}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="faq" className="scroll-mt-20 space-y-4 bg-white border border-slate-200 rounded-xl p-6 sm:p-8 shadow-2xs">
          <div className="flex items-center gap-2">
            <HelpCircle className="w-5 h-5 text-violet-700" />
            <h2 className="text-xl font-bold text-slate-900">5. Frequently Asked Questions</h2>
          </div>
          <div className="divide-y divide-slate-200">
            {FAQS.map((item) => (
              <div key={item.q} className="py-4 first:pt-0 last:pb-0 space-y-1.5">
                <h3 className="text-sm font-semibold text-slate-900">{item.q}</h3>
                <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{item.a}</p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}

