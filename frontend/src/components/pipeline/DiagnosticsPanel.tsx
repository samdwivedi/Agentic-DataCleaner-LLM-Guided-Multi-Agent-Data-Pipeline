'use client'

import React, { useState } from 'react'
import {
  BarChart3,
  Grid3X3,
  Columns3,
  AlertTriangle,
  ShieldCheck,
  GitBranch,
  Eye,
  X,
} from 'lucide-react'
import { fetchDatasetPreview } from '@/lib/api'
import { DatasetOverview, MissingnessHeatmap, ColumnProfileCharts, AnomalyChart } from '@/components/charts'
import { NoticeBanner, SectionCard } from '@/components/ui/Primitives'

interface DiagnosticsPanelProps {
  sessionId: string | null
  isDemoMode: boolean
  analysisData: any
  deepDiagnostics: any
  onQueueAction?: (action: {
    column: string
    action: string
    reason: string
    confidence: number
    parameters?: Record<string, any>
  }) => void
}

type TabKey = 'overview' | 'missing' | 'distributions' | 'anomalies' | 'schema' | 'relationships'

export function DiagnosticsPanel({
  sessionId,
  isDemoMode,
  analysisData,
  deepDiagnostics,
  onQueueAction,
}: DiagnosticsPanelProps) {
  const [activeTab, setActiveTab] = useState<TabKey>('overview')
  const [inspectorModal, setInspectorModal] = useState<{
    title: string
    columns: string[]
    rows: Array<Record<string, any>>
    loading: boolean
  } | null>(null)

  const profiler = analysisData?.profiler || {}
  const provenance = profiler.metrics_provenance
  const meta = profiler.meta || {}
  const columns = profiler.columns || []
  const duplicates = profiler.duplicates || { duplicate_row_count: 0, duplicate_row_pct: 0, has_duplicates: false }
  const anomaly = analysisData?.anomaly || {}
  const schemaReport = analysisData?.schema || {}

  const missingDiag = deepDiagnostics?.missingness
  const anomalyDiag = deepDiagnostics?.anomalies || []
  const relationships = deepDiagnostics?.relationships || []
  const histograms = deepDiagnostics?.histograms || {}

  const openRecordInspector = async (column: string, filter?: 'missing' | 'outliers') => {
    if (!sessionId || isDemoMode) return
    setInspectorModal({
      title: `Inspecting ${filter || 'all'} records for "${column}"`,
      columns: [],
      rows: [],
      loading: true,
    })
    try {
      const res = await fetchDatasetPreview(sessionId, {
        source: 'original',
        limit: 30,
        column,
        filter,
      })
      setInspectorModal({
        title: `Records matching ${filter || 'all'} in "${column}" (${res.total_rows} total)`,
        columns: res.columns,
        rows: res.rows,
        loading: false,
      })
    } catch {
      setInspectorModal(null)
    }
  }

  const tabs: Array<{ key: TabKey; label: string; icon: React.ReactNode }> = [
    { key: 'overview', label: 'Overview', icon: <BarChart3 className="w-3.5 h-3.5" /> },
    { key: 'missing', label: 'Missing Data', icon: <Grid3X3 className="w-3.5 h-3.5" /> },
    { key: 'distributions', label: 'Distributions', icon: <Columns3 className="w-3.5 h-3.5" /> },
    { key: 'anomalies', label: 'Anomalies', icon: <AlertTriangle className="w-3.5 h-3.5" /> },
    { key: 'schema', label: 'Schema', icon: <ShieldCheck className="w-3.5 h-3.5" /> },
    { key: 'relationships', label: 'Relationships', icon: <GitBranch className="w-3.5 h-3.5" /> },
  ]

  return (
    <SectionCard
      title="Statistical Intelligence & Diagnostics"
      subtitle="Deterministic column profiling, missingness patterns, multi-method anomalies, schema rules, and numeric correlations."
      icon={<BarChart3 className="w-4 h-4" />}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {provenance && (
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                provenance.mode === 'exact_full_scan'
                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                  : 'bg-amber-50 text-amber-800 border-amber-200'
              }`}
            >
              {provenance.mode === 'exact_full_scan'
                ? `Exact Full Scan (${Number(provenance.total_rows_scanned || 0).toLocaleString()} rows)`
                : `Chunked + Sample (${Number(provenance.sample_size || 0).toLocaleString()} / ${Number(
                    provenance.total_rows_scanned || 0
                  ).toLocaleString()} rows)`}
            </span>
          )}
          <div className="flex flex-wrap gap-1 p-1 rounded-lg bg-slate-100 border border-slate-200/70">
            {tabs.map((t) => (
              <button
                key={t.key}
                onClick={() => setActiveTab(t.key)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-semibold transition-all ${
                  activeTab === t.key
                    ? 'bg-white text-violet-800 shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.icon}
                <span>{t.label}</span>
              </button>
            ))}
          </div>
        </div>
      }
    >
      {provenance && provenance.mode !== 'exact_full_scan' && (
        <div className="mb-4">
          <NoticeBanner
            variant="warning"
            title="Exact vs. Sampled Metric Disclosure"
            message={`${
              provenance.limitations ||
              `Row counts, missingness, duplicates, means, and variances are 100% exact; quantiles, outliers, and histograms use a quantized sketch / ${Number(
                provenance.sample_size || 0
              ).toLocaleString()}-row reservoir sample.`
            }${
              provenance.quantization?.enabled
                ? ` Chunk quantisation active: ${provenance.quantization.memory_reduction_pct ?? 0}% working RAM reduction (${provenance.quantization.memory_saved_mb ?? 0} MB saved).`
                : ''
            }`}
          />
        </div>
      )}
      {activeTab === 'overview' && meta.row_count !== undefined && (
        <DatasetOverview meta={meta} duplicates={duplicates} />
      )}

      {activeTab === 'missing' && (
        <div className="space-y-6">
          <MissingnessHeatmap
            columns={columns.map((c: any) => ({
              name: c.name,
              missing_pct: c.missing_pct,
              missing_count: c.missing_count,
              row_count: c.row_count,
            }))}
          />

          {missingDiag && (
            <>
              <NoticeBanner
                variant="info"
                title={missingDiag.pattern_assessment?.classification || 'Missingness Pattern'}
                message={`${missingDiag.pattern_assessment?.summary || ''} (${missingDiag.pattern_assessment?.caveat || ''})`}
              />

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {/* Per-column recommendations & record inspector */}
                <div className="border border-slate-200 rounded-xl overflow-hidden">
                  <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-800">
                    Column Missingness & Recommended Handling
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500 text-[10px] uppercase">
                        <tr>
                          <th className="py-2 px-3">Column</th>
                          <th className="py-2 px-3">Missing</th>
                          <th className="py-2 px-3">Suggestion</th>
                          {!isDemoMode && <th className="py-2 px-3 text-right">Records</th>}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(missingDiag.columns || []).map((mc: any) => (
                          <tr key={mc.column} className="hover:bg-slate-50">
                            <td className="py-2 px-3 font-mono font-semibold text-slate-900">{mc.column}</td>
                            <td className="py-2 px-3 font-mono">
                              {mc.missing_count} ({mc.missing_pct}%)
                            </td>
                            <td className="py-2 px-3 font-mono text-violet-700">{mc.recommended_handling}</td>
                            {!isDemoMode && (
                              <td className="py-2 px-3 text-right">
                                {mc.missing_count > 0 && (
                                  <button
                                    onClick={() => openRecordInspector(mc.column, 'missing')}
                                    className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-100 hover:bg-violet-50 text-slate-700 hover:text-violet-700 text-[11px] font-semibold"
                                  >
                                    <Eye className="w-3 h-3" />
                                    <span>Inspect</span>
                                  </button>
                                )}
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Row-level missingness & co-occurrence */}
                <div className="space-y-4">
                  <div className="border border-slate-200 rounded-xl overflow-hidden">
                    <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-800">
                      Missing Values by Row Distribution
                    </div>
                    <div className="p-3 space-y-2">
                      {(missingDiag.row_missing_distribution || []).map((r: any) => (
                        <div key={r.missing_columns_in_row} className="flex items-center justify-between text-xs">
                          <span className="text-slate-600">
                            {r.missing_columns_in_row} missing field(s) in row
                          </span>
                          <span className="font-mono font-semibold text-slate-900">
                            {r.row_count.toLocaleString()} rows ({r.row_pct}%)
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {missingDiag.co_occurrence && missingDiag.co_occurrence.length > 0 && (
                    <div className="border border-slate-200 rounded-xl overflow-hidden">
                      <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-800">
                        Missingness Co-occurrence & Correlation
                      </div>
                      <div className="p-3 space-y-2 text-xs">
                        {missingDiag.co_occurrence.slice(0, 5).map((co: any, idx: number) => (
                          <div key={idx} className="flex items-center justify-between">
                            <span className="font-mono text-slate-700">
                              {co.column_a} + {co.column_b}
                            </span>
                            <span className="font-mono text-amber-700 font-semibold">
                              {co.both_missing_count} rows ({co.both_missing_pct}%)
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === 'distributions' && (
        <div className="space-y-6">
          <ColumnProfileCharts columns={columns} />

          {Object.keys(histograms).length > 0 && (
            <div className="border border-slate-200 rounded-xl p-4">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 mb-3">
                Numeric Histogram Bins
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {Object.entries(histograms).map(([colName, bins]: [string, any]) => (
                  <div key={colName} className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
                    <div className="flex items-center justify-between mb-2">
                      <span className="font-mono text-xs font-bold text-slate-900">{colName}</span>
                      {!isDemoMode && (
                        <button
                          onClick={() => openRecordInspector(colName)}
                          className="text-[11px] font-semibold text-violet-700 hover:underline"
                        >
                          Inspect Records
                        </button>
                      )}
                    </div>
                    <div className="flex items-end gap-1 h-16">
                      {(() => {
                        const maxCount = Math.max(...bins.map((b: any) => b.count), 1)
                        return bins.map((b: any, idx: number) => (
                          <div key={idx} className="flex-1 flex flex-col items-center group relative">
                            <div
                              className="w-full bg-violet-500/80 hover:bg-violet-700 rounded-t transition-colors"
                              style={{ height: `${Math.max(4, Math.round((b.count / maxCount) * 56))}px` }}
                              title={`${b.label}: ${b.count}`}
                            />
                          </div>
                        ))
                      })()}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'anomalies' && (
        <div className="space-y-6">
          <NoticeBanner
            variant="warning"
            title="Statistical Outliers Are Not Automatically Errors"
            message="IQR, Z-score, and Robust MAD flag extreme observations for review. Never remove or cap legitimate domain observations without inspecting affected records."
          />

          <AnomalyChart
            columnReports={anomaly.column_reports || []}
            totalRows={meta.row_count || 0}
          />

          {anomalyDiag.length > 0 && (
            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px]">
                  <tr>
                    <th className="py-2.5 px-3">Column</th>
                    <th className="py-2.5 px-3">IQR / Z / Robust</th>
                    <th className="py-2.5 px-3">Expected Range</th>
                    <th className="py-2.5 px-3">Actual Min / Max</th>
                    <th className="py-2.5 px-3">Sample Outliers</th>
                    <th className="py-2.5 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {anomalyDiag.map((an: any) => (
                    <tr key={an.column} className="hover:bg-slate-50">
                      <td className="py-3 px-3 font-mono font-bold text-slate-900">{an.column}</td>
                      <td className="py-3 px-3 font-mono text-slate-700">
                        {an.iqr_outlier_count} / {an.zscore_outlier_count} / {an.robust_zscore_outlier_count}
                      </td>
                      <td className="py-3 px-3 font-mono text-emerald-700">{an.expected_range}</td>
                      <td className="py-3 px-3 font-mono text-slate-700">
                        {an.actual_min} .. {an.actual_max}
                      </td>
                      <td className="py-3 px-3 font-mono text-[11px] text-rose-700 max-w-[180px] truncate">
                        {(an.sample_values || []).slice(0, 4).join(', ')}
                      </td>
                      <td className="py-3 px-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {!isDemoMode && (
                            <button
                              onClick={() => openRecordInspector(an.column, 'outliers')}
                              className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-semibold"
                            >
                              Inspect
                            </button>
                          )}
                          {onQueueAction && (
                            <button
                              onClick={() =>
                                onQueueAction({
                                  column: an.column,
                                  action: 'cap_outliers',
                                  reason: `Cap outliers outside ${an.expected_range} (${an.combined_outlier_count} rows).`,
                                  confidence: 0.85,
                                })
                              }
                              className="px-2 py-1 rounded bg-violet-50 hover:bg-violet-100 text-violet-700 border border-violet-200 text-[11px] font-semibold"
                            >
                              Queue Cap
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'schema' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between text-xs p-3.5 rounded-lg bg-slate-50 border border-slate-200">
            <span>
              Schema Validation Status:{' '}
              <strong className={schemaReport.is_valid === false ? 'text-rose-700' : 'text-emerald-700'}>
                {schemaReport.is_valid === false ? 'Violations Detected' : 'Schema Baseline Valid'}
              </strong>
            </span>
            <span className="font-mono text-slate-500">
              {columns.length} columns checked
            </span>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px]">
                <tr>
                  <th className="py-2.5 px-3">Column</th>
                  <th className="py-2.5 px-3">Pandas Dtype</th>
                  <th className="py-2.5 px-3">Inferred Semantic Type</th>
                  <th className="py-2.5 px-3">Unique Count</th>
                  <th className="py-2.5 px-3">Missing %</th>
                  <th className="py-2.5 px-3">Min / Max</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {columns.map((c: any) => (
                  <tr key={c.name} className="hover:bg-slate-50">
                    <td className="py-2.5 px-3 font-mono font-semibold text-slate-900">{c.name}</td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">{c.dtype}</td>
                    <td className="py-2.5 px-3 font-mono text-violet-700">{c.inferred_type}</td>
                    <td className="py-2.5 px-3 font-mono">{c.unique_count}</td>
                    <td className="py-2.5 px-3 font-mono">{Number(c.missing_pct).toFixed(2)}%</td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">
                      {c.value_min ?? '—'} / {c.value_max ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'relationships' && (
        <div>
          {relationships.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500 bg-slate-50 rounded-xl border border-slate-200">
              Fewer than 2 numeric columns available for pairwise correlation analysis (or demo mode).
            </div>
          ) : (
            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px]">
                  <tr>
                    <th className="py-2.5 px-4">Feature A</th>
                    <th className="py-2.5 px-4">Feature B</th>
                    <th className="py-2.5 px-4">Pearson r</th>
                    <th className="py-2.5 px-4">Strength</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {relationships.map((rel: any, idx: number) => (
                    <tr key={idx} className="hover:bg-slate-50">
                      <td className="py-2.5 px-4 font-mono font-semibold text-slate-900">{rel.column_a}</td>
                      <td className="py-2.5 px-4 font-mono font-semibold text-slate-900">{rel.column_b}</td>
                      <td className="py-2.5 px-4 font-mono font-bold text-violet-700">{rel.pearson_r}</td>
                      <td className="py-2.5 px-4 capitalize text-slate-600">{rel.strength}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Record Inspector Modal */}
      {inspectorModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 rounded-2xl max-w-4xl w-full shadow-xl overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">{inspectorModal.title}</h3>
              <button
                onClick={() => setInspectorModal(null)}
                className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-500"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-4 max-h-[65vh] overflow-auto">
              {inspectorModal.loading ? (
                <p className="text-xs text-slate-500 py-8 text-center">Loading matching dataset records...</p>
              ) : inspectorModal.rows.length === 0 ? (
                <p className="text-xs text-slate-500 py-8 text-center">No matching rows found.</p>
              ) : (
                <table className="w-full text-left text-xs border border-slate-200">
                  <thead className="bg-slate-50 border-b border-slate-200 font-mono text-slate-600">
                    <tr>
                      <th className="py-2 px-2.5">#</th>
                      {inspectorModal.columns.map((col) => (
                        <th key={col} className="py-2 px-2.5 whitespace-nowrap">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {inspectorModal.rows.map((r, i) => (
                      <tr key={i} className="hover:bg-slate-50">
                        <td className="py-1.5 px-2.5 font-mono text-slate-400">{r.__row_index__}</td>
                        {inspectorModal.columns.map((col) => (
                          <td key={col} className="py-1.5 px-2.5 font-mono text-slate-700 whitespace-nowrap">
                            {r[col] === null || r[col] === undefined ? (
                              <span className="px-1 py-0.5 rounded bg-rose-50 text-rose-700 text-[10px]">NULL</span>
                            ) : (
                              String(r[col])
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}
    </SectionCard>
  )
}

