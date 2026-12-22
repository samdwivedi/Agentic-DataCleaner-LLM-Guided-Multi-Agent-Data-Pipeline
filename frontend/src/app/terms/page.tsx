import React from 'react'
import { FileText, AlertTriangle } from 'lucide-react'

export default function TermsOfServicePage() {
  return (
    <div className="bg-slate-50 py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto space-y-8">
        <header className="space-y-3 border-b border-slate-200 pb-6">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-700 border border-violet-200 text-xs font-semibold">
            <FileText className="w-3.5 h-3.5" />
            <span>Legal &amp; Governance</span>
          </div>
          <h1 className="text-3xl font-bold text-slate-900 tracking-tight">Terms of Service</h1>
          <p className="text-xs text-slate-500">Initial Product Terms Draft — AgenticData</p>
        </header>

        <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 flex items-start gap-3 text-xs text-amber-900">
          <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
          <span>
            <strong>Owner &amp; Legal Review Notice:</strong> This page is an initial operational draft. Have legal counsel review governing law, liability limitations, SLA terms, and commercial billing clauses before public release.
          </span>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-6 sm:p-8 space-y-6 text-sm text-slate-600 leading-relaxed shadow-2xs">
          <section className="space-y-2">
            <h2 className="text-base font-bold text-slate-900">1. Human Review &amp; Approval</h2>
            <p>
              AI-generated cleaning strategies are recommendations based on statistical profiles. Users remain responsible for reviewing dry-run previews, confidence scores, and safety warnings before approving transformations, especially on clinical, financial, or regulated datasets.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-slate-900">2. Acceptable Use &amp; Authorization</h2>
            <p>
              You may only upload datasets you are authorized to process and must not attempt to bypass authentication, CSRF validation, rate limits, or role-based access controls.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-slate-900">3. Deterministic Execution &amp; Exports</h2>
            <p>
              Approved transformations execute deterministically while preserving original uploaded files unchanged. Always validate exported datasets and audit reports against downstream domain requirements.
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}

