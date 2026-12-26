'use client'

import React, { useState } from 'react'
import {
  CheckCircle2,
  XCircle,
  Edit3,
  Save,
  Play,
  ShieldAlert,
  ShieldCheck,
  Eye,
  FlaskConical,
  AlertTriangle,
} from 'lucide-react'
import { AppIcon } from '@/components/branding'
import { SectionCard, StatusBadge, NoticeBanner } from '@/components/ui/Primitives'

export const ACTION_REGISTRY_OPTIONS: Array<{ value: string; label: string }> = [
  { value: 'median_imputation', label: 'median_imputation — Fill missing numerics with column median' },
  { value: 'mean_imputation', label: 'mean_imputation — Fill missing numerics with column mean' },
  { value: 'mode_imputation', label: 'mode_imputation — Fill missing values with most frequent value' },
  { value: 'constant_imputation', label: 'constant_imputation — Fill missing values with constant' },
  { value: 'clamp_outliers', label: 'clamp_outliers — Clamp extremes to statistical bounds' },
  { value: 'cap_outliers', label: 'cap_outliers — Cap outliers using IQR fences' },
  { value: 'drop_outliers', label: 'drop_outliers — Remove outlier rows beyond threshold' },
  { value: 'drop_rows', label: 'drop_rows — Drop rows with missing values in column' },
  { value: 'drop_column', label: 'drop_column — Remove unusable column' },
  { value: 'remove_duplicates', label: 'remove_duplicates — Deduplicate matching records' },
  { value: 'standardize_categories', label: 'standardize_categories — Normalize text/case categories' },
  { value: 'convert_datatype', label: 'convert_datatype — Cast column to target dtype' },
  { value: 'mask_pii', label: 'mask_pii — Hash/redact sensitive identifier values' },
  { value: 'none', label: 'none — Preserve without transformation' },
]

interface StrategyReviewPanelProps {
  sessionId: string | null
  isDemoMode: boolean
  loading: boolean
  executing: boolean
  actions: any[]
  selectedActionIndices: Set<number>
  validationData: any
  strategyStatus: string | null
  impactPreview: any
  previewLoading: boolean
  executionApproved: boolean
  onToggleAction: (idx: number) => void
  onSelectEligible: () => void
  onClearSelection: () => void
  onEditAction: (idx: number, updated: any) => void
  onPreviewImpact: () => void
  onApprovalChange: (approved: boolean) => void
  onExecute: () => void
  onInspectColumn?: (column: string) => void
}

export function StrategyReviewPanel({
  sessionId,
  isDemoMode,
  loading,
  executing,
  actions,
  selectedActionIndices,
  validationData,
  strategyStatus,
  impactPreview,
  previewLoading,
  executionApproved,
  onToggleAction,
  onSelectEligible,
  onClearSelection,
  onEditAction,
  onPreviewImpact,
  onApprovalChange,
  onExecute,
  onInspectColumn,
}: StrategyReviewPanelProps) {
  const [editingIndex, setEditingIndex] = useState<number | null>(null)
  const [draftAction, setDraftAction] = useState<string>('none')
  const [draftReason, setDraftReason] = useState<string>('')
  const [draftConstant, setDraftConstant] = useState<string>('')
  const [draftTargetType, setDraftTargetType] = useState<string>('float')

  const violations: any[] = validationData?.violations || []
  const errorViolations = violations.filter((v) => v.severity === 'error' || v.severity === 'blocked')

  const startEdit = (idx: number, act: any) => {
    setEditingIndex(idx)
    setDraftAction(act.action || 'none')
    setDraftReason(act.reason || '')
    setDraftConstant(String(act.parameters?.value ?? ''))
    setDraftTargetType(String(act.parameters?.target_dtype ?? act.parameters?.target_type ?? 'float'))
  }

  const commitEdit = (idx: number, original: any) => {
    const nextParams = { ...(original.parameters || {}) }
    if (draftAction === 'constant_imputation') {
      nextParams.value = draftConstant || 'Unknown'
    }
    if (draftAction === 'convert_datatype') {
      nextParams.target_dtype = draftTargetType || 'float'
      delete nextParams.target_type
    }
    onEditAction(idx, {
      ...original,
      action: draftAction,
      reason: draftReason,
      parameters: nextParams,
    })
    setEditingIndex(null)
  }

  if (loading) {
    return (
      <SectionCard title="LLM Strategy Formulation" subtitle="Analyzing profiling signals against allowlisted cleaning operations...">
        <div className="space-y-3 py-4">
          {[1, 2, 3].map((item) => (
            <div key={item} className="h-14 rounded-xl bg-slate-100 animate-pulse border border-slate-200" />
          ))}
        </div>
      </SectionCard>
    )
  }

  if (!actions || actions.length === 0) {
    return (
      <SectionCard title="Cleaning Strategy Review" subtitle="No transformations generated yet.">
        <p className="text-xs text-slate-600">
          Run statistical profiling and click <strong>Generate Cleaning Strategy</strong> to review explainable, allowlisted transformations.
        </p>
      </SectionCard>
    )
  }

  return (
    <div className="space-y-6">
      <NoticeBanner
        variant="info"
        title="Explainable Strategy + Deterministic Allowlist"
        message={
          strategyStatus
            ? `${strategyStatus} Heuristic confidence scores indicate profiling signal strength only—they are not guarantees. All code executes solely via pre-validated Pandas operations; arbitrary LLM code execution is blocked.`
            : 'Heuristic confidence scores indicate profiling signal strength only—they are not guarantees. Review each recommendation before approving deterministic execution.'
        }
      />

      <SectionCard
        title="Recommended Cleaning Actions"
        subtitle={`${actions.length} structured recommendation(s) generated · ${selectedActionIndices.size} approved for execution`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onSelectEligible}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold border border-violet-200 bg-violet-50 text-violet-800 hover:bg-violet-100 transition-colors"
            >
              Approve Eligible
            </button>
            <button
              type="button"
              onClick={onClearSelection}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 transition-colors"
            >
              Clear Selection
            </button>
            {!isDemoMode && sessionId && (
              <button
                type="button"
                onClick={onPreviewImpact}
                disabled={previewLoading || selectedActionIndices.size === 0}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 disabled:opacity-50 transition-colors"
              >
                <FlaskConical className="w-3.5 h-3.5 text-violet-700" />
                <span>{previewLoading ? 'Simulating...' : 'Simulate Impact'}</span>
              </button>
            )}
          </div>
        }
      >
        <div className="space-y-3">
          {actions.map((act, idx) => {
            const isSelected = selectedActionIndices.has(idx)
            const isEditing = editingIndex === idx
            const colViolations = violations.filter((v) => v.column === act.column)
            const hasBlockingViolation = colViolations.some((v) => v.severity === 'error' || v.severity === 'blocked')
            const confidencePct = Math.round((act.confidence ?? 0.5) * 100)

            return (
              <div
                key={`${act.column}-${idx}`}
                className={`rounded-xl border p-4 transition-colors ${
                  hasBlockingViolation
                    ? 'border-rose-200 bg-rose-50/40'
                    : isSelected
                    ? 'border-violet-300 bg-violet-50/20'
                    : 'border-slate-200 bg-white'
                }`}
              >
                <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
                  <div className="flex items-start gap-3 flex-1 min-w-0">
                    <input
                      type="checkbox"
                      aria-label={`Approve action for ${act.column}`}
                      checked={isSelected}
                      disabled={act.action === 'none' || hasBlockingViolation}
                      onChange={() => onToggleAction(idx)}
                      className="mt-1 h-4 w-4 rounded border-slate-300 text-violet-700 focus:ring-violet-600 cursor-pointer disabled:opacity-40"
                    />
                    <div className="flex-1 min-w-0 space-y-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-900 border border-slate-200">
                          {act.column}
                        </span>
                        <StatusBadge
                          variant={act.action === 'none' ? 'neutral' : hasBlockingViolation ? 'danger' : 'purple'}
                        >
                          {act.action}
                        </StatusBadge>
                        {isSelected ? (
                          <StatusBadge variant="success">Approved</StatusBadge>
                        ) : (
                          <StatusBadge variant="neutral">Pending Review</StatusBadge>
                        )}
                        <span className="text-[11px] font-medium text-slate-500">
                          Heuristic confidence: <strong className="text-slate-800">{confidencePct}%</strong>
                        </span>
                        {!isDemoMode && sessionId && onInspectColumn && act.column !== '__all__' && (
                          <button
                            type="button"
                            onClick={() => onInspectColumn(act.column)}
                            className="inline-flex items-center gap-1 text-[11px] font-semibold text-violet-700 hover:text-violet-900"
                          >
                            <Eye className="w-3 h-3" />
                            <span>Inspect rows</span>
                          </button>
                        )}
                      </div>

                      {!isEditing ? (
                        <div className="space-y-1.5">
                          <p className="text-xs text-slate-700 leading-relaxed">{act.reason}</p>
                          <div className="flex flex-wrap gap-3 text-[11px] text-slate-500">
                            {act.parameters && Object.keys(act.parameters).length > 0 && (
                              <span>
                                Parameters:{' '}
                                <code className="font-mono bg-slate-100 px-1.5 py-0.5 rounded text-slate-800">
                                  {JSON.stringify(act.parameters)}
                                </code>
                              </span>
                            )}
                            {act.affected_rows !== undefined && (
                              <span>Est. affected rows: <strong>{act.affected_rows}</strong></span>
                            )}
                          </div>
                          {colViolations.length > 0 && (
                            <div className="mt-2 space-y-1">
                              {colViolations.map((v, vIdx) => (
                                <div
                                  key={vIdx}
                                  className="flex items-start gap-1.5 text-[11px] font-medium text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5"
                                >
                                  <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                                  <span>
                                    <strong>[{v.code}]</strong> {v.message}
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      ) : (
                        <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-3 mt-2">
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <div>
                              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                                Allowlisted Action
                              </label>
                              <select
                                value={draftAction}
                                onChange={(e) => setDraftAction(e.target.value)}
                                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800"
                              >
                                {ACTION_REGISTRY_OPTIONS.map((opt) => (
                                  <option key={opt.value} value={opt.value}>
                                    {opt.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                            {draftAction === 'constant_imputation' && (
                              <div>
                                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                                  Replacement Value
                                </label>
                                <input
                                  type="text"
                                  value={draftConstant}
                                  onChange={(e) => setDraftConstant(e.target.value)}
                                  placeholder="e.g. Unknown or 0"
                                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800"
                                />
                              </div>
                            )}
                            {draftAction === 'convert_datatype' && (
                              <div>
                                <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                                  Target Dtype
                                </label>
                                <select
                                  value={draftTargetType}
                                  onChange={(e) => setDraftTargetType(e.target.value)}
                                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800"
                                >
                                  <option value="float">float</option>
                                  <option value="int">int</option>
                                  <option value="string">string</option>
                                  <option value="datetime">datetime</option>
                                  <option value="bool">bool</option>
                                </select>
                              </div>
                            )}
                          </div>
                          <div>
                            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                              Reviewer Rationale
                            </label>
                            <input
                              type="text"
                              value={draftReason}
                              onChange={(e) => setDraftReason(e.target.value)}
                              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800"
                            />
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => commitEdit(idx, act)}
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-violet-700 text-white text-xs font-semibold hover:bg-violet-800"
                            >
                              <Save className="w-3.5 h-3.5" />
                              <span>Save Edit</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingIndex(null)}
                              className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-600 hover:bg-slate-50"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>

                  {!isEditing && (
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => startEdit(idx, act)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                        <span>Edit</span>
                      </button>
                      <button
                        type="button"
                        disabled={act.action === 'none' || hasBlockingViolation}
                        onClick={() => onToggleAction(idx)}
                        className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors disabled:opacity-40 ${
                          isSelected
                            ? 'bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100'
                            : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        {isSelected ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5 text-slate-400" />}
                        <span>{isSelected ? 'Approved' : 'Reject'}</span>
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </SectionCard>

      {/* Policy Validation & Impact Preview Gate */}
      <SectionCard
        title="Policy Safety Gate & Execution Approval"
        subtitle="Deterministic dry-run verification and explicit human confirmation prior to running execution"
        actions={
          validationData ? (
            <StatusBadge variant={validationData.is_valid ? 'success' : 'danger'}>
              {validationData.is_valid ? 'Policy Passed' : `${errorViolations.length} Policy Violation(s)`}
            </StatusBadge>
          ) : null
        }
      >
        <div className="space-y-4">
          {validationData && errorViolations.length > 0 && (
            <NoticeBanner
              variant="danger"
              title="Safety Validator Flagged Issues"
              message={errorViolations.map((v) => `${v.column}: ${v.message}`).join(' · ')}
            />
          )}

          {impactPreview && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AppIcon name="ai_cleaning" size="sm" className="text-violet-700" />
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                    Dry-Run Impact Simulation
                  </h4>
                </div>
                <StatusBadge variant={impactPreview.is_valid ? 'success' : 'warning'}>
                  {impactPreview.is_valid ? 'Safe to Execute' : 'Contains Warnings / Policy Blocks'}
                </StatusBadge>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-lg bg-white border border-slate-200 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">Rows Before</div>
                  <div className="text-base font-bold text-slate-900 tabular-nums">{impactPreview.expected_rows_before}</div>
                </div>
                <div className="rounded-lg bg-white border border-slate-200 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">Expected Rows After</div>
                  <div className="text-base font-bold text-slate-900 tabular-nums">{impactPreview.expected_rows_after}</div>
                </div>
                <div className="rounded-lg bg-white border border-slate-200 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">Expected Row Loss</div>
                  <div className="text-base font-bold text-amber-700 tabular-nums">
                    {impactPreview.expected_row_loss} ({impactPreview.expected_row_loss_pct}%)
                  </div>
                </div>
                <div className="rounded-lg bg-white border border-slate-200 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">Schema Changes</div>
                  <div className="text-base font-bold text-slate-900 tabular-nums">
                    {impactPreview.schema_changes?.length || 0}
                  </div>
                </div>
              </div>

              {impactPreview.schema_changes && impactPreview.schema_changes.length > 0 && (
                <div className="text-xs text-slate-700 bg-white border border-slate-200 rounded-lg p-3">
                  <div className="font-semibold text-slate-900 mb-1">Schema Modifications:</div>
                  <ul className="list-disc pl-4 space-y-1">
                    {impactPreview.schema_changes.map((chg: any, idx: number) => (
                      <li key={idx}>
                        <span className="font-mono font-semibold">{chg.column}</span>: {chg.change_type} ({chg.before} → {chg.after})
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {impactPreview.violations && impactPreview.violations.length > 0 && (
                <div className="space-y-1">
                  {impactPreview.violations.map((v: any, idx: number) => (
                    <div
                      key={idx}
                      className="flex items-start gap-2 text-xs text-rose-800 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2"
                    >
                      <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                      <span>
                        <strong>{v.column}</strong> ({v.code}): {v.message}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-2 border-t border-slate-100">
            <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer max-w-2xl">
              <input
                type="checkbox"
                checked={executionApproved}
                onChange={(e) => onApprovalChange(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-violet-700 focus:ring-violet-600"
              />
              <span>
                <strong>Explicit Human Approval:</strong> Execute only the <strong>{selectedActionIndices.size}</strong> selected deterministic transformation(s). The immutable source upload will remain untouched and execution can be rolled back.
              </span>
            </label>

            <button
              type="button"
              onClick={onExecute}
              disabled={executing || selectedActionIndices.size === 0 || !executionApproved}
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:bg-slate-200 disabled:text-slate-500 text-white text-xs font-semibold transition-colors shadow-2xs shrink-0"
            >
              {executing ? (
                <>
                  <ShieldCheck className="w-4 h-4 animate-pulse" />
                  <span>Executing Clean Run...</span>
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  <span>Execute Approved Plan</span>
                </>
              )}
            </button>
          </div>
        </div>
      </SectionCard>
    </div>
  )
}

