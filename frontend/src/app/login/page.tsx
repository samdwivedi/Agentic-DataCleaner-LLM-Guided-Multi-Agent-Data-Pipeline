'use client'

import React, { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import {
  User,
  ShieldCheck,
  Lock,
  Mail,
  Building2,
  Eye,
  EyeOff,
  ArrowRight,
  LogOut,
  UserPlus,
  LogIn,
  KeyRound,
} from 'lucide-react'
import { AuthPortal } from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import { NoticeBanner, StatusBadge } from '@/components/ui/Primitives'

function LoginContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { user, isAuthenticated, isAdmin, login, register, logout } = useAuth()

  const [portal, setPortal] = useState<AuthPortal>('user')
  const [userMode, setUserMode] = useState<'signin' | 'register'>('signin')

  const [name, setName] = useState('')
  const [organization, setOrganization] = useState('Analytics Team')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  useEffect(() => {
    const paramPortal = searchParams.get('portal')
    if (paramPortal === 'admin') {
      setPortal('admin')
      setUserMode('signin')
    } else if (paramPortal === 'user') {
      setPortal('user')
    }
  }, [searchParams])

  const switchPortal = (next: AuthPortal) => {
    setPortal(next)
    setErrorMsg(null)
    setSuccessMsg(null)
    if (next === 'admin') {
      setUserMode('signin')
    }
  }

  const fillStarterCredentials = (target: AuthPortal) => {
    setErrorMsg(null)
    if (target === 'admin') {
      setPortal('admin')
      setUserMode('signin')
      setEmail('admin@agenticdata.ai')
      setPassword('Admin@1234')
    } else {
      setPortal('user')
      setUserMode('signin')
      setEmail('user@agenticdata.ai')
      setPassword('User@1234')
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg(null)
    setSuccessMsg(null)

    if (!email.trim() || !password) {
      setErrorMsg('Email address and password are required.')
      return
    }

    setSubmitting(true)
    try {
      if (portal === 'user' && userMode === 'register') {
        if (name.trim().length < 2) {
          throw new Error('Full name must be at least 2 characters.')
        }
        if (password.length < 8) {
          throw new Error('Password must be at least 8 characters.')
        }
        const registered = await register({
          name: name.trim(),
          email: email.trim(),
          password,
          organization: organization.trim() || 'Personal Workspace',
        })
        setSuccessMsg(`Account created. Signed in as ${registered.name}.`)
        router.push('/overview')
      } else {
        const loggedIn = await login(email.trim(), password, portal)
        setSuccessMsg(
          `Signed in to ${portal === 'admin' ? 'Admin' : 'User'} Portal as ${loggedIn.name}.`
        )
        router.push(portal === 'admin' ? '/settings' : '/overview')
      }
    } catch (err: any) {
      setErrorMsg(err?.message || 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  if (isAuthenticated && user) {
    return (
      <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-12 px-4">
        <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-xs p-7 space-y-6">
          <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-5">
            <div className="flex items-center gap-3.5">
              <div
                className={`w-12 h-12 rounded-xl flex items-center justify-center text-lg font-bold text-white shrink-0 ${
                  isAdmin ? 'bg-amber-600' : 'bg-violet-700'
                }`}
              >
                {user.name.slice(0, 1).toUpperCase()}
              </div>
              <div className="min-w-0">
                <h1 className="text-lg font-bold text-slate-900 truncate">{user.name}</h1>
                <p className="text-xs text-slate-500 truncate">{user.email}</p>
                <p className="text-[11px] text-slate-400 mt-0.5">{user.organization}</p>
              </div>
            </div>
            <StatusBadge variant={isAdmin ? 'warning' : 'purple'}>
              {isAdmin ? 'Admin' : 'User'}
            </StatusBadge>
          </div>

          <NoticeBanner
            variant="success"
            title={isAdmin ? 'Administrator Session Active' : 'Workspace User Session Active'}
            message={
              isAdmin
                ? 'You have full access to execution safety policies, workspace user governance, and dataset auditing.'
                : 'You can ingest datasets, run statistical profiling, approve cleaning plans, and query AI research.'
            }
          />

          <div className="space-y-2.5">
            <Link
              href="/overview"
              className="w-full flex items-center justify-between px-4 py-2.5 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold transition-colors"
            >
              <span>Open Overview Dashboard</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/pipeline"
              className="w-full flex items-center justify-between px-4 py-2.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition-colors"
            >
              <span>Launch Cleaning Pipeline</span>
              <ArrowRight className="w-4 h-4 text-slate-400" />
            </Link>
            {isAdmin && (
              <Link
                href="/settings"
                className="w-full flex items-center justify-between px-4 py-2.5 rounded-lg border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-semibold transition-colors"
              >
                <span>Admin Policies & User Directory</span>
                <ShieldCheck className="w-4 h-4 text-amber-700" />
              </Link>
            )}
            <button
              type="button"
              onClick={logout}
              className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition-colors mt-2"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center py-10 px-4 sm:px-6">
      <div className="w-full max-w-md space-y-5">
        {/* Card */}
        <div className="rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden">
          {/* Header */}
          <div className="px-6 pt-6 pb-4 border-b border-slate-100 text-center space-y-1.5">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-violet-50 text-violet-800 border border-violet-200 text-[11px] font-semibold">
              <KeyRound className="w-3 h-3" />
              <span>AgenticData Access Control</span>
            </div>
            <h1 className="text-xl font-bold text-slate-900">Sign In to Workspace</h1>
            <p className="text-xs text-slate-500">
              Select your access portal to authenticate with role-based permissions.
            </p>
          </div>

          {/* Portal Switcher: User vs Admin */}
          <div className="px-6 pt-5">
            <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl bg-slate-100 border border-slate-200">
              <button
                type="button"
                onClick={() => switchPortal('user')}
                className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg text-xs font-semibold transition-all ${
                  portal === 'user'
                    ? 'bg-white text-violet-800 shadow-2xs border border-slate-200'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <User className="w-3.5 h-3.5" />
                <span>User Portal</span>
              </button>
              <button
                type="button"
                onClick={() => switchPortal('admin')}
                className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg text-xs font-semibold transition-all ${
                  portal === 'admin'
                    ? 'bg-white text-amber-800 shadow-2xs border border-amber-200'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>Admin Portal</span>
              </button>
            </div>
          </div>

          <div className="p-6 space-y-4">
            {/* Portal Context Banner */}
            {portal === 'admin' ? (
              <div className="rounded-xl bg-amber-50/70 border border-amber-200 px-3.5 py-2.5 text-[11px] text-amber-900 flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                <span>
                  <strong>Administrator Access:</strong> Requires an account with <code className="font-mono">admin</code> role to configure safety thresholds and manage workspace users.
                </span>
              </div>
            ) : (
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <span className="text-xs font-semibold text-slate-700">
                  {userMode === 'signin' ? 'Analyst Sign In' : 'Create User Account'}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setUserMode(userMode === 'signin' ? 'register' : 'signin')
                    setErrorMsg(null)
                  }}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-violet-700 hover:text-violet-900"
                >
                  {userMode === 'signin' ? (
                    <>
                      <UserPlus className="w-3.5 h-3.5" />
                      <span>Register New User</span>
                    </>
                  ) : (
                    <>
                      <LogIn className="w-3.5 h-3.5" />
                      <span>Back to Sign In</span>
                    </>
                  )}
                </button>
              </div>
            )}

            {errorMsg && <NoticeBanner variant="danger" title="Authentication Error" message={errorMsg} />}
            {successMsg && <NoticeBanner variant="success" title="Success" message={successMsg} />}

            <form onSubmit={handleSubmit} className="space-y-3.5">
              {portal === 'user' && userMode === 'register' && (
                <>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                    <div className="relative">
                      <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                      <input
                        type="text"
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Jane Doe"
                        className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white focus:outline-none focus:border-violet-600"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Organization / Team</label>
                    <div className="relative">
                      <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                      <input
                        type="text"
                        value={organization}
                        onChange={(e) => setOrganization(e.target.value)}
                        placeholder="Analytics Team"
                        className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white focus:outline-none focus:border-violet-600"
                      />
                    </div>
                  </div>
                </>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {portal === 'admin' ? 'Administrator Email' : 'Work Email'}
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder={portal === 'admin' ? 'admin@agenticdata.ai' : 'user@agenticdata.ai'}
                    className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs text-slate-900 bg-white focus:outline-none focus:border-violet-600"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={userMode === 'register' ? 'Minimum 8 characters' : 'Enter your password'}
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

              <button
                type="submit"
                disabled={submitting}
                className={`w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-white text-xs font-semibold transition-colors disabled:opacity-60 ${
                  portal === 'admin'
                    ? 'bg-amber-600 hover:bg-amber-700'
                    : 'bg-violet-700 hover:bg-violet-800'
                }`}
              >
                <span>
                  {submitting
                    ? 'Authenticating...'
                    : portal === 'admin'
                    ? 'Sign In as Administrator'
                    : userMode === 'register'
                    ? 'Create User Account'
                    : 'Sign In to Workspace'}
                </span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>

            {/* Local Starter Accounts */}
            <div className="pt-4 border-t border-slate-100 space-y-2">
              <p className="text-[11px] font-semibold text-slate-500">
                Local Development Starter Credentials:
              </p>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => fillStarterCredentials('user')}
                  className="text-left p-2.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-violet-50 hover:border-violet-200 transition-colors"
                >
                  <div className="text-[11px] font-bold text-violet-800">Fill User</div>
                  <div className="text-[10px] font-mono text-slate-500 truncate">user@agenticdata.ai</div>
                </button>
                <button
                  type="button"
                  onClick={() => fillStarterCredentials('admin')}
                  className="text-left p-2.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-amber-50 hover:border-amber-200 transition-colors"
                >
                  <div className="text-[11px] font-bold text-amber-800">Fill Admin</div>
                  <div className="text-[10px] font-mono text-slate-500 truncate">admin@agenticdata.ai</div>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[calc(100vh-4rem)] bg-slate-50 flex items-center justify-center p-6">
          <div className="w-full max-w-md h-96 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  )
}
