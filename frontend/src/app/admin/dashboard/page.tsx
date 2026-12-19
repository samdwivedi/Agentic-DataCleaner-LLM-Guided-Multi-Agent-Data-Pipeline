'use client'

import React, { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import {
  ShieldCheck,
  Users,
  Database,
  Activity,
  AlertTriangle,
  Search,
  RefreshCw,
  Settings,
  Lock,
  LogOut,
  CheckCircle2,
  XCircle,
} from 'lucide-react'
import {
  AuthUser,
  fetchAdminOverview,
  fetchAdminUsers,
  toggleAdminUserActive,
  updateAdminUserRole,
} from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import {
  NoticeBanner,
  PageContainer,
  PageHeader,
  SectionCard,
  SkeletonBlock,
  StatusBadge,
} from '@/components/ui/Primitives'

export default function AdminDashboardPage() {
  const { user, loading: authLoading, isAuthenticated, isAdmin, logout } = useAuth()

  const [overview, setOverview] = useState<{ metrics: any; recent_security_events: any[] } | null>(null)
  const [users, setUsers] = useState<AuthUser[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [loadingData, setLoadingData] = useState(true)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [actionBusyId, setActionBusyId] = useState<string | null>(null)

  const loadAdminData = useCallback(
    async (query?: string) => {
      if (!isAdmin) return
      setLoadingData(true)
      setErrorMsg(null)
      try {
        const [ov, us] = await Promise.all([
          fetchAdminOverview(),
          fetchAdminUsers(query),
        ])
        setOverview(ov)
        setUsers(us.users || [])
      } catch (err: any) {
        setErrorMsg(err?.message || 'Unable to load administrator telemetry.')
      } finally {
        setLoadingData(false)
      }
    },
    [isAdmin]
  )

  useEffect(() => {
    if (!authLoading && isAdmin) {
      loadAdminData(searchQuery)
    } else if (!authLoading) {
      setLoadingData(false)
    }
  }, [authLoading, isAdmin, loadAdminData, searchQuery])

  const handleToggleActive = async (targetUser: AuthUser) => {
    setActionBusyId(targetUser.id)
    setErrorMsg(null)
    try {
      const res = await toggleAdminUserActive(targetUser.id)
      setUsers((prev) => prev.map((u) => (u.id === targetUser.id ? res.user : u)))
      const ov = await fetchAdminOverview().catch(() => null)
      if (ov) setOverview(ov)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to update account state.')
    } finally {
      setActionBusyId(null)
    }
  }

  const handleRoleChange = async (targetUser: AuthUser, nextRole: 'user' | 'admin') => {
    setActionBusyId(targetUser.id)
    setErrorMsg(null)
    try {
      const res = await updateAdminUserRole(targetUser.id, nextRole)
      setUsers((prev) => prev.map((u) => (u.id === targetUser.id ? res.user : u)))
      const ov = await fetchAdminOverview().catch(() => null)
      if (ov) setOverview(ov)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to update role.')
    } finally {
      setActionBusyId(null)
    }
  }

  if (authLoading) {
    return (
      <PageContainer>
        <SkeletonBlock className="h-72" />
      </PageContainer>
    )
  }

  if (!isAuthenticated || !isAdmin) {
    return (
      <PageContainer className="flex items-center justify-center py-16">
        <div className="max-w-md w-full rounded-2xl bg-white border border-rose-200 p-7 text-center space-y-4 shadow-xs">
          <div className="w-12 h-12 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 flex items-center justify-center mx-auto">
            <Lock className="w-6 h-6" />
          </div>
          <h1 className="text-lg font-bold text-slate-900">403 — Administrator Access Required</h1>
          <p className="text-xs text-slate-600 leading-relaxed">
            {isAuthenticated
              ? `Your active account (${user?.email}) has USER role privileges only. Standard users cannot access administrative governance or security logs.`
              : 'You must authenticate with a provisioned administrator account to view this console.'}
          </p>
          <div className="flex flex-wrap justify-center gap-2 pt-2">
            <Link
              href="/admin/login"
              className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
            >
              Admin Sign In
            </Link>
            <Link
              href="/dashboard"
              className="px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
            >
              User Dashboard
            </Link>
          </div>
        </div>
      </PageContainer>
    )
  }

  const metrics = overview?.metrics || {}
  const events = overview?.recent_security_events || []

  return (
    <PageContainer className="space-y-6">
      <PageHeader
        eyebrow="Platform Governance"
        title="Administrator Control Console"
        description={`Signed in as ${user?.name} (${user?.email}). Monitor job telemetry, user lifecycle, and security audit logs. Notice: private dataset records remain isolated per user owner.`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => loadAdminData(searchQuery)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
            <Link
              href="/settings"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
            >
              <Settings className="w-3.5 h-3.5 text-violet-700" />
              <span>Safety Policies</span>
            </Link>
            <button
              type="button"
              onClick={() => logout().then(() => (window.location.href = '/admin/login'))}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-semibold text-rose-700"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Sign Out</span>
            </button>
          </div>
        }
      />

      {errorMsg && <NoticeBanner variant="danger" title="Admin Operation Error" message={errorMsg} />}

      {/* Admin Telemetry Cards */}
      {loadingData && !overview ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <SkeletonBlock key={i} className="h-28" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Registered Users</span>
              <Users className="w-4 h-4 text-violet-700" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {metrics.total_users ?? 0}
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              Active: {metrics.active_users ?? 0} · Unverified: {metrics.unverified_users ?? 0}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Datasets &amp; Jobs</span>
              <Database className="w-4 h-4 text-indigo-600" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {metrics.total_datasets_processed ?? 0}
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              In Progress: {metrics.processing_jobs ?? 0} · Failed: {metrics.failed_jobs ?? 0}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Security Alerts</span>
              <AlertTriangle className="w-4 h-4 text-amber-600" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {metrics.security_alerts ?? 0}
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              Blocked, failed login, or locked events
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>System Health</span>
              <Activity className="w-4 h-4 text-emerald-600" />
            </div>
            <div className="mt-2 flex items-center gap-2">
              <StatusBadge variant="success">
                {String(metrics.system_status || 'healthy').toUpperCase()}
              </StatusBadge>
            </div>
            <div className="text-[11px] text-slate-500 mt-2">RBAC &amp; Audit Pipeline Active</div>
          </div>
        </div>
      )}

      {/* User Directory Management */}
      <SectionCard
        title="User & Role Governance"
        subtitle="Search accounts, enforce activation status, and assign authorized USER/ADMIN roles"
        actions={
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name or email..."
              className="pl-8 pr-3 py-1.5 rounded-lg border border-slate-300 text-xs text-slate-800 bg-white focus:outline-none focus:border-violet-600"
            />
          </div>
        }
      >
        <div className="overflow-x-auto border border-slate-200 rounded-xl">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="py-3 px-4 font-semibold">User</th>
                <th className="py-3 px-4 font-semibold">Email</th>
                <th className="py-3 px-4 font-semibold">Verified</th>
                <th className="py-3 px-4 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold">Role</th>
                <th className="py-3 px-4 font-semibold text-right">Governance Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {users.map((u) => {
                const isSelf = u.id === user?.id
                const busy = actionBusyId === u.id
                return (
                  <tr key={u.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{u.name}</div>
                      <div className="text-[11px] text-slate-400">{u.organization}</div>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-700">{u.email}</td>
                    <td className="py-3 px-4">
                      {u.email_verified ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      ) : (
                        <XCircle className="w-4 h-4 text-amber-500" />
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge
                        variant={
                          u.account_status === 'active'
                            ? 'success'
                            : u.account_status === 'pending_verification'
                            ? 'warning'
                            : 'danger'
                        }
                      >
                        {u.account_status}
                      </StatusBadge>
                    </td>
                    <td className="py-3 px-4">
                      <select
                        aria-label={`Role for ${u.email}`}
                        disabled={isSelf || busy}
                        value={u.role}
                        onChange={(e) => handleRoleChange(u, e.target.value as 'user' | 'admin')}
                        className="px-2 py-1 rounded border border-slate-300 bg-white text-xs font-semibold text-slate-800 disabled:opacity-50"
                      >
                        <option value="user">user</option>
                        <option value="admin">admin</option>
                      </select>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        type="button"
                        disabled={isSelf || busy}
                        onClick={() => handleToggleActive(u)}
                        className={`px-3 py-1 rounded-lg border text-xs font-semibold disabled:opacity-40 ${
                          u.is_active
                            ? 'border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100'
                            : 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                        }`}
                      >
                        {u.is_active ? 'Disable' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </SectionCard>

      {/* Security & Administrative Audit Logs */}
      <SectionCard
        title="Security & Audit Events"
        subtitle="Immutable authentication, authorization, and administrative actions"
        icon={<ShieldCheck className="w-4 h-4" />}
      >
        {events.length === 0 ? (
          <p className="text-xs text-slate-500 py-4">No security events recorded yet.</p>
        ) : (
          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="py-2.5 px-3 font-semibold">Timestamp</th>
                  <th className="py-2.5 px-3 font-semibold">Actor</th>
                  <th className="py-2.5 px-3 font-semibold">Action</th>
                  <th className="py-2.5 px-3 font-semibold">Target</th>
                  <th className="py-2.5 px-3 font-semibold">Status</th>
                  <th className="py-2.5 px-3 font-semibold">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2 px-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                      {ev.created_at ? new Date(ev.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-2 px-3 text-slate-800">{ev.actor_email || ev.actor_id || 'anonymous'}</td>
                    <td className="py-2 px-3 font-mono font-semibold text-violet-800">{ev.action}</td>
                    <td className="py-2 px-3 font-mono text-slate-600 truncate max-w-[180px]">
                      {ev.target || '—'}
                    </td>
                    <td className="py-2 px-3">
                      <StatusBadge
                        variant={
                          ev.status === 'success'
                            ? 'success'
                            : ev.status === 'locked'
                            ? 'warning'
                            : 'danger'
                        }
                      >
                        {ev.status}
                      </StatusBadge>
                    </td>
                    <td className="py-2 px-3 font-mono text-[11px] text-slate-500">{ev.ip_address || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </PageContainer>
  )
}

