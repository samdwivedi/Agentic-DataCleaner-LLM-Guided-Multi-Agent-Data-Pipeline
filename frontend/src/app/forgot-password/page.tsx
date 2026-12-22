'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import { Mail, ArrowRight, KeyRound } from 'lucide-react'
import { requestPasswordReset } from '@/lib/api'
import { NoticeBanner } from '@/components/ui/Primitives'
import { BrandLogo } from '@/components/BrandLogo'

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submittedMsg, setSubmittedMsg] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    if (!email.trim()) return

    setSubmitting(true)
    try {
      const res = await requestPasswordReset(email.trim())
      setSubmittedMsg(res.message)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Unable to submit password reset request.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-10 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xs p-7 space-y-5">
        <div className="text-center space-y-2.5">
          <div className="flex justify-center">
            <BrandLogo size="sm" />
          </div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-800 border border-violet-200 text-[11px] font-semibold">
            <KeyRound className="w-3 h-3" />
            <span>Password Recovery</span>
          </div>
          <h1 className="text-xl font-bold text-slate-900">Forgot your password?</h1>
          <p className="text-xs text-slate-500">
            Enter your account email and we&apos;ll send a single-use reset link valid for 30 minutes.
          </p>
        </div>

        {errorMsg && <NoticeBanner variant="danger" title="Request Failed" message={errorMsg} />}

        {submittedMsg ? (
          <div className="space-y-4">
            <NoticeBanner variant="success" title="Reset Requested" message={submittedMsg} />
            <Link
              href="/login"
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
            >
              <span>Return to Sign In</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">Account Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                  className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-violet-600"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:opacity-60 text-white text-xs font-semibold"
            >
              <span>{submitting ? 'Sending Reset Link...' : 'Send Reset Link'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        )}

        <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <Link href="/login" className="hover:text-slate-900 font-semibold">
            ← User Sign In
          </Link>
          <Link href="/admin/login" className="hover:text-slate-900 font-semibold">
            Admin Portal →
          </Link>
        </div>
      </div>
    </div>
  )
}

