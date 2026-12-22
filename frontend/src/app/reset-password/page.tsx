'use client'

import React, { Suspense, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { Lock, Eye, EyeOff, ArrowRight, CheckCircle2 } from 'lucide-react'
import { confirmPasswordReset } from '@/lib/api'
import { NoticeBanner } from '@/components/ui/Primitives'
import { BrandLogo } from '@/components/BrandLogo'

function ResetPasswordContent() {
  const searchParams = useSearchParams()
  const token = searchParams.get('token') || ''

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    if (!token) {
      setErrorMsg('Missing password reset token. Open the link from your reset email.')
      return
    }
    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match.')
      return
    }
    setSubmitting(true)
    try {
      const res = await confirmPasswordReset({
        token,
        password,
        confirm_password: confirmPassword,
      })
      setSuccessMsg(res.message)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Password reset failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-10 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xs p-7 space-y-5">
        <div className="text-center space-y-2">
          <div className="flex justify-center">
            <BrandLogo size="sm" />
          </div>
          <h1 className="text-xl font-bold text-slate-900">Set New Password</h1>
          <p className="text-xs text-slate-500">
            Choosing a new password will revoke any active workspace sessions across browsers.
          </p>
        </div>

        {errorMsg && <NoticeBanner variant="danger" title="Reset Failed" message={errorMsg} />}

        {successMsg ? (
          <div className="space-y-4">
            <NoticeBanner variant="success" title="Password Updated" message={successMsg} />
            <Link
              href="/login"
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>Sign In with New Password</span>
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">New Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type={showPw ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Min 8 chars, upper, lower & number"
                  className="w-full pl-9 pr-9 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-violet-600"
                />
                <button
                  type="button"
                  onClick={() => setShowPw(!showPw)}
                  className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600"
                >
                  {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">Confirm New Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type={showPw ? 'text' : 'password'}
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Confirm new password"
                  className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-violet-600"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting || !token}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:opacity-50 text-white text-xs font-semibold"
            >
              <span>{submitting ? 'Updating Password...' : 'Reset Password'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        )}
      </div>
    </div>
  )
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center p-6">
          <div className="w-full max-w-md h-72 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        </div>
      }
    >
      <ResetPasswordContent />
    </Suspense>
  )
}

