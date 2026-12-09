'use client'

import React, { useState } from 'react'
import {
  Download,
  RotateCcw,
  FileJson,
  FileSpreadsheet,
  CheckCircle2,
  AlertTriangle,
  BarChart3,
  Radar,
  ClipboardList,
} from 'lucide-react'
import { ExecutionLog } from '@/components/ExecutionLog'
import { QualityScoreGauge, BeforeAfterComparison, DataHealthRadar } from '@/components/charts'
import { SectionCard, StatusBadge, NoticeBanner } from '@/components/ui/Primitives'

interface VerificationAuditPanelProps {
  sessionId: string | null
  isDemoMode: boolean
  executionData: any
  validationResult: any
  analysisData: any
  rollingBack: boolean
  onRollback: () => void
  onExport: (format: 'csv' | 'parquet' | 'xlsx' | 'json') => void
  onDownloadAudit: (format: 'json' | 'csv') => void
}

export function VerificationAuditPanel({
  sessionId,
  isDemoMode,
  executionData,
  validationResult,
  analysisData,
  rollingBack,
  onRollback,
  onExport,
  onDownloadAudit,
}: VerificationAuditPanelProps) {
  const [vizTab, setVizTab] = useState<'comparison' | 'radar' | 'logs'>('comparison')

  if (!executionData) {
    return (
      <SectionCard
        title="Verification & Audit Workspace"
        subtitle="Run approved deterministic transformations first to inspect before/after comparisons, quality dimensions, and exportable artifacts."
      >
        <p className="text-xs text-slate-600">
          No cleaned artifact has been materialized in this run yet.
        </p>
      </SectionCard>
    )
  }

  const metricsBefore = validationResult?.metrics_before || {
    row_count: analysisData?.profiler?.meta?.rows ?? 0,
    column_count: analysisData?.profiler?.meta?.columns ?? 0,
    total_missing: 0,
    missing_pct: 0,
    columns_with_nulls: 0,
    duplicate_rows: analysisData?.profiler?.duplicates?.duplicate_row_count ?? 0,
    duplicate_pct: analysisData?.profiler?.duplicates?.duplicate_row_pct ?? 0,
    outlier_count: 0,
    quality_score: 0,
  }
  const metricsAfter = validationResult?.metrics_after || metricsBefore
  const scoreBefore = metricsBefore?.quality_score ?? validationResult?.score_before ?? 0
  const scoreAfter = metricsAfter?.quality_score ?? validationResult?.score_after ?? scoreBefore
  const scoreDelta = Number((scoreAfter - scoreBefore).toFixed(1))

  const diff = validationResult?.diff_summary || {}
  const rowsBefore = diff.rows_before ?? metricsBefore.row_count ?? 0
  const rowsAfter =
    diff.rows_after ??
    metricsAfter.row_count ??
    executionData?.total_rows_after ??
    executionData?.rows_after ??
    rowsBefore
  const rowDelta = diff.row_delta ?? rowsAfter - rowsBefore
  const rowsRemoved = diff.rows_removed ?? Math.max(0, rowsBefore - rowsAfter)
  const rowsAdded = diff.rows_added ?? Math.max(0, rowsAfter - rowsBefore)
  const rowsModified = diff.rows_modified ?? 0

  const schemaDiffs: Array<{ column: string; change: string; before: string; after: string }> =
    diff.schema_diffs || [
      ...(diff.columns_removed || []).map((c: string) => ({
        column: c,
        change: 'Dropped column',
        before: 'present',
        after: 'removed',
      })),
      ...(diff.columns_added || []).map((c: string) => ({
        column: c,
        change: 'Added column',
        before: 'absent',
        after: 'present',
      })),
      ...(diff.dtype_changes || []).map((d: any) => ({
        column: d.column,
        change: 'Type conversion',
        before: d.before || 'unknown',
        after: d.after || 'unknown',
      })),
    ]

  const dimBefore = validationResult?.dimensions_before || {}
  const dimAfter = validationResult?.dimensions_after || {}
  const dimensionNames = ['Completeness', 'Uniqueness', 'Validity', 'Consistency', 'Integrity']
  const totalRows = rowsBefore || 1

  const execLogs: any[] = executionData?.log_entries || executionData?.logs || []

  return (
    <div className="space-y-6">
      {isDemoMode && (
        <NoticeBanner
          variant="warning"
          title="Synthetic Demo Preview"
          message="These comparison figures come from the synthetic demo benchmark rather than an uploaded production dataset. Upload your own file to export cleaned artifacts and JSON/CSV audit logs."
        />
      )}

      {/* Top Verification KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Quality Score</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900 tabular-nums">{scoreBefore.toFixed(1)}</span>
            <span className="text-slate-400">→</span>
            <span className="text-2xl font-bold text-violet-700 tabular-nums">{scoreAfter.toFixed(1)}</span>
            <StatusBadge variant={scoreDelta >= 0 ? 'success' : 'warning'}>
              {scoreDelta >= 0 ? `+${scoreDelta}` : `${scoreDelta}`}
            </StatusBadge>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Row Count Delta</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900 tabular-nums">{rowsBefore.toLocaleString()}</span>
            <span className="text-slate-400">→</span>
            <span className="text-2xl font-bold text-slate-900 tabular-nums">{rowsAfter.toLocaleString()}</span>
            <StatusBadge variant={rowDelta < 0 ? 'warning' : 'neutral'}>
              {rowDelta > 0 ? `+${rowDelta}` : rowDelta}
            </StatusBadge>
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Removed: {rowsRemoved} · Added: {rowsAdded} · Modified cells/rows: {rowsModified}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Schema Changes</div>
          <div className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">{schemaDiffs.length}</div>
          <div className="text-[11px] text-slate-500 mt-1">
            {schemaDiffs.length === 0 ? 'No columns added, dropped, or cast' : `${schemaDiffs.length} column definition update(s)`}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Original Source Status</div>
          <div className="mt-2 flex items-center gap-2 text-xs font-semibold text-emerald-700">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>Preserved Unchanged</span>
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Transactional copy materialized for export.</div>
        </div>
      </div>

      {/* 5-Dimension Quality Breakdown + Formula */}
      <SectionCard
        title="5-Dimension Quality Breakdown"
        subtitle={
          validationResult?.score_formula ||
          'Weighted composite (0–100): 25% Missingness + 15% Uniqueness + 20% Schema Validity + 15% Anomaly Control + 25% Retention Completeness.'
        }
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {dimensionNames.map((dim) => {
            const key = dim.toLowerCase()
            const b = dimBefore[key] ?? dimBefore[dim] ?? null
            const a = dimAfter[key] ?? dimAfter[dim] ?? null
            const delta = b !== null && a !== null ? Number((a - b).toFixed(1)) : null
            return (
              <div key={dim} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-xs font-semibold text-slate-700">{dim}</span>
                  {delta !== null && (
                    <span className={`text-[11px] font-bold ${delta >= 0 ? 'text-emerald-700' : 'text-amber-700'}`}>
                      {delta >= 0 ? `+${delta}` : delta}
                    </span>
                  )}
                </div>
                <div className="text-lg font-bold text-slate-900 tabular-nums">
                  {a !== null ? `${Number(a).toFixed(1)}%` : '—'}
                </div>
                <div className="text-[11px] text-slate-500">
                  Before: {b !== null ? `${Number(b).toFixed(1)}%` : '—'}
                </div>
              </div>
            )
          })}
        </div>

        {schemaDiffs.length > 0 && (
          <div className="mt-4 rounded-xl border border-slate-200 overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="py-2.5 px-3 font-semibold">Column</th>
                  <th className="py-2.5 px-3 font-semibold">Change</th>
                  <th className="py-2.5 px-3 font-semibold">Before</th>
                  <th className="py-2.5 px-3 font-semibold">After</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {schemaDiffs.map((s, idx) => (
                  <tr key={idx}>
                    <td className="py-2 px-3 font-mono font-semibold text-slate-900">{s.column}</td>
                    <td className="py-2 px-3 text-slate-700">{s.change}</td>
                    <td className="py-2 px-3 font-mono text-slate-500">{s.before ?? '—'}</td>
                    <td className="py-2 px-3 font-mono text-violet-700">{s.after ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>

      {/* Interactive Visualizations & Logs */}
      <SectionCard
        title="Comparison Diagnostics & Execution Trace"
        actions={
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { key: 'comparison', label: 'Before / After', icon: <BarChart3 className="w-3.5 h-3.5" /> },
              { key: 'radar', label: 'Health Radar', icon: <Radar className="w-3.5 h-3.5" /> },
              { key: 'logs', label: 'Audit Log', icon: <ClipboardList className="w-3.5 h-3.5" /> },
            ].map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => setVizTab(t.key as any)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                  vizTab === t.key
                    ? 'bg-violet-700 text-white'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                {t.icon}
                <span>{t.label}</span>
              </button>
            ))}
          </div>
        }
      >
        {vizTab === 'comparison' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <QualityScoreGauge scoreBefore={scoreBefore} scoreAfter={scoreAfter} />
            <div className="lg:col-span-2">
              <BeforeAfterComparison before={metricsBefore} after={metricsAfter} />
            </div>
          </div>
        )}

        {vizTab === 'radar' && <DataHealthRadar before={metricsBefore} after={metricsAfter} totalRows={totalRows} />}

        {vizTab === 'logs' && <ExecutionLog logs={execLogs} />}
      </SectionCard>

      {/* Export & Rollback Bar */}
      <SectionCard
        title="Export Cleaned Dataset & Audit History"
        subtitle="Download verified artifacts or roll back the cleaned state while keeping original records safe"
      >
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2">
            {(['csv', 'xlsx', 'json', 'parquet'] as const).map((fmt) => (
              <button
                key={fmt}
                type="button"
                disabled={isDemoMode || !sessionId}
                onClick={() => onExport(fmt)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:bg-slate-200 disabled:text-slate-500 text-white text-xs font-semibold transition-colors"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Export {fmt.toUpperCase()}</span>
              </button>
            ))}

            <button
              type="button"
              disabled={isDemoMode || !sessionId}
              onClick={() => onDownloadAudit('json')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 text-slate-800 text-xs font-semibold"
            >
              <FileJson className="w-3.5 h-3.5 text-violet-700" />
              <span>Audit JSON</span>
            </button>
            <button
              type="button"
              disabled={isDemoMode || !sessionId}
              onClick={() => onDownloadAudit('csv')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-50 text-slate-800 text-xs font-semibold"
            >
              <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-700" />
              <span>Audit CSV</span>
            </button>
          </div>

          {!isDemoMode && sessionId && (
            <button
              type="button"
              onClick={onRollback}
              disabled={rollingBack}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition-colors disabled:opacity-50"
            >
              {rollingBack ? (
                <AlertTriangle className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <RotateCcw className="w-3.5 h-3.5" />
              )}
              <span>{rollingBack ? 'Rolling Back...' : 'Rollback Execution'}</span>
            </button>
          )}
        </div>
      </SectionCard>
    </div>
  )
}
