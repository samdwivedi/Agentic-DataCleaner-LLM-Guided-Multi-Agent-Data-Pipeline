'use client'

import React, { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import {
  ArrowUpRight,
  Download,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  LogOut,
  User as UserIcon,
  TrendingUp,
} from 'lucide-react'
import { AppIcon } from '@/components/branding'
import {
  API_BASE,
  PipelineSessionSummary,
  WorkspaceSessionsResponse,
  deletePipelineSession,
  fetchWorkspaceSessions,
} from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import {
  EmptyState,
  NoticeBanner,
  PageContainer,
  PageHeader,
  SectionCard,
  SkeletonBlock,
  StatusBadge,
} from '@/components/ui/Primitives'
import { AuthGuard } from '@/components/auth/AuthGuard'

function UserDashboardContent() {
  const { user, isAdmin, logout, loading: authLoading } = useAuth()
  const [data, setData] = useState<WorkspaceSessionsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  const loadSessions = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchWorkspaceSessions(50)
      setData(res)
    } catch (err: any) {
      setError(err?.message || 'Unable to load workspace datasets.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!authLoading) {
      loadSessions()
    }
  }, [authLoading, loadSessions])

  const handleDelete = async (sessionId: string) => {
    setDeletingId(sessionId)
    try {
      await deletePipelineSession(sessionId)
      await loadSessions()
    } catch (err: any) {
      setError(err?.message || 'Delete failed.')
    } finally {
      setDeletingId(null)
    }
  }

  const summary = data?.summary || {
    total_datasets: 0,
    cleaned_datasets: 0,
    pending_reviews: 0,
    average_quality_score: null,
  }
  const sessions: PipelineSessionSummary[] = data?.sessions || []

  return (
    <PageContainer className="space-y-6">
      <PageHeader
        eyebrow="Authenticated Workspace"
        title={user ? `Welcome back, ${user.name}` : 'User Workspace Dashboard'}
        description="Review your isolated datasets, data quality score progression, pending cleaning approvals, and recent audit runs."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {isAdmin && (
              <Link
                href="/admin/dashboard"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-xs font-semibold text-amber-900"
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>Admin Console</span>
              </Link>
            )}
            <button
              type="button"
              onClick={loadSessions}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
            <Link
              href="/pipeline"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold shadow-2xs"
            >
              <Plus className="w-4 h-4" />
              <span>New Cleaning Job</span>
            </Link>
          </div>
        }
      />

      {error && <NoticeBanner variant="danger" title="Workspace Notice" message={error} />}

      {/* User Account Summary Strip */}
      {user && (
        <div className="rounded-xl border border-slate-200 bg-white px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-2xs">
          <div className="flex items-center gap-3.5">
            <div className="w-10 h-10 rounded-xl bg-violet-700 text-white font-bold text-sm flex items-center justify-center shrink-0">
              {user.name.slice(0, 1).toUpperCase()}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-bold text-slate-900">{user.name}</span>
                <StatusBadge variant={isAdmin ? 'warning' : 'purple'}>
                  {user.role.toUpperCase()}
                </StatusBadge>
                <StatusBadge variant={user.email_verified ? 'success' : 'warning'}>
                  {user.email_verified ? 'Email Verified' : 'Unverified'}
                </StatusBadge>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                {user.email} · {user.organization}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/research"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-xs font-semibold text-slate-700"
            >
              <AppIcon name="research" size="xs" className="text-violet-700" />
              <span>AI Research</span>
            </Link>
            <Link
              href="/settings"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <UserIcon className="w-3.5 h-3.5 text-slate-500" />
              <span>Account</span>
            </Link>
            <button
              type="button"
              onClick={() => logout().then(() => (window.location.href = '/login'))}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-semibold text-rose-700"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Logout</span>
            </button>
          </div>
        </div>
      )}

      {/* KPI Metrics */}
      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <SkeletonBlock key={i} className="h-28" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Your Datasets</span>
              <AppIcon name="datasets" size="sm" className="text-violet-700" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {summary.total_datasets}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">Scoped strictly to your account</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Cleaned &amp; Verified</span>
              <AppIcon name="validation" size="sm" className="text-emerald-600" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {summary.cleaned_datasets}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">Deterministic execution runs completed</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Pending Approvals</span>
              <AppIcon name="pending" size="sm" className="text-amber-600" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {summary.pending_reviews}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">Awaiting strategy review</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-2xs">
            <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
              <span>Average Quality Score</span>
              <TrendingUp className="w-4 h-4 text-violet-700" />
            </div>
            <div className="text-2xl font-bold text-slate-900 mt-2 tabular-nums">
              {summary.average_quality_score !== null ? `${summary.average_quality_score}/100` : '—'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">Computed from verified jobs</div>
          </div>
        </div>
      )}

      {/* Recent Datasets & Jobs Table */}
      <SectionCard
        title="Recent Datasets & Cleaning Jobs"
        subtitle="Your uploaded datasets and pipeline runs stored securely in the backend"
      >
        {loading ? (
          <SkeletonBlock className="h-44" />
        ) : sessions.length === 0 ? (
          <EmptyState
            illustration="empty_datasets"
            title="No datasets uploaded yet"
            description="Upload a CSV, Excel (.xlsx/.xls), or JSON dataset to start automated profiling and deterministic cleaning."
            action={
              <Link
                href="/pipeline"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Start Cleaning Job</span>
              </Link>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500 uppercase tracking-wider text-[11px]">
                <tr>
                  <th className="py-3 px-4 font-semibold">Dataset</th>
                  <th className="py-3 px-4 font-semibold">Format</th>
                  <th className="py-3 px-4 font-semibold">Rows</th>
                  <th className="py-3 px-4 font-semibold">Quality Score</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sessions.map((s) => (
                  <tr key={s.session_id} className="hover:bg-slate-50/80">
                    <td className="py-3 px-4 font-semibold text-slate-900">{s.filename}</td>
                    <td className="py-3 px-4 font-mono text-slate-600">{s.file_format}</td>
                    <td className="py-3 px-4 text-slate-700 tabular-nums">
                      {s.row_count.toLocaleString()}
                    </td>
                    <td className="py-3 px-4 tabular-nums">
                      {s.quality_score_after !== null ? (
                        <span className="font-semibold text-emerald-700">{s.quality_score_after.toFixed(1)}</span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={s.status} />
                    </td>
                    <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                      <Link
                        href={`/pipeline?session=${s.session_id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-semibold"
                      >
                        <span>Open</span>
                        <ArrowUpRight className="w-3 h-3" />
                      </Link>
                      {s.has_cleaned && (
                        <a
                          href={`${API_BASE}/pipeline/${s.session_id}/download?format=csv`}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-violet-200 bg-violet-50 text-violet-800 font-semibold"
                        >
                          <Download className="w-3 h-3" />
                          <span>CSV</span>
                        </a>
                      )}
                      <button
                        type="button"
                        disabled={deletingId === s.session_id}
                        onClick={() => handleDelete(s.session_id)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 disabled:opacity-40"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </td>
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

export default function UserDashboardPage() {
  return (
    <AuthGuard>
      <UserDashboardContent />
    </AuthGuard>
  )
}

