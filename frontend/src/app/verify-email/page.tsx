'use client'

import React, { Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { CheckCircle2, Mail, ArrowRight, RefreshCw } from 'lucide-react'
import { resendVerificationEmail, verifyEmailToken } from '@/lib/api'
import { NoticeBanner } from '@/components/ui/Primitives'
import { BrandLogo } from '@/components/BrandLogo'

function VerifyEmailContent() {
  const searchParams = useSearchParams()
  const token = searchParams.get('token')

  const [verifying, setVerifying] = useState(Boolean(token))
  const [verifiedMsg, setVerifiedMsg] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const [resendEmail, setResendEmail] = useState('')
  const [resending, setResending] = useState(false)
  const [resendFeedback, setResendFeedback] = useState<string | null>(null)

  useEffect(() => {
    if (!token) return
    let active = true
    verifyEmailToken(token)
      .then((res) => {
        if (active) setVerifiedMsg(res.message)
      })
      .catch((err: any) => {
        if (active) setErrorMsg(err?.message || 'Verification failed.')
      })
      .finally(() => {
        if (active) setVerifying(false)
      })
    return () => {
      active = false
    }
  }, [token])

  const handleResend = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!resendEmail.trim()) return
    setResending(true)
    setResendFeedback(null)
    try {
      const res = await resendVerificationEmail(resendEmail.trim())
      setResendFeedback(res.message)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Could not resend verification link.')
    } finally {
      setResending(false)
    }
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-10 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xs p-7 space-y-5">
        <div className="text-center space-y-2">
          <div className="flex justify-center">
            <BrandLogo size="sm" />
          </div>
          <h1 className="text-xl font-bold text-slate-900">Email Verification</h1>
          <p className="text-xs text-slate-500">
            Verify your email address to activate your AgenticData workspace access.
          </p>
        </div>

        {verifying && (
          <div className="flex items-center justify-center gap-2 py-6 text-xs font-semibold text-violet-700">
            <RefreshCw className="w-4 h-4 animate-spin" />
            <span>Verifying token...</span>
          </div>
        )}

        {verifiedMsg && (
          <div className="space-y-4">
            <NoticeBanner variant="success" title="Email Verified" message={verifiedMsg} />
            <Link
              href="/login"
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>Continue to Sign In</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        )}

        {errorMsg && <NoticeBanner variant="danger" title="Verification Error" message={errorMsg} />}

        {!verifiedMsg && !verifying && (
          <form onSubmit={handleResend} className="space-y-3 pt-2 border-t border-slate-100">
            <p className="text-xs font-semibold text-slate-700">Need a fresh verification link?</p>
            {resendFeedback && (
              <NoticeBanner variant="info" title="Verification Requested" message={resendFeedback} />
            )}
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="email"
                required
                value={resendEmail}
                onChange={(e) => setResendEmail(e.target.value)}
                placeholder="Enter registered email"
                className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900"
              />
            </div>
            <button
              type="submit"
              disabled={resending}
              className="w-full py-2 px-4 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
            >
              {resending ? 'Sending...' : 'Resend Verification Email'}
            </button>
          </form>
        )}

        <div className="text-center text-xs text-slate-500 pt-2">
          <Link href="/login" className="font-semibold text-violet-700 hover:text-violet-900">
            Back to Sign In
          </Link>
        </div>
      </div>
    </div>
  )
}

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center p-6">
          <div className="w-full max-w-md h-64 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        </div>
      }
    >
      <VerifyEmailContent />
    </Suspense>
  )
}

