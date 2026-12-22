'use client'

import React, { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import {
  ShieldCheck,
  Mail,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  CheckCircle2,
  BarChart3,
  FileCheck2,
  LogOut,
} from 'lucide-react'
import { useAuth } from '@/lib/auth-context'
import { NoticeBanner } from '@/components/ui/Primitives'
import { BrandLogo } from '@/components/BrandLogo'

function getSafeNext(raw: string | null, fallback = '/dashboard'): string {
  if (!raw || !raw.startsWith('/') || raw.startsWith('//') || raw.includes('\\')) return fallback
  return raw
}

const LOGIN_ERROR_COPY: Record<string, string> = {
  account_disabled: 'This account has been disabled by an administrator.',
}

function LoginContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { user, isAuthenticated, isAdmin, login, logout } = useAuth()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [policyModal, setPolicyModal] = useState<'terms' | 'privacy' | null>(null)

  const nextUrl = getSafeNext(searchParams.get('next'), '/dashboard')
  const urlErr = searchParams.get('error')

  useEffect(() => {
    if (urlErr && LOGIN_ERROR_COPY[urlErr]) {
      setErrorMsg(LOGIN_ERROR_COPY[urlErr])
    }
  }, [urlErr])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    if (!email.trim() || !password) {
      setErrorMsg('Please enter both your email address and password.')
      return
    }
    setSubmitting(true)
    try {
      const signedIn = await login(email.trim(), password, 'user', rememberMe)
      const dest =
        nextUrl !== '/dashboard'
          ? nextUrl
          : signedIn.role === 'admin'
          ? '/admin/dashboard'
          : '/dashboard'
      router.push(dest)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Sign-in failed. Verify your credentials and try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-10 px-4 sm:px-6 lg:px-8">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden">
        {/* LEFT SECTION — Branding & Product Preview */}
        <div className="lg:col-span-6 bg-slate-900 text-white p-8 sm:p-10 flex flex-col justify-between gap-8 relative overflow-hidden">
          <div className="space-y-6 relative z-10">
            <BrandLogo size="md" variant="dark" />

            <div className="space-y-3">
              <h1 className="text-2xl sm:text-3xl font-bold tracking-tight leading-tight">
                Your Data Intelligence Workspace Starts Here.
              </h1>
              <p className="text-sm text-slate-300 leading-relaxed">
                Sign in to access intelligent data profiling, explainable AI cleaning recommendations and verified data transformations.
              </p>
            </div>

            {/* Subtle Product Preview Card */}
            <div className="rounded-xl bg-slate-800/80 border border-slate-700/80 p-4 space-y-3">
              <div className="flex items-center justify-between text-[11px] text-slate-300 border-b border-slate-700 pb-2.5">
                <span className="font-semibold flex items-center gap-1.5">
                  <BarChart3 className="w-3.5 h-3.5 text-violet-400" />
                  Pipeline Safety & Verification
                </span>
                <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[10px] font-semibold">
                  Deterministic Engine
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2.5 text-center">
                <div className="rounded-lg bg-slate-900/70 p-2.5 border border-slate-700/70">
                  <div className="text-[10px] text-slate-400">Ingestion</div>
                  <div className="text-xs font-semibold text-white mt-0.5">CSV · XLSX · JSON</div>
                </div>
                <div className="rounded-lg bg-slate-900/70 p-2.5 border border-slate-700/70">
                  <div className="text-[10px] text-slate-400">Policy Gate</div>
                  <div className="text-xs font-semibold text-violet-300 mt-0.5">Allowlisted Ops</div>
                </div>
                <div className="rounded-lg bg-slate-900/70 p-2.5 border border-slate-700/70">
                  <div className="text-[10px] text-slate-400">Audit Trail</div>
                  <div className="text-xs font-semibold text-emerald-300 mt-0.5">Rollback Safe</div>
                </div>
              </div>
              <div className="flex items-center gap-2 text-[11px] text-slate-300 pt-1">
                <FileCheck2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                <span>Original uploaded files remain immutable across every cleaning job.</span>
              </div>
            </div>
          </div>

          <div className="text-[11px] text-slate-400 flex items-center justify-between pt-4 border-t border-slate-800 relative z-10">
            <span>Argon2id + HttpOnly Sessions</span>
            <Link href="/admin/login" className="text-violet-300 hover:text-white font-semibold">
              Administrator Access →
            </Link>
          </div>
        </div>

        {/* RIGHT SECTION — Authentication Form */}
        <div className="lg:col-span-6 p-8 sm:p-10 flex flex-col justify-center">
          {isAuthenticated && user ? (
            <div className="space-y-5">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                <div>
                  <h2 className="text-xl font-bold text-slate-900">Active Session</h2>
                  <p className="text-xs text-slate-500 mt-0.5">Signed in as {user.email}</p>
                </div>
                <span className="px-2.5 py-1 rounded-full bg-violet-50 text-violet-800 border border-violet-200 text-[11px] font-semibold uppercase">
                  {user.role}
                </span>
              </div>
              <NoticeBanner
                variant="success"
                title={`Welcome back, ${user.name}`}
                message="Your HttpOnly session is active and verified."
              />
              <div className="space-y-2.5">
                <Link
                  href={isAdmin ? '/admin/dashboard' : '/dashboard'}
                  className="w-full flex items-center justify-between px-4 py-2.5 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
                >
                  <span>{isAdmin ? 'Go to Admin Dashboard' : 'Go to Workspace Dashboard'}</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
                <Link
                  href="/pipeline"
                  className="w-full flex items-center justify-between px-4 py-2.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold"
                >
                  <span>Open Data Cleaning Pipeline</span>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <button
                  type="button"
                  onClick={() => logout()}
                  className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>Sign Out</span>
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              <div>
                <h2 className="text-xl font-bold text-slate-900">Welcome back</h2>
                <p className="text-xs text-slate-500 mt-1">Sign in to continue to AgenticData.</p>
              </div>

              {errorMsg && <NoticeBanner variant="danger" title="Sign-In Issue" message={errorMsg} />}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">Email</label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="email"
                      required
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@company.com"
                      className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white focus:outline-none focus:border-violet-600"
                    />
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="text-xs font-semibold text-slate-700">Password</label>
                    <Link href="/forgot-password" className="text-[11px] font-semibold text-violet-700 hover:text-violet-900">
                      Forgot password?
                    </Link>
                  </div>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      required
                      autoComplete="current-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="w-full pl-9 pr-9 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white focus:outline-none focus:border-violet-600"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600 p-0.5"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-violet-700"
                  />
                  <span>Keep me signed in for 30 days on this trusted browser</span>
                </label>

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:opacity-60 text-white text-xs font-semibold transition-colors"
                >
                  <span>{submitting ? 'Signing in...' : 'Sign In'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>

              <div className="pt-3 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-500">
                <span>
                  New to AgenticData?{' '}
                  <Link href="/register" className="font-semibold text-violet-700 hover:text-violet-900">
                    Create Account
                  </Link>
                </span>
                <div className="flex items-center gap-3 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setPolicyModal('terms')}
                    className="hover:text-slate-800 underline"
                  >
                    Terms
                  </button>
                  <button
                    type="button"
                    onClick={() => setPolicyModal('privacy')}
                    className="hover:text-slate-800 underline"
                  >
                    Privacy
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Terms / Privacy Info Modal */}
      {policyModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-violet-700" />
                <span>{policyModal === 'terms' ? 'Terms of Workspace Access' : 'Data Privacy Safeguards'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setPolicyModal(null)}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800"
              >
                Close
              </button>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              {policyModal === 'terms'
                ? 'Uploaded datasets are isolated per authenticated account. Cleaning recommendations require explicit approval before deterministic execution.'
                : 'Sessions are protected with HttpOnly cookies and CSRF tokens. Passwords are hashed with Argon2id and raw dataset rows are never transmitted to external LLM prompts.'}
            </p>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setPolicyModal(null)}
                className="px-4 py-1.5 rounded-lg bg-violet-700 text-white text-xs font-semibold"
              >
                Understood
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center p-6">
          <div className="w-full max-w-4xl h-96 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  )
}
