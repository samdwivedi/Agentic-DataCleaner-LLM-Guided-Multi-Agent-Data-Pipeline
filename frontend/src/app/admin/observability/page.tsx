'use client'

import React, { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import {
  Activity,
  AlertTriangle,
  Bell,
  CheckCircle2,
  Cpu,
  FlaskConical,
  GitBranch,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  TrendingUp,
  X,
} from 'lucide-react'
import { AppIcon } from '@/components/branding'
import {
  acknowledgeAdminAlert,
  fetchAdminEvaluations,
  fetchAdminObservabilitySummary,
  fetchAdminPipelineAuditTrail,
  fetchAdminStructuredLogs,
  fetchAdminTraceDetail,
  fetchAdminTraces,
  runAdminEvaluation,
  updateAdminAlertThresholds,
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

type TabKey =
  | 'system'
  | 'pipeline'
  | 'llm'
  | 'evaluation'
  | 'traces'
  | 'failures'
  | 'quality'
  | 'alerts'

const STAGE_LABELS: Record<string, string> = {
  file_ingestion: '1. File Ingestion',
  data_profiling: '2. Data Profiling',
  llm_reasoning: '3. LLM Reasoning',
  policy_validation: '4. Policy Validation',
  transformation_execution: '5. Transformation Execution',
  output_verification: '6. Output Verification',
  report_generation: '7. Report Generation',
}

export default function AdminObservabilityPage() {
  const { user, loading: authLoading, isAuthenticated, isAdmin } = useAuth()

  const [tab, setTab] = useState<TabKey>('system')
  const [windowHours, setWindowHours] = useState<number | null>(24)
  const [loading, setLoading] = useState(true)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [infoMsg, setInfoMsg] = useState<string | null>(null)

  const [summary, setSummary] = useState<any>(null)
  const [traces, setTraces] = useState<any[]>([])
  const [traceStatusFilter, setTraceStatusFilter] = useState<string>('')
  const [traceDetail, setTraceDetail] = useState<any>(null)
  const [evalRuns, setEvalRuns] = useState<any[]>([])
  const [runningEval, setRunningEval] = useState(false)
  const [auditData, setAuditData] = useState<any>(null)
  const [logs, setLogs] = useState<any[]>([])
  const [logSev, setLogSev] = useState<string>('')
  const [thresholdForm, setThresholdForm] = useState<Record<string, number>>({})
  const [savingThresholds, setSavingThresholds] = useState(false)

  const loadAll = useCallback(async () => {
    if (!isAdmin) return
    setLoading(true)
    setErrorMsg(null)
    try {
      const [sumRes, trRes, evRes, audRes, logRes] = await Promise.all([
        fetchAdminObservabilitySummary(windowHours),
        fetchAdminTraces({ limit: 50, status: traceStatusFilter || undefined, hours: windowHours }),
        fetchAdminEvaluations(20),
        fetchAdminPipelineAuditTrail(undefined, 100),
        fetchAdminStructuredLogs(100, logSev || undefined),
      ])
      setSummary(sumRes)
      setThresholdForm(sumRes.alert_thresholds || {})
      setTraces(trRes.traces || [])
      setEvalRuns(evRes.runs || [])
      setAuditData(audRes)
      setLogs(logRes.logs || [])
    } catch (err: any) {
      setErrorMsg(err?.message || 'Unable to load observability telemetry.')
    } finally {
      setLoading(false)
    }
  }, [isAdmin, windowHours, traceStatusFilter, logSev])

  useEffect(() => {
    if (!authLoading && isAdmin) {
      loadAll()
    } else if (!authLoading) {
      setLoading(false)
    }
  }, [authLoading, isAdmin, loadAll])

  const handleOpenTrace = async (traceId: string) => {
    setErrorMsg(null)
    try {
      const detail = await fetchAdminTraceDetail(traceId)
      setTraceDetail(detail)
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to inspect trace spans.')
    }
  }

  const handleRunEval = async (mode: 'deterministic_mock' | 'ollama_live') => {
    setRunningEval(true)
    setErrorMsg(null)
    setInfoMsg(null)
    try {
      const res = await runAdminEvaluation(mode)
      setInfoMsg(
        `Evaluation run ${res.run_id.slice(0, 8)} finished (${res.provider_mode}): Profiling F1=${res.metrics.profiling_f1}, LLM F1=${res.metrics.llm_recommendation_f1}, Transform Pass=${Math.round(res.metrics.transform_pass_rate * 100)}%.`
      )
      await loadAll()
    } catch (err: any) {
      setErrorMsg(err?.message || 'Evaluation run failed.')
    } finally {
      setRunningEval(false)
    }
  }

  const handleAckAlert = async (alertId: string) => {
    setErrorMsg(null)
    try {
      await acknowledgeAdminAlert(alertId)
      await loadAll()
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to acknowledge alert.')
    }
  }

  const handleSaveThresholds = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingThresholds(true)
    setErrorMsg(null)
    try {
      await updateAdminAlertThresholds(thresholdForm)
      setInfoMsg('Saved observability alerting thresholds and re-evaluated rules.')
      await loadAll()
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to update thresholds.')
    } finally {
      setSavingThresholds(false)
    }
  }

  if (authLoading) {
    return (
      <PageContainer className="py-10">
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
          <h1 className="text-lg font-bold text-slate-900">403 — Administrator Authorization Required</h1>
          <p className="text-xs text-slate-600 leading-relaxed">
            {isAuthenticated
              ? `Account ${user?.email} does not hold ADMIN privileges. System-wide AI observability, evaluations, and operational alerts are restricted to administrators.`
              : 'Sign in with an administrator account to access AI observability telemetry.'}
          </p>
          <div className="flex justify-center gap-2 pt-2">
            <Link href="/admin/login" className="px-4 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold">
              Admin Sign In
            </Link>
            <Link href="/dashboard" className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-semibold">
              User Dashboard
            </Link>
          </div>
        </div>
      </PageContainer>
    )
  }

  const sys = summary?.system || {}
  const api = sys.api || {}
  const pipe = summary?.pipeline || {}
  const llm = summary?.llm || {}
  const dq = summary?.data_quality || {}
  const failures = summary?.failures || {}
  const alerts: any[] = summary?.alerts || []
  const activeAlertsCount = alerts.filter((a) => a.status === 'active').length

  const tabs: Array<{ key: TabKey; label: string; icon: React.ReactNode }> = [
    { key: 'system', label: 'System Health', icon: <Cpu className="w-3.5 h-3.5" /> },
    { key: 'pipeline', label: 'Pipeline Metrics', icon: <AppIcon name="pipeline" size="xs" /> },
    { key: 'llm', label: 'LLM Performance', icon: <AppIcon name="model_config" size="xs" /> },
    { key: 'evaluation', label: 'Evaluations', icon: <FlaskConical className="w-3.5 h-3.5" /> },
    { key: 'traces', label: 'Job Traces', icon: <GitBranch className="w-3.5 h-3.5" /> },
    { key: 'failures', label: 'Failures & Logs', icon: <Terminal className="w-3.5 h-3.5" /> },
    { key: 'quality', label: 'Quality Trends', icon: <TrendingUp className="w-3.5 h-3.5" /> },
    {
      key: 'alerts',
      label: `Alerts & Audit (${activeAlertsCount})`,
      icon: <Bell className="w-3.5 h-3.5" />,
    },
  ]

  return (
    <PageContainer className="py-8 space-y-6">
      <PageHeader
        eyebrow="Administrator SRE & AI Observability"
        title="AI Evaluation & Production Telemetry"
        description="Live OpenTelemetry-compatible traces, structured error diagnostics, LLM token/latency metrics, automated ground-truth evaluations, and threshold alerts. Private dataset contents are never exposed."
        badge={
          <StatusBadge variant={activeAlertsCount > 0 ? 'warning' : 'success'}>
            {activeAlertsCount > 0 ? `${activeAlertsCount} Active Alert(s)` : 'All Thresholds Nominal'}
          </StatusBadge>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={windowHours === null ? 'all' : String(windowHours)}
              onChange={(e) => setWindowHours(e.target.value === 'all' ? null : Number(e.target.value))}
              className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700"
            >
              <option value="24">Last 24 Hours</option>
              <option value="168">Last 7 Days</option>
              <option value="720">Last 30 Days</option>
              <option value="all">All Recorded History</option>
            </select>
            <button
              type="button"
              onClick={loadAll}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
            <Link
              href="/admin/dashboard"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
            >
              <ShieldCheck className="w-3.5 h-3.5 text-violet-700" />
              <span>User Governance</span>
            </Link>
          </div>
        }
      />

      {errorMsg && <NoticeBanner variant="danger" title="Observability Error" message={errorMsg} />}
      {infoMsg && <NoticeBanner variant="info" title="Evaluation / Alert Update" message={infoMsg} />}

      {/* Tab Bar */}
      <div className="flex flex-wrap gap-1.5 p-1.5 rounded-xl bg-slate-100 border border-slate-200/80">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold transition-all ${
              tab === t.key ? 'bg-white text-violet-800 shadow-2xs border border-slate-200/70' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      {loading && !summary ? (
        <SkeletonBlock className="h-64" />
      ) : (
        <>
          {/* 1. System Health */}
          {tab === 'system' && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  {
                    label: 'CPU Utilization',
                    value: sys.cpu_utilization_pct !== null && sys.cpu_utilization_pct !== undefined ? `${sys.cpu_utilization_pct}%` : 'Unavailable',
                    sub: `${sys.cpu_count ?? 0} logical cores`,
                  },
                  {
                    label: 'Memory Load',
                    value: `${sys.memory_load_pct ?? 0}%`,
                    sub: `${sys.memory_available_mb ?? 0} / ${sys.memory_total_mb ?? 0} MB free`,
                  },
                  {
                    label: 'Disk Used / Free',
                    value: `${sys.disk_used_pct ?? 0}%`,
                    sub: `${sys.disk_free_gb ?? 0} GB free of ${sys.disk_total_gb ?? 0} GB`,
                  },
                  {
                    label: 'API Latency (p50 / p95)',
                    value: `${api.latency_p50_ms ?? 0} / ${api.latency_p95_ms ?? 0} ms`,
                    sub: `${api.requests_per_min ?? 0} req/min · 5xx rate ${api.error_rate_pct ?? 0}%`,
                  },
                ].map((c) => (
                  <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{c.label}</p>
                    <p className="text-xl font-bold text-slate-900 mt-1">{c.value}</p>
                    <p className="text-xs text-slate-500 mt-1">{c.sub}</p>
                  </div>
                ))}
              </div>
              {sys.measurement_note && (
                <NoticeBanner variant="info" title="Live Telemetry Provenance" message={sys.measurement_note} />
              )}
            </div>
          )}

          {/* 2. Pipeline Execution Metrics */}
          {tab === 'pipeline' && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
                {[
                  { label: 'Total Sessions', value: pipe.total_sessions ?? 0 },
                  {
                    label: 'Upload Success Rate',
                    value: pipe.upload_success_rate_pct !== null && pipe.upload_success_rate_pct !== undefined ? `${pipe.upload_success_rate_pct}%` : 'No uploads yet',
                  },
                  {
                    label: 'Traced Job Success',
                    value: pipe.job_success_rate_pct !== null && pipe.job_success_rate_pct !== undefined ? `${pipe.job_success_rate_pct}%` : 'No jobs yet',
                  },
                  { label: 'Failed / Cancelled', value: `${pipe.jobs_failed ?? 0} / ${pipe.jobs_cancelled ?? 0}` },
                  {
                    label: 'Avg Traced Duration',
                    value: pipe.avg_job_duration_ms !== null && pipe.avg_job_duration_ms !== undefined ? `${pipe.avg_job_duration_ms} ms` : '—',
                  },
                ].map((m) => (
                  <div key={m.label} className="rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{m.label}</p>
                    <p className="text-lg font-bold text-slate-900 mt-1">{m.value}</p>
                  </div>
                ))}
              </div>

              <SectionCard title="Stage-Level Execution Latency Breakdown" subtitle="Measured directly from durable W3C PipelineSpan instrumentation." icon={<Activity className="w-4 h-4" />}>
                {(pipe.stage_breakdown || []).length === 0 ? (
                  <p className="text-xs text-slate-500 py-4">No pipeline spans recorded in the selected time window.</p>
                ) : (
                  <div className="overflow-x-auto border border-slate-200 rounded-xl">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px]">
                        <tr>
                          <th className="py-2.5 px-3">Pipeline Stage</th>
                          <th className="py-2.5 px-3">Invocations</th>
                          <th className="py-2.5 px-3">Average Latency</th>
                          <th className="py-2.5 px-3">Max Latency</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {(pipe.stage_breakdown || []).map((st: any) => (
                          <tr key={st.stage}>
                            <td className="py-2.5 px-3 font-semibold text-slate-900">
                              {STAGE_LABELS[st.stage] || st.stage}
                            </td>
                            <td className="py-2.5 px-3 font-mono">{st.count}</td>
                            <td className="py-2.5 px-3 font-mono">{st.avg_ms} ms</td>
                            <td className="py-2.5 px-3 font-mono text-violet-800 font-semibold">{st.max_ms} ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SectionCard>
            </div>
          )}

          {/* 3. LLM Performance */}
          {tab === 'llm' && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  { label: 'Total Calls', value: llm.total_invocations ?? 0, sub: `Retries: ${llm.retry_count ?? 0}` },
                  {
                    label: 'Error / Schema Fail',
                    value: `${llm.error_count ?? 0} / ${llm.structured_validation_failures ?? 0}`,
                    sub: `Error rate ${llm.error_rate_pct ?? 0}%`,
                  },
                  {
                    label: 'Avg LLM Latency',
                    value: llm.avg_latency_ms !== null && llm.avg_latency_ms !== undefined ? `${llm.avg_latency_ms} ms` : '—',
                    sub: 'Per single provider call',
                  },
                  {
                    label: 'Measured Tokens (In / Out)',
                    value: `${(llm.prompt_tokens_measured ?? 0).toLocaleString()} / ${(llm.completion_tokens_measured ?? 0).toLocaleString()}`,
                    sub: `${llm.estimated_token_calls ?? 0} call(s) lacked counts`,
                  },
                ].map((c) => (
                  <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{c.label}</p>
                    <p className="text-lg font-bold text-slate-900 mt-1">{c.value}</p>
                    <p className="text-xs text-slate-500 mt-0.5">{c.sub}</p>
                  </div>
                ))}
              </div>
              {llm.token_measurement_note && (
                <NoticeBanner variant="info" title="Token Measurement Basis" message={llm.token_measurement_note} />
              )}
            </div>
          )}

          {/* 4. Automated Evaluation & Regression Suite */}
          {tab === 'evaluation' && (
            <SectionCard
              title="Automated Pipeline & LLM Evaluation Runs"
              subtitle="Versioned synthetic ground-truth benchmark suite scoring profiling, recommendation safety/accuracy, deterministic execution, and regressions."
              icon={<FlaskConical className="w-4 h-4" />}
              actions={
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={runningEval}
                    onClick={() => handleRunEval('deterministic_mock')}
                    className="px-3.5 py-1.5 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    {runningEval ? 'Running Suite...' : 'Run Deterministic Benchmark'}
                  </button>
                  <button
                    type="button"
                    disabled={runningEval}
                    onClick={() => handleRunEval('ollama_live')}
                    className="px-3.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-60 text-slate-800 text-xs font-semibold"
                  >
                    Run Live Ollama Eval
                  </button>
                </div>
              }
            >
              {evalRuns.length === 0 ? (
                <p className="text-xs text-slate-500 py-6">
                  No evaluation runs stored yet. Click &quot;Run Deterministic Benchmark&quot; or execute `scripts/run_evaluation.py` to generate your baseline.
                </p>
              ) : (
                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px]">
                      <tr>
                        <th className="py-2.5 px-3">Run / Mode</th>
                        <th className="py-2.5 px-3">Prompt / Model</th>
                        <th className="py-2.5 px-3">Profiling P / R / F1 / FPR</th>
                        <th className="py-2.5 px-3">LLM JSON / Halluc / F1</th>
                        <th className="py-2.5 px-3">Transform Pass</th>
                        <th className="py-2.5 px-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {evalRuns.map((r) => (
                        <tr key={r.run_id}>
                          <td className="py-2.5 px-3">
                            <div className="font-mono font-semibold text-slate-900">{r.run_id.slice(0, 8)}</div>
                            <div className="text-[11px] text-slate-500">{r.provider_mode}</div>
                          </td>
                          <td className="py-2.5 px-3 font-mono text-[11px]">
                            v{r.prompt_version} · {r.model_name}
                          </td>
                          <td className="py-2.5 px-3 font-mono">
                            {r.profiling_precision} / {r.profiling_recall} / <strong>{r.profiling_f1}</strong> / FPR {r.profiling_fpr}
                          </td>
                          <td className="py-2.5 px-3 font-mono">
                            {Math.round(r.llm_json_compliance_rate * 100)}% / {r.llm_hallucination_rate} / <strong>{r.llm_recommendation_f1}</strong>
                          </td>
                          <td className="py-2.5 px-3 font-mono font-semibold">
                            {Math.round(r.transform_pass_rate * 100)}%
                          </td>
                          <td className="py-2.5 px-3">
                            <StatusBadge variant={r.regression_detected ? 'danger' : 'success'}>
                              {r.regression_detected ? 'Regression' : 'Baseline OK'}
                            </StatusBadge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>
          )}

          {/* 5. Distributed Job Traces */}
          {tab === 'traces' && (
            <SectionCard
              title="End-to-End Pipeline Traces"
              subtitle="Click any trace to inspect stage-by-stage W3C span waterfall timings and audit proofs."
              icon={<GitBranch className="w-4 h-4" />}
              actions={
                <select
                  value={traceStatusFilter}
                  onChange={(e) => setTraceStatusFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700"
                >
                  <option value="">All Statuses</option>
                  <option value="ok">OK</option>
                  <option value="error">Error</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              }
            >
              {traces.length === 0 ? (
                <p className="text-xs text-slate-500 py-6">No pipeline job traces recorded in this window.</p>
              ) : (
                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px]">
                      <tr>
                        <th className="py-2.5 px-3">Trace ID</th>
                        <th className="py-2.5 px-3">Session</th>
                        <th className="py-2.5 px-3">Operation</th>
                        <th className="py-2.5 px-3">Status</th>
                        <th className="py-2.5 px-3">Duration</th>
                        <th className="py-2.5 px-3">Started</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {traces.map((t) => (
                        <tr
                          key={t.trace_id}
                          onClick={() => handleOpenTrace(t.trace_id)}
                          className="cursor-pointer hover:bg-violet-50/40"
                        >
                          <td className="py-2.5 px-3 font-mono text-violet-700 font-semibold">{t.trace_id.slice(0, 12)}…</td>
                          <td className="py-2.5 px-3 font-mono text-slate-600">{t.session_id ? t.session_id.slice(0, 8) : '—'}</td>
                          <td className="py-2.5 px-3 font-semibold text-slate-900">{t.operation_name}</td>
                          <td className="py-2.5 px-3">
                            <StatusBadge variant={t.status === 'ok' ? 'success' : t.status === 'error' ? 'danger' : 'warning'}>
                              {t.status}
                            </StatusBadge>
                          </td>
                          <td className="py-2.5 px-3 font-mono">{t.duration_ms ?? 0} ms</td>
                          <td className="py-2.5 px-3 text-slate-500">
                            {t.started_at ? new Date(t.started_at).toLocaleString() : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </SectionCard>
          )}

          {/* 6. Failure Analysis & Structured Logs */}
          {tab === 'failures' && (
            <div className="space-y-6">
              <SectionCard title="Failure Taxonomy Breakdown" subtitle="Aggregated failure categories across traced jobs and spans." icon={<ShieldAlert className="w-4 h-4" />}>
                {(failures.by_category || []).length === 0 ? (
                  <p className="text-xs text-slate-500 py-3">Zero pipeline or LLM failures recorded in this window.</p>
                ) : (
                  <div className="flex flex-wrap gap-3">
                    {(failures.by_category || []).map((c: any) => (
                      <div key={c.category} className="px-4 py-3 rounded-xl border border-rose-200 bg-rose-50/60">
                        <p className="text-[11px] font-mono font-bold text-rose-800">{c.category}</p>
                        <p className="text-lg font-bold text-rose-950">{c.count}</p>
                      </div>
                    ))}
                  </div>
                )}
              </SectionCard>

              <SectionCard
                title="Sanitized Structured Logs (`logs/agent.jsonl`)"
                subtitle="Correlated by request_id, trace_id, span_id, and job_id with secrets and raw row payloads redacted."
                icon={<Terminal className="w-4 h-4" />}
                actions={
                  <select
                    value={logSev}
                    onChange={(e) => setLogSev(e.target.value)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700"
                  >
                    <option value="">All Severities</option>
                    <option value="INFO">INFO</option>
                    <option value="WARNING">WARNING</option>
                    <option value="ERROR">ERROR</option>
                  </select>
                }
              >
                {logs.length === 0 ? (
                  <p className="text-xs text-slate-500 py-4">No structured logs matching current filter.</p>
                ) : (
                  <div className="overflow-x-auto border border-slate-200 rounded-xl max-h-96">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px] sticky top-0">
                        <tr>
                          <th className="py-2 px-3">Timestamp</th>
                          <th className="py-2 px-3">Severity</th>
                          <th className="py-2 px-3">Event / Trace</th>
                          <th className="py-2 px-3">Message</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {logs.map((l, idx) => (
                          <tr key={idx}>
                            <td className="py-2 px-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                              {l.timestamp ? new Date(l.timestamp).toLocaleTimeString() : '—'}
                            </td>
                            <td className="py-2 px-3">
                              <StatusBadge variant={l.severity === 'ERROR' ? 'danger' : l.severity === 'WARNING' ? 'warning' : 'neutral'}>
                                {l.severity}
                              </StatusBadge>
                            </td>
                            <td className="py-2 px-3 font-mono text-[11px] text-slate-700">
                              <div>{l.event_name}</div>
                              {l.trace_id && <div className="text-slate-400">trace:{l.trace_id.slice(0, 8)}</div>}
                            </td>
                            <td className="py-2 px-3 text-slate-800 max-w-md truncate" title={l.message}>
                              {l.message}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SectionCard>
            </div>
          )}

          {/* 7. Data Quality Trends */}
          {tab === 'quality' && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  { label: 'Issues Detected Total', value: dq.detected_issues_total ?? 0 },
                  {
                    label: 'Recommendation Acceptance',
                    value: dq.acceptance_rate_pct !== null && dq.acceptance_rate_pct !== undefined ? `${dq.acceptance_rate_pct}%` : '—',
                  },
                  {
                    label: 'Avg Quality Score (Before / After)',
                    value: `${dq.avg_quality_before ?? '—'} → ${dq.avg_quality_after ?? '—'}`,
                  },
                  { label: 'Rejected Recommendations', value: dq.recommendations_rejected ?? 0 },
                ].map((c) => (
                  <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{c.label}</p>
                    <p className="text-lg font-bold text-slate-900 mt-1">{c.value}</p>
                  </div>
                ))}
              </div>
              {dq.quality_disclaimer && (
                <NoticeBanner variant="warning" title="Quality Metric Scope" message={dq.quality_disclaimer} />
              )}
              <SectionCard title="Verified Before / After Quality Progression" subtitle="Aggregated quality scores without exposing row contents." icon={<TrendingUp className="w-4 h-4" />}>
                {(dq.trends || []).length === 0 ? (
                  <p className="text-xs text-slate-500 py-4">No completed quality verification reports in this window.</p>
                ) : (
                  <div className="overflow-x-auto border border-slate-200 rounded-xl">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px]">
                        <tr>
                          <th className="py-2 px-3">Session</th>
                          <th className="py-2 px-3">Before</th>
                          <th className="py-2 px-3">After</th>
                          <th className="py-2 px-3">Improvement</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {(dq.trends || []).map((pt: any, i: number) => (
                          <tr key={i}>
                            <td className="py-2 px-3 font-mono">{pt.session_id}</td>
                            <td className="py-2 px-3 font-mono">{pt.score_before}</td>
                            <td className="py-2 px-3 font-mono font-bold text-emerald-700">{pt.score_after}</td>
                            <td className="py-2 px-3 font-mono">{pt.improvement >= 0 ? `+${pt.improvement}` : pt.improvement}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </SectionCard>
            </div>
          )}

          {/* 8. Alerts, Thresholds & Tamper-Evident Audit Chain */}
          {tab === 'alerts' && (
            <div className="space-y-6">
              <SectionCard title="Operational Alerts" subtitle="Evaluated against live telemetry with deduplication and auto-resolution." icon={<Bell className="w-4 h-4" />}>
                {alerts.length === 0 ? (
                  <p className="text-xs text-slate-500 py-4">No alert incidents recorded.</p>
                ) : (
                  <div className="space-y-2.5">
                    {alerts.map((al) => (
                      <div
                        key={al.id}
                        className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-xl border ${
                          al.status === 'active'
                            ? 'bg-rose-50/70 border-rose-200'
                            : al.status === 'acknowledged'
                            ? 'bg-amber-50/50 border-amber-200'
                            : 'bg-slate-50 border-slate-200'
                        }`}
                      >
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            <StatusBadge variant={al.status === 'active' ? 'danger' : al.status === 'acknowledged' ? 'warning' : 'success'}>
                              {al.status}
                            </StatusBadge>
                            <span className="text-xs font-bold text-slate-900">{al.title}</span>
                          </div>
                          <p className="text-xs text-slate-600">{al.message}</p>
                        </div>
                        {al.status === 'active' && (
                          <button
                            type="button"
                            onClick={() => handleAckAlert(al.id)}
                            className="px-3 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-300 text-xs font-semibold text-slate-800 shrink-0"
                          >
                            Acknowledge
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </SectionCard>

              <SectionCard title="Configurable Alert Thresholds" subtitle="Adjust SLA bounds without code edits." icon={<AlertTriangle className="w-4 h-4" />}>
                <form onSubmit={handleSaveThresholds} className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {Object.entries(thresholdForm).map(([k, val]) => (
                    <label key={k} className="block space-y-1">
                      <span className="text-[10px] font-mono font-semibold text-slate-600 uppercase">{k}</span>
                      <input
                        type="number"
                        step="any"
                        value={val}
                        onChange={(e) => setThresholdForm((prev) => ({ ...prev, [k]: Number(e.target.value) }))}
                        className="w-full px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-mono text-slate-900"
                      />
                    </label>
                  ))}
                  <div className="col-span-full pt-2">
                    <button
                      type="submit"
                      disabled={savingThresholds}
                      className="px-4 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
                    >
                      {savingThresholds ? 'Saving...' : 'Save Alert Thresholds'}
                    </button>
                  </div>
                </form>
              </SectionCard>

              <SectionCard
                title="Hash-Chained Pipeline Audit Ledger"
                subtitle="Cryptographic SHA-256 chain verification over all dataset versioning, profiling, human approvals, executions, verifications, and rollbacks."
                icon={<ShieldCheck className="w-4 h-4" />}
                actions={
                  auditData?.chain_verification && (
                    <StatusBadge variant={auditData.chain_verification.valid ? 'success' : 'danger'}>
                      {auditData.chain_verification.valid
                        ? `Chain Intact (${auditData.chain_verification.records_checked} records)`
                        : 'Integrity Mismatch Detected'}
                    </StatusBadge>
                  )
                }
              >
                <div className="overflow-x-auto border border-slate-200 rounded-xl max-h-72">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px] sticky top-0">
                      <tr>
                        <th className="py-2 px-3">Seq</th>
                        <th className="py-2 px-3">Event</th>
                        <th className="py-2 px-3">Session</th>
                        <th className="py-2 px-3">Entry SHA-256</th>
                        <th className="py-2 px-3">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {(auditData?.records || []).map((rec: any) => (
                        <tr key={rec.record_id}>
                          <td className="py-2 px-3 font-mono">{rec.seq}</td>
                          <td className="py-2 px-3 font-mono font-semibold text-violet-800">{rec.event_name}</td>
                          <td className="py-2 px-3 font-mono text-slate-600">{rec.session_id?.slice(0, 8)}</td>
                          <td className="py-2 px-3 font-mono text-[11px] text-slate-500">{rec.entry_hash?.slice(0, 16)}…</td>
                          <td className="py-2 px-3 text-slate-500">
                            {rec.created_at ? new Date(rec.created_at).toLocaleString() : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </SectionCard>
            </div>
          )}
        </>
      )}

      {/* Trace Span Waterfall Modal */}
      {traceDetail && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-3xl rounded-2xl bg-white border border-slate-200 shadow-xl overflow-hidden max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 bg-slate-50">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Trace Waterfall · {traceDetail.trace?.trace_id?.slice(0, 16)}…
                </h3>
                <p className="text-[11px] text-slate-500">
                  Operation: {traceDetail.trace?.operation_name} · Total Duration: {traceDetail.trace?.duration_ms ?? 0} ms
                </p>
              </div>
              <button type="button" onClick={() => setTraceDetail(null)} className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 overflow-auto space-y-3">
              {(traceDetail.spans || []).length === 0 ? (
                <p className="text-xs text-slate-500">No child stage spans attached to this trace.</p>
              ) : (
                (traceDetail.spans || []).map((sp: any) => (
                  <div key={sp.span_id} className="p-3 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-900">
                        {STAGE_LABELS[sp.stage_name] || sp.stage_name}
                      </span>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-slate-600">{sp.duration_ms ?? 0} ms</span>
                        <StatusBadge variant={sp.status === 'ok' ? 'success' : sp.status === 'error' ? 'danger' : 'warning'}>
                          {sp.status}
                        </StatusBadge>
                      </div>
                    </div>
                    {sp.error_message && (
                      <p className="text-xs text-rose-700 font-mono">{sp.error_message}</p>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </PageContainer>
  )
}

