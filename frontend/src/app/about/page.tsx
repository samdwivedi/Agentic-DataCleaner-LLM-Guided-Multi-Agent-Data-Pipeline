import React from 'react'
import Link from 'next/link'
import { Layers, Mail, MessageSquare, ArrowUpRight, AlertCircle } from 'lucide-react'

const GITHUB_REPO_URL =
  'https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline'

export default function AboutPage() {
  return (
    <div className="bg-slate-50 py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-4xl mx-auto space-y-10">
        <header className="space-y-3 border-b border-slate-200 pb-8">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-700 border border-violet-200 text-xs font-semibold">
            <Layers className="w-3.5 h-3.5" />
            <span>About the Platform</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-bold text-slate-900 tracking-tight">
            About AgenticData
          </h1>
          <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
            An intelligent data quality and research platform combining AI-powered reasoning, deterministic data processing, and transparent analytics.
          </p>
        </header>

        <section className="bg-white border border-slate-200 rounded-xl p-6 sm:p-8 space-y-4 shadow-2xs">
          <h2 className="text-lg font-bold text-slate-900">Architecture Philosophy</h2>
          <p className="text-sm text-slate-600 leading-relaxed">
            Understand your data. Improve its quality. Trust every transformation. AgenticData separates probabilistic AI planning from deterministic code execution so statistical profiling, policy checks, Pandas transforms, and before/after quality scoring remain reproducible and auditable.
          </p>
          <div className="flex flex-wrap gap-3 pt-1">
            <Link
              href="/docs"
              className="px-4 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold transition-colors"
            >
              Read Documentation
            </Link>
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition-colors"
            >
              <span>GitHub Repository</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </a>
          </div>
        </section>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <section id="contact" className="scroll-mt-20 bg-white border border-slate-200 rounded-xl p-6 space-y-3 shadow-2xs">
            <div className="flex items-center gap-2">
              <Mail className="w-4 h-4 text-violet-700" />
              <h2 className="text-base font-bold text-slate-900">Contact</h2>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              For source inquiries, maintainer discussions, or deployment questions, use the verified project repository on GitHub.
            </p>
            <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 flex items-start gap-2 text-[11px] text-amber-900">
              <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
              <span>
                Owner configuration required: add a verified commercial support email or organization address here before public SaaS launch.
              </span>
            </div>
          </section>

          <section id="feedback" className="scroll-mt-20 bg-white border border-slate-200 rounded-xl p-6 space-y-3 shadow-2xs">
            <div className="flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-violet-700" />
              <h2 className="text-base font-bold text-slate-900">Feedback &amp; Issue Tracking</h2>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              Report bugs, request dataset connectors, or submit feature feedback directly via GitHub Issues.
            </p>
            <a
              href={`${GITHUB_REPO_URL}/issues`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-violet-700 hover:underline"
            >
              <span>Open GitHub Issues</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </a>
          </section>
        </div>
      </div>
    </div>
  )
}

