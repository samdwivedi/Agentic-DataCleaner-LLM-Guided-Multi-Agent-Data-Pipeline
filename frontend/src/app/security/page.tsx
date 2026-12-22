import React from 'react'
import { ShieldCheck, Lock, KeyRound, Bug, ArrowUpRight, AlertCircle } from 'lucide-react'

const GITHUB_REPO_URL =
  'https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline'

const CONTROLS = [
  {
    title: 'Allowlisted Deterministic Execution',
    desc: 'AgenticData never runs eval(), exec(), or LLM-generated Python/SQL. Only parameterized Pandas operations in ActionRegistry are permitted.',
  },
  {
    title: 'Metadata-Only LLM Prompts',
    desc: 'The LLM Strategist receives schema metadata, missingness metrics, and anomaly summaries rather than raw uploaded dataset records.',
  },
  {
    title: 'Authentication & Session Security',
    desc: 'Passwords are hashed with Argon2id. Sessions use HttpOnly, SameSite cookies, CSRF token headers, SlowAPI rate limiting, and brute-force lockout.',
  },
  {
    title: 'Server-Side RBAC & Audit Logging',
    desc: 'User and Admin roles are enforced server-side on every protected endpoint, with immutable original uploads and per-action audit records.',
  },
]

export default function SecurityPage() {
  return (
    <div className="bg-slate-50 py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto space-y-10">
        <header className="space-y-3 border-b border-slate-200 pb-8">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-semibold">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Platform Security</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-bold text-slate-900 tracking-tight">
            Security Architecture &amp; Controls
          </h1>
          <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
            Overview of the implemented architectural safeguards protecting uploaded datasets, cleaning workflows, and user sessions.
          </p>
        </header>

        <section className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {CONTROLS.map((c) => (
            <div key={c.title} className="bg-white border border-slate-200 rounded-xl p-6 space-y-2 shadow-2xs">
              <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
                <Lock className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{c.title}</span>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">{c.desc}</p>
            </div>
          ))}
        </section>

        <section id="disclosure" className="scroll-mt-20 bg-white border border-slate-200 rounded-xl p-6 sm:p-8 space-y-4 shadow-2xs">
          <div className="flex items-center gap-2">
            <Bug className="w-5 h-5 text-violet-700" />
            <h2 className="text-lg font-bold text-slate-900">Responsible Disclosure</h2>
          </div>
          <p className="text-sm text-slate-600 leading-relaxed">
            If you discover a vulnerability in this codebase or deployment configuration, please avoid testing against third-party data and report reproducible details responsibly.
          </p>
          <div className="rounded-lg bg-amber-50 border border-amber-200 p-3.5 flex items-start gap-2.5 text-xs text-amber-900">
            <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
            <span>
              Owner review required: configure a private security contact address (e.g., PGP-enabled security inbox) before public production release rather than routing sensitive disclosures to public issues.
            </span>
          </div>
          <div className="pt-1 flex items-center gap-4 text-xs">
            <a
              href={`${GITHUB_REPO_URL}/security`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-semibold text-violet-700 hover:underline"
            >
              <KeyRound className="w-3.5 h-3.5" />
              <span>GitHub Security Tab</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </a>
          </div>
        </section>
      </div>
    </div>
  )
}

