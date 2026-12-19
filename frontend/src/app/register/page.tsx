'use client'

import React, { useMemo, useState } from 'react'
import Link from 'next/link'
import {
  User,
  Building2,
  Mail,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  CheckCircle2,
  Sparkles,
} from 'lucide-react'
import { useAuth } from '@/lib/auth-context'
import { NoticeBanner } from '@/components/ui/Primitives'

function passwordScore(pw: string): { score: number; label: string } {
  let s = 0
  if (pw.length >= 8) s++
  if (/[A-Z]/.test(pw)) s++
  if (/[a-z]/.test(pw)) s++
  if (/\d/.test(pw)) s++
  if (/[^A-Za-z0-9]/.test(pw)) s++
  if (s <= 2) return { score: s, label: 'Weak' }
  if (s <= 4) return { score: s, label: 'Good' }
  return { score: s, label: 'Strong' }
}

export default function RegisterPage() {
  const { register } = useAuth()

  const [name, setName] = useState('')
  const [organization, setOrganization] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [acceptTerms, setAcceptTerms] = useState(false)
  const [showPw, setShowPw] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [successRes, setSuccessRes] = useState<{
    message: string
    emailDispatched: boolean
  } | null>(null)

  const strength = useMemo(() => passwordScore(password), [password])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)

    if (name.trim().length < 2) {
      setErrorMsg('Please enter your full name (at least 2 characters).')
      return
    }
    if (password !== confirmPassword) {
      setErrorMsg('Password and confirmation do not match.')
      return
    }
    if (!acceptTerms) {
      setErrorMsg('Please accept the Terms of Service and Privacy Policy to continue.')
      return
    }

    setSubmitting(true)
    try {
      const res = await register({
        name: name.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
        organization: organization.trim() || 'Personal Workspace',
        accept_terms: acceptTerms,
      })
      setSuccessRes({ message: res.message, emailDispatched: res.email_dispatched })
    } catch (err: any) {
      setErrorMsg(err?.message || 'Registration failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-10 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xs p-7 sm:p-8 space-y-5">
        <div className="text-center space-y-1.5">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-800 border border-violet-200 text-[11px] font-semibold">
            <Sparkles className="w-3 h-3" />
            <span>Create Workspace Account</span>
          </div>
          <h1 className="text-xl font-bold text-slate-900">Get Started with AgenticData</h1>
          <p className="text-xs text-slate-500">
            Accounts start with the standard <code className="font-mono">USER</code> role and require email verification.
          </p>
        </div>

        {errorMsg && <NoticeBanner variant="danger" title="Registration Issue" message={errorMsg} />}

        {successRes ? (
          <div className="space-y-4">
            <NoticeBanner
              variant={successRes.emailDispatched ? 'success' : 'info'}
              title="Account Created"
              message={successRes.message}
            />
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 space-y-2">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span>Next step: Verify your email</span>
              </div>
              <p>
                Open the verification link sent to <strong>{email}</strong> to activate sign-in, or visit the verification page to resend if needed.
              </p>
            </div>
            <div className="flex gap-2">
              <Link
                href="/verify-email"
                className="flex-1 text-center py-2.5 px-3 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
              >
                Verify Email Page
              </Link>
              <Link
                href="/login"
                className="flex-1 text-center py-2.5 px-3 rounded-lg bg-violet-700 hover:bg-violet-800 text-xs font-semibold text-white"
              >
                Go to Sign In
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-violet-600"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Work Email</label>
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

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Organization (Optional)</label>
              <div className="relative">
                <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  placeholder="Analytics Team"
                  className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-violet-600"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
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
              {password.length > 0 && (
                <div className="mt-1.5 flex items-center justify-between text-[11px]">
                  <div className="flex gap-1 flex-1 mr-3">
                    {[1, 2, 3, 4, 5].map((i) => (
                      <div
                        key={i}
                        className={`h-1 flex-1 rounded-full ${
                          i <= strength.score
                            ? strength.score <= 2
                              ? 'bg-rose-500'
                              : strength.score <= 4
                              ? 'bg-amber-500'
                              : 'bg-emerald-500'
                            : 'bg-slate-200'
                        }`}
                      />
                    ))}
                  </div>
                  <span className="font-semibold text-slate-600">{strength.label}</span>
                </div>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type={showPw ? 'text' : 'password'}
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter password"
                  className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-violet-600"
                />
              </div>
            </div>

            <label className="flex items-start gap-2 text-xs text-slate-600 pt-1 cursor-pointer">
              <input
                type="checkbox"
                checked={acceptTerms}
                onChange={(e) => setAcceptTerms(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-violet-700"
              />
              <span>
                I accept the AgenticData workspace terms and data-isolation privacy policy.
              </span>
            </label>

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:opacity-60 text-white text-xs font-semibold"
            >
              <span>{submitting ? 'Creating Account...' : 'Create Account'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        )}

        <div className="pt-3 border-t border-slate-100 text-center text-xs text-slate-500">
          Already registered?{' '}
          <Link href="/login" className="font-semibold text-violet-700 hover:text-violet-900">
            Sign In
          </Link>
        </div>
      </div>
    </div>
  )
}

