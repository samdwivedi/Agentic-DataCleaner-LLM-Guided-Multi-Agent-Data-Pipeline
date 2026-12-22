'use client'

import React from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { ArrowUpRight } from 'lucide-react'
import { BrandLogo } from '@/components/BrandLogo'

const GITHUB_REPO_URL =
  'https://github.com/samdwivedi/Agentic-DataCleaner-LLM-Guided-Multi-Agent-Data-Pipeline'

const COMPACT_SHELL_PREFIXES = [
  '/dashboard',
  '/overview',
  '/datasets',
  '/pipeline',
  '/research',
  '/settings',
  '/audit',
  '/admin',
  '/login',
  '/register',
  '/forgot-password',
  '/reset-password',
  '/verify-email',
]

function isCompactShellRoute(pathname: string | null): boolean {
  if (!pathname) return false
  return COMPACT_SHELL_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  )
}

function GitHubIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
      />
    </svg>
  )
}

const PRODUCT_LINKS = [
  { label: 'Overview', href: '/' },
  { label: 'Data Pipeline', href: '/pipeline' },
  { label: 'Data Profiling', href: '/pipeline' },
  { label: 'AI Research', href: '/research' },
  { label: 'Dataset Management', href: '/datasets' },
  { label: 'Product Architecture', href: '/#workflow' },
]

const RESOURCE_LINKS = [
  { label: 'Documentation', href: '/docs' },
  { label: 'Getting Started', href: '/docs#getting-started' },
  { label: 'Supported File Formats', href: '/docs#formats' },
  { label: 'Data Cleaning Guide', href: '/docs#cleaning-guide' },
  { label: 'API Reference', href: '/docs#api-reference' },
  { label: 'FAQ', href: '/docs#faq' },
]

const LEGAL_SECURITY_LINKS = [
  { label: 'Privacy Policy', href: '/privacy' },
  { label: 'Terms of Service', href: '/terms' },
  { label: 'Cookie Policy', href: '/privacy#cookies' },
  { label: 'Security', href: '/security' },
  { label: 'Responsible Disclosure', href: '/security#disclosure' },
]

export function Footer() {
  const pathname = usePathname()
  const currentYear = new Date().getFullYear()
  const compact = isCompactShellRoute(pathname)

  if (compact) {
    return (
      <footer className="border-t border-slate-200 bg-white mt-auto text-xs text-slate-500">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <div className="flex items-center gap-3 flex-wrap justify-center sm:justify-start">
            <Link href="/" className="inline-flex items-center">
              <BrandLogo size="sm" />
            </Link>
            <span className="text-slate-300 hidden sm:inline">·</span>
            <span suppressHydrationWarning>© {currentYear} AgenticData. All rights reserved.</span>
          </div>

          <div className="flex items-center gap-4 flex-wrap justify-center text-[11px]">
            <Link href="/docs" className="text-slate-600 hover:text-violet-700 transition-colors">
              Documentation
            </Link>
            <Link href="/privacy" className="text-slate-600 hover:text-violet-700 transition-colors">
              Privacy
            </Link>
            <Link href="/terms" className="text-slate-600 hover:text-violet-700 transition-colors">
              Terms
            </Link>
            <Link href="/security" className="text-slate-600 hover:text-violet-700 transition-colors">
              Security
            </Link>
          </div>
        </div>
      </footer>
    )
  }

  return (
    <footer className="border-t border-slate-200 bg-white mt-auto text-xs text-slate-600">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-12 pb-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10">
          {/* COLUMN 1 — BRAND */}
          <div className="lg:col-span-4 space-y-3.5">
            <Link href="/" className="inline-flex items-center focus:outline-none focus-visible:ring-2 focus-visible:ring-violet-600 rounded-md">
              <BrandLogo size="md" />
            </Link>
            <p className="text-xs text-slate-600 leading-relaxed max-w-sm">
              An intelligent data quality and research platform combining AI-powered reasoning, deterministic data processing and transparent analytics.
            </p>
            <p className="text-xs font-medium text-slate-800 max-w-sm">
              Understand your data. Improve its quality. Trust every transformation.
            </p>
            <div className="pt-1 flex items-center gap-2">
              <a
                href={GITHUB_REPO_URL}
                target="_blank"
                rel="noopener noreferrer"
                aria-label="AgenticData GitHub Repository"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-violet-50 hover:border-violet-200 text-slate-700 hover:text-violet-800 transition-colors text-[11px] font-medium"
              >
                <GitHubIcon className="w-3.5 h-3.5" />
                <span>GitHub</span>
              </a>
            </div>
          </div>

          {/* COLUMNS 2–5 */}
          <div className="lg:col-span-8 grid grid-cols-2 sm:grid-cols-4 gap-8">
            {/* COLUMN 2 — PRODUCT */}
            <nav aria-label="Product" className="space-y-3">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-900">
                Product
              </h2>
              <ul className="space-y-2">
                {PRODUCT_LINKS.map((item) => (
                  <li key={item.label}>
                    <Link
                      href={item.href}
                      className="inline-block py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                    >
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>

            {/* COLUMN 3 — RESOURCES */}
            <nav aria-label="Resources" className="space-y-3">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-900">
                Resources
              </h2>
              <ul className="space-y-2">
                {RESOURCE_LINKS.map((item) => (
                  <li key={item.label}>
                    <Link
                      href={item.href}
                      className="inline-block py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                    >
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>

            {/* COLUMN 4 — COMPANY */}
            <nav aria-label="Company" className="space-y-3">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-900">
                Company
              </h2>
              <ul className="space-y-2">
                <li>
                  <Link
                    href="/about"
                    className="inline-block py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                  >
                    About AgenticData
                  </Link>
                </li>
                <li>
                  <Link
                    href="/about#contact"
                    className="inline-block py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                  >
                    Contact
                  </Link>
                </li>
                <li>
                  <Link
                    href="/about#feedback"
                    className="inline-block py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                  >
                    Feedback
                  </Link>
                </li>
                <li>
                  <a
                    href={GITHUB_REPO_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                  >
                    <span>GitHub Repository</span>
                    <ArrowUpRight className="w-3 h-3 text-slate-400" />
                  </a>
                </li>
              </ul>
            </nav>

            {/* COLUMN 5 — LEGAL & SECURITY */}
            <nav aria-label="Legal and Security" className="space-y-3">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-900">
                Legal &amp; Security
              </h2>
              <ul className="space-y-2">
                {LEGAL_SECURITY_LINKS.map((item) => (
                  <li key={item.label}>
                    <Link
                      href={item.href}
                      className="inline-block py-0.5 text-slate-600 hover:text-violet-700 transition-colors focus:outline-none focus-visible:underline"
                    >
                      {item.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          </div>
        </div>

        {/* PHASE 4 — FOOTER BOTTOM BAR */}
        <div className="mt-10 pt-6 border-t border-slate-200/80 flex flex-col md:flex-row items-start md:items-center justify-between gap-3 text-[11px] text-slate-500">
          <span suppressHydrationWarning>© {currentYear} AgenticData. All rights reserved.</span>
          <span className="text-slate-600 font-medium">
            Built with intelligence. Designed for trustworthy data.
          </span>
          <div className="flex items-center gap-4">
            <Link href="/privacy" className="hover:text-violet-700 transition-colors">
              Privacy
            </Link>
            <Link href="/terms" className="hover:text-violet-700 transition-colors">
              Terms
            </Link>
            <Link href="/security" className="hover:text-violet-700 transition-colors">
              Security
            </Link>
          </div>
        </div>
      </div>
    </footer>
  )
}
