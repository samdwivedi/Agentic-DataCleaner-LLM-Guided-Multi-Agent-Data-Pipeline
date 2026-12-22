import React from 'react'
import { Shield, AlertTriangle, Cookie } from 'lucide-react'

export default function PrivacyPolicyPage() {
  return (
    <div className="bg-slate-50 py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto space-y-8">
        <header className="space-y-3 border-b border-slate-200 pb-6">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-700 border border-violet-200 text-xs font-semibold">
            <Shield className="w-3.5 h-3.5" />
            <span>Legal &amp; Data Governance</span>
          </div>
          <h1 className="text-3xl font-bold text-slate-900 tracking-tight">Privacy Policy</h1>
          <p className="text-xs text-slate-500">Initial Product Policy Draft — AgenticData</p>
        </header>

        <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 flex items-start gap-3 text-xs text-amber-900">
          <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
          <span>
            <strong>Owner &amp; Legal Review Notice:</strong> This page is an initial template aligned with the application&apos;s technical behavior. Have your legal counsel insert your legal entity name, jurisdiction, data controller contact details, and retention schedule before commercial publication.
          </span>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-6 sm:p-8 space-y-6 text-sm text-slate-600 leading-relaxed shadow-2xs">
          <section className="space-y-2">
            <h2 className="text-base font-bold text-slate-900">1. Account &amp; Authentication Information</h2>
            <p>
              When you register, AgenticData stores your name, email address, Argon2id password hash (when using email authentication), account role, and security audit metadata such as sign-in timestamps and IP addresses.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-slate-900">2. Uploaded Datasets &amp; LLM Prompts</h2>
            <p>
              Uploaded datasets are scoped strictly to the owning user session. Statistical profiling runs locally in Python, and only metadata summaries (column names, inferred types, missing counts, and outlier bounds) are provided to the configured LLM Strategist rather than raw rows.
            </p>
          </section>

          <section id="cookies" className="scroll-mt-20 space-y-2 pt-2 border-t border-slate-100">
            <div className="flex items-center gap-2">
              <Cookie className="w-4 h-4 text-violet-700" />
              <h2 className="text-base font-bold text-slate-900">3. Cookie Policy</h2>
            </div>
            <p>
              AgenticData uses strictly necessary security cookies (<code className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">agentic_session</code> HttpOnly authentication token and <code className="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">agentic_csrf</code> CSRF protection token). Advertising or third-party tracking cookies are not used.
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}

