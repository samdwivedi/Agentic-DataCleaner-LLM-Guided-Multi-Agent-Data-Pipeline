'use client'

import React from 'react'
import Link from 'next/link'
import { Sparkles, ShieldCheck, Cpu } from 'lucide-react'
import { useAuth } from '@/lib/auth-context'

export function Footer() {
  const { isAuthenticated, isAdmin } = useAuth()

  return (
    <footer className="border-t border-slate-200 bg-white py-10 px-4 sm:px-6 lg:px-8 mt-auto text-xs text-slate-500">
      <div className="max-w-7xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-8 items-start">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-md bg-violet-50 border border-violet-200 flex items-center justify-center shrink-0">
              <Sparkles className="w-3.5 h-3.5 text-violet-700" />
            </div>
            <span className="font-bold text-slate-900">AgenticData</span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-mono border border-slate-200">
              v2.0
            </span>
          </div>
          <p className="text-slate-500 max-w-xs leading-relaxed">
            Autonomous data quality platform combining statistical diagnostics, LLM-assisted planning, and deterministic execution.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-4 text-xs">
          <div className="space-y-2">
            <p className="font-semibold text-slate-800 uppercase tracking-wider text-[10px]">
              {isAuthenticated ? 'Workspace' : 'Authentication'}
            </p>
            <div className="flex flex-col gap-1.5 text-slate-600">
              {isAuthenticated ? (
                <>
                  <Link href="/dashboard" className="hover:text-violet-700">Dashboard</Link>
                  <Link href="/pipeline" className="hover:text-violet-700">Cleaning Pipeline</Link>
                  <Link href="/research" className="hover:text-violet-700">Research Assistant</Link>
                </>
              ) : (
                <>
                  <Link href="/login" className="hover:text-violet-700">User Sign In</Link>
                  <Link href="/register" className="hover:text-violet-700">Create Account</Link>
                  <Link href="/admin/login" className="hover:text-violet-700">Admin Portal</Link>
                </>
              )}
            </div>
          </div>
          <div className="space-y-2">
            <p className="font-semibold text-slate-800 uppercase tracking-wider text-[10px]">Security</p>
            <div className="flex flex-col gap-1.5 text-slate-600">
              {isAuthenticated ? (
                <>
                  <Link href="/settings" className="hover:text-violet-700">Safety &amp; Privacy</Link>
                  {isAdmin && <Link href="/admin/dashboard" className="hover:text-violet-700">Admin Console</Link>}
                </>
              ) : (
                <>
                  <Link href="/forgot-password" className="hover:text-violet-700">Password Recovery</Link>
                  <Link href="/verify-email" className="hover:text-violet-700">Verify Email</Link>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-col md:items-end gap-2 text-[11px] font-medium text-slate-500">
          <div className="flex items-center gap-1.5">
            <Cpu className="w-4 h-4 text-violet-700 shrink-0" />
            <span>FastAPI · Celery · Next.js 16</span>
          </div>
          <div className="flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>Role-Based Access &amp; Deterministic Execution</span>
          </div>
        </div>
      </div>
    </footer>
  )
}
