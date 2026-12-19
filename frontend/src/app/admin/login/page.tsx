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
  AlertTriangle,
  Sparkles,
} from 'lucide-react'
import { API_BASE, fetchAuthProviders } from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import { NoticeBanner } from '@/components/ui/Primitives'

function getSafeAdminNext(raw: string | null): string {
  if (!raw || !raw.startsWith('/admin/') || raw.startsWith('//') || raw.includes('\\')) {
    return '/admin/dashboard'
  }
  return raw
}

function AdminLoginContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { user, isAuthenticated, isAdmin, login } = useAuth()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [googleEnabled, setGoogleEnabled] = useState<boolean | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const nextUrl = getSafeAdminNext(searchParams.get('next'))
  const errParam = searchParams.get('error')

  useEffect(() => {
    fetchAuthProviders()
      .then((res) => setGoogleEnabled(Boolean(res.google_enabled)))
      .catch(() => setGoogleEnabled(false))
  }, [])

  useEffect(() => {
    if (errParam === 'admin_unauthorized') {
      setErrorMsg('Access denied: the authenticated Google account does not have administrator privileges.')
    } else if (errParam === 'google_auth_failed') {
      setErrorMsg('Google OAuth verification failed.')
    } else if (errParam === 'account_disabled') {
      setErrorMsg('Administrator account is disabled.')
    }
  }, [errParam])

  useEffect(() => {
    if (isAuthenticated && isAdmin) {
      router.replace('/admin/dashboard')
    }
  }, [isAuthenticated, isAdmin, router])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    if (!email.trim() || !password) {
      setErrorMsg('Administrator email and password are required.')
      return
    }
    setSubmitting(true)
    try {
      await login(email.trim(), password, 'admin', false)
      router.push(nextUrl)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Administrator authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleGoogleAdmin = () => {
    if (!googleEnabled) {
      setErrorMsg('Google OAuth is not configured on this server.')
      return
    }
    window.location.href = `${API_BASE}/auth/google/login?portal=admin&next=${encodeURIComponent(nextUrl)}`
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-100 flex items-center justify-center py-10 px-4">
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-300 shadow-sm overflow-hidden">
        {/* Top Admin Header Strip */}
        <div className="bg-slate-900 text-white px-6 py-5 border-b border-slate-800 space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-violet-600 flex items-center justify-center">
                <Sparkles className="w-3.5 h-3.5 text-white" />
              </div>
              <span className="font-bold text-sm tracking-tight">AgenticData</span>
            </div>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 text-[10px] font-bold uppercase tracking-wider">
              <ShieldCheck className="w-3 h-3" />
              Admin Gate
            </span>
          </div>
          <h1 className="text-lg font-bold tracking-tight pt-1">Administrator Access</h1>
          <p className="text-xs text-slate-300">
            Restricted console for governance policies, user lifecycle management, and security audit review.
          </p>
        </div>

        <div className="p-6 space-y-4">
          <div className="rounded-xl bg-amber-50 border border-amber-200 px-3.5 py-2.5 text-[11px] text-amber-900 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
            <span>
              Security Notice: All administrative sign-ins, role updates, and failed access attempts are permanently logged with actor &amp; IP audit metadata.
            </span>
          </div>

          {isAuthenticated && user && !isAdmin && (
            <NoticeBanner
              variant="warning"
              title="Signed in as Standard User"
              message={`Your current session (${user.email}) has USER privileges only. Authenticate with a provisioned ADMIN account below or return to your User Dashboard.`}
            />
          )}

          {errorMsg && <NoticeBanner variant="danger" title="Access Denied" message={errorMsg} />}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Administrator Email
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@organization.com"
                  className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-slate-900"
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
                  placeholder="Administrator password"
                  className="w-full pl-9 pr-9 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 focus:outline-none focus:border-slate-900"
                />
                <button
                  type="button"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-xs font-semibold transition-colors"
            >
              <ShieldCheck className="w-4 h-4" />
              <span>{submitting ? 'Verifying Admin Privileges...' : 'Sign In to Admin Console'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          {googleEnabled && (
            <button
              type="button"
              onClick={handleGoogleAdmin}
              className="w-full flex items-center justify-center gap-2 py-2 px-4 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
            >
              <span>Continue with Allowlisted Google Account</span>
            </button>
          )}

          <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <Link href="/login" className="font-semibold text-violet-700 hover:text-violet-900">
              ← Standard User Sign In
            </Link>
            <span>Provisioned accounts only</span>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function AdminLoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100vh-4rem)] bg-slate-100 flex items-center justify-center p-6">
          <div className="w-full max-w-md h-80 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        </div>
      }
    >
      <AdminLoginContent />
    </Suspense>
  )
}

