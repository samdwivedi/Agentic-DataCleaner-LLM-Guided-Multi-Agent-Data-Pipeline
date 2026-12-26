'use client'

import React, { useState, useEffect, useCallback } from 'react'
import Link from 'next/link'
import { ArrowUpRight, Download, Plus, TrendingUp, RefreshCw, Search, Trash2 } from 'lucide-react'
import { AppIcon } from '@/components/branding'
import {
  API_BASE,
  PipelineSessionSummary,
  WorkspaceSessionsResponse,
  deletePipelineSession,
  fetchWorkspaceSessions,
} from '@/lib/api'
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

function OverviewWorkspaceContent() {
  const [data, setData] = useState<WorkspaceSessionsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')

  const loadWorkspace = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)
      const res = await fetchWorkspaceSessions(50)
      setData(res)
    } catch (err: any) {
      setError(err?.message || 'Unable to connect to backend workspace API.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadWorkspace()
  }, [loadWorkspace])

  const handleDelete = async (sessionId: string) => {
    try {
      await deletePipelineSession(sessionId)
      await loadWorkspace()
    } catch (err: any) {
      setError(err?.message || 'Failed to delete session.')
    }
  }

  const sessions: PipelineSessionSummary[] = data?.sessions ?? []
  const summary = data?.summary ?? {
    total_datasets: 0,
    cleaned_datasets: 0,
    pending_reviews: 0,
    average_quality_score: null,
  }

  const filtered = sessions.filter((s) => {
    const matchesSearch = s.filename.toLowerCase().includes(searchQuery.toLowerCase())
    const matchesStatus =
      statusFilter === 'all' ||
      (statusFilter === 'cleaned' && s.has_cleaned) ||
      (statusFilter === 'pending' && ['analyzed', 'strategy_ready', 'validated'].includes(s.status))
    return matchesSearch && matchesStatus
  })

  return (
    <PageContainer>
      <PageHeader
        eyebrow="Workspace"
        title="Overview Dashboard"
        description="Monitor ingested datasets, pending strategy reviews, quality score progression, and audit history from persistent backend storage."
        actions={
          <>
            <button
              onClick={loadWorkspace}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700"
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
          </>
        }
      />

      {error && (
        <div className="mb-6">
          <NoticeBanner
            variant="error"
            title="Workspace API Unavailable"
            message={error}
            onDismiss={() => setError(null)}
          />
        </div>
      )}

      {/* Summary KPI Cards (100% Real Backend Metrics) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-500">Total Datasets</span>
            <AppIcon name="datasets" size="sm" className="text-violet-700" />
          </div>
          {loading ? (
            <SkeletonBlock className="h-7 w-16" />
          ) : (
            <p className="text-2xl font-bold text-slate-900">{summary.total_datasets}</p>
          )}
          <p className="text-[11px] text-slate-500 mt-1">Stored sessions in database</p>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-500">Cleaned & Verified</span>
            <AppIcon name="validation" size="sm" className="text-emerald-600" />
          </div>
          {loading ? (
            <SkeletonBlock className="h-7 w-16" />
          ) : (
            <p className="text-2xl font-bold text-slate-900">{summary.cleaned_datasets}</p>
          )}
          <p className="text-[11px] text-slate-500 mt-1">Completed deterministic runs</p>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-500">Avg. Quality Score</span>
            <TrendingUp className="w-4 h-4 text-violet-700" />
          </div>
          {loading ? (
            <SkeletonBlock className="h-7 w-20" />
          ) : (
            <p className="text-2xl font-bold text-slate-900">
              {summary.average_quality_score !== null ? `${summary.average_quality_score}%` : '—'}
            </p>
          )}
          <p className="text-[11px] text-slate-500 mt-1">Across verified datasets</p>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-500">Pending Reviews</span>
            <AppIcon name="pending" size="sm" className="text-amber-600" />
          </div>
          {loading ? (
            <SkeletonBlock className="h-7 w-16" />
          ) : (
            <p className="text-2xl font-bold text-slate-900">{summary.pending_reviews}</p>
          )}
          <p className="text-[11px] text-slate-500 mt-1">Awaiting human approval</p>
        </div>
      </div>

      {/* Recent Datasets Table */}
      <SectionCard
        title="Recent Datasets & Cleaning Jobs"
        subtitle="Click any session to inspect profiling diagnostics, approve strategies, or download cleaned exports."
        icon={<AppIcon name="overview" size="sm" />}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search datasets..."
                className="pl-8 pr-3 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-900 placeholder-slate-400 focus:outline-none focus:border-violet-500"
              />
            </div>
            {(['all', 'cleaned', 'pending'] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setStatusFilter(tab)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold capitalize transition-colors ${statusFilter === tab
                    ? 'bg-violet-50 text-violet-800 border border-violet-200'
                    : 'text-slate-600 hover:bg-slate-100'
                  }`}
              >
                {tab}
              </button>
            ))}
          </div>
        }
      >
        {loading ? (
          <div className="space-y-3">
            <SkeletonBlock className="h-10 w-full" />
            <SkeletonBlock className="h-10 w-full" />
            <SkeletonBlock className="h-10 w-full" />
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            illustration={sessions.length === 0 ? 'empty_datasets' : 'no_search_results'}
            title={sessions.length === 0 ? 'No datasets uploaded yet' : 'No matching datasets'}
            description={
              sessions.length === 0
                ? 'Upload a CSV, Excel (.xlsx/.xls), or JSON dataset to start automated profiling and deterministic cleaning.'
                : 'Adjust your search query or status filter to view stored sessions.'
            }
            action={
              <div className="flex items-center gap-3">
                <Link
                  href="/pipeline"
                  className="px-4 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
                >
                  Upload Dataset
                </Link>
              </div>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-500 uppercase tracking-wider text-[11px]">
                <tr>
                  <th className="py-3 px-4 font-semibold">Dataset Name</th>
                  <th className="py-3 px-4 font-semibold">Format</th>
                  <th className="py-3 px-4 font-semibold">Rows</th>
                  <th className="py-3 px-4 font-semibold">Quality Score</th>
                  <th className="py-3 px-4 font-semibold">Last Processed</th>
                  <th className="py-3 px-4 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((item) => (
                  <tr key={item.session_id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4 font-semibold text-slate-900">
                      <Link
                        href={`/pipeline?session=${item.session_id}`}
                        className="hover:text-violet-700 transition-colors"
                      >
                        {item.filename}
                      </Link>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 font-mono text-[11px] text-slate-700">
                        {item.file_format}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-slate-700">
                      {item.row_count.toLocaleString()} × {item.column_count}
                    </td>
                    <td className="py-3.5 px-4">
                      {item.quality_score_after !== null ? (
                        <div className="flex items-center gap-1.5">
                          <span className="font-bold text-slate-900">{item.quality_score_after.toFixed(1)}%</span>
                          {item.quality_score_before !== null && (
                            <span className="text-[11px] text-slate-400">
                              (from {item.quality_score_before.toFixed(1)}%)
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-slate-400">Not scored</span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-slate-500">
                      {item.updated_at ? new Date(item.updated_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-3.5 px-4">
                      <StatusBadge status={item.status} />
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {item.has_cleaned && (
                          <a
                            href={`${API_BASE}/pipeline/${item.session_id}/download?format=csv`}
                            title="Download Cleaned CSV"
                            className="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700"
                          >
                            <Download className="w-3.5 h-3.5" />
                          </a>
                        )}
                        <Link
                          href={`/pipeline?session=${item.session_id}`}
                          title="Open in Pipeline"
                          className="p-1.5 rounded-lg bg-violet-50 hover:bg-violet-100 text-violet-700 border border-violet-200"
                        >
                          <ArrowUpRight className="w-3.5 h-3.5" />
                        </Link>
                        <button
                          onClick={() => handleDelete(item.session_id)}
                          title="Delete Session"
                          className="p-1.5 rounded-lg hover:bg-rose-50 text-slate-400 hover:text-rose-600 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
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

export default function OverviewPage() {
  return (
    <AuthGuard>
      <OverviewWorkspaceContent />
    </AuthGuard>
  )
}

