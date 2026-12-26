'use client'

import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import {
  RotateCcw,
  ArrowRight,
  Loader2,
  X,
  XCircle,
} from 'lucide-react'
import { AppIcon } from '@/components/branding'
import {
  API_BASE,
  JobProgressState,
  PipelineSessionSummary,
  UploadClassifyResponse,
  UploadDatasetResponse,
  cancelPipelineTask,
  classifyDatasetUpload,
  fetchDatasetPreview,
  fetchDeepDiagnostics,
  fetchSessionState,
  fetchWorkspaceSessions,
  getCsrfToken,
  previewStrategyImpact,
  rollbackSessionExecution,
  selectExcelSheet,
} from '@/lib/api'
import { DemoKey, getSamplePipelineData } from '@/lib/demo-datasets'
import { PageContainer, PageHeader, NoticeBanner, StatusBadge } from '@/components/ui/Primitives'
import { AuthGuard } from '@/components/auth/AuthGuard'
import { IngestionPanel } from '@/components/pipeline/IngestionPanel'
import { DiagnosticsPanel } from '@/components/pipeline/DiagnosticsPanel'
import { StrategyReviewPanel } from '@/components/pipeline/StrategyReviewPanel'
import { VerificationAuditPanel } from '@/components/pipeline/VerificationAuditPanel'

const ALLOWED_EXTENSIONS = ['.csv', '.xlsx', '.xls', '.json']
const MAX_CLIENT_BYTES = 1024 * 1024 * 1024 // 1024 MB upper bound for streaming CSV; format caps verified via /pipeline/classify

const JOB_STAGE_LABELS: Record<string, string> = {
  uploading: 'Uploading',
  file_validation: 'File Validation',
  schema_detection: 'Schema Detection',
  data_profiling: 'Data Profiling',
  statistical_analysis: 'Statistical Analysis',
  strategy_generation: 'AI Strategy Generation',
  safety_validation: 'Safety Validation',
  cleaning_pass1_global_stats: 'Cleaning Execution (Global Stats)',
  cleaning_execution: 'Cleaning Execution',
  verification: 'Verification',
  completed: 'Completed',
  cancelled: 'Cancelled',
  failed: 'Failed',
}

function PipelineWorkspaceContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const xhrRef = useRef<XMLHttpRequest | null>(null)

  const [step, setStep] = useState<1 | 2 | 3 | 4>(1)
  const [errorBanner, setErrorBanner] = useState<string | null>(null)
  const [infoToast, setInfoToast] = useState<string | null>(null)

  // Session / Upload state
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [isDemoMode, setIsDemoMode] = useState(false)
  const [demoTitle, setDemoTitle] = useState<string | null>(null)
  const [stagedFile, setStagedFile] = useState<File | null>(null)
  const [classification, setClassification] = useState<UploadClassifyResponse | null>(null)
  const [classifying, setClassifying] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [uploadMeta, setUploadMeta] = useState<UploadDatasetResponse | null>(null)
  const [recentSessions, setRecentSessions] = useState<PipelineSessionSummary[]>([])
  const [activeJob, setActiveJob] = useState<JobProgressState | null>(null)

  // Step 2: Profiling & Diagnostics
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisData, setAnalysisData] = useState<any>(null)
  const [deepDiagnostics, setDeepDiagnostics] = useState<any>(null)

  // Step 3: Strategy & Safety Gate
  const [strategizing, setStrategizing] = useState(false)
  const [actions, setActions] = useState<any[]>([])
  const [selectedIndices, setSelectedIndices] = useState<Set<number>>(new Set())
  const [validationData, setValidationData] = useState<any>(null)
  const [strategyStatus, setStrategyStatus] = useState<string | null>(null)
  const [impactPreview, setImpactPreview] = useState<any>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [executionApproved, setExecutionApproved] = useState(false)

  // Step 4: Execution & Verification
  const [executing, setExecuting] = useState(false)
  const [executionData, setExecutionData] = useState<any>(null)
  const [validationResult, setValidationResult] = useState<any>(null)
  const [rollingBack, setRollingBack] = useState(false)

  // Quick row inspector modal from Strategy Review
  const [inspectorModal, setInspectorModal] = useState<{
    title: string
    columns: string[]
    rows: Array<Record<string, any>>
    loading: boolean
  } | null>(null)

  const pollTask = useCallback(async (taskId: string): Promise<any> => {
    for (let attempt = 0; attempt < 360; attempt++) {
      const res = await fetch(`${API_BASE}/pipeline/task/${taskId}`, { credentials: 'include' })
      if (!res.ok) {
        throw new Error(`Task status check failed (${res.status})`)
      }
      const data: JobProgressState = await res.json()
      setActiveJob(data)
      if (data.status === 'SUCCESS') {
        setActiveJob(null)
        return data.result
      }
      if (data.status === 'CANCELLED') {
        setActiveJob(null)
        throw new Error(data.error || 'Background job was cancelled.')
      }
      if (data.status === 'FAILURE') {
        setActiveJob(null)
        throw new Error(data.error || 'Background task failed.')
      }
      await new Promise((resolve) => setTimeout(resolve, 1500))
    }
    setActiveJob(null)
    throw new Error('Timed out waiting for background worker to finish.')
  }, [])

  const applyStrategyActions = useCallback((rawActions: any[]) => {
    setActions(rawActions)
    const eligible = new Set<number>()
    rawActions.forEach((a, idx) => {
      if (a?.action && a.action !== 'none') eligible.add(idx)
    })
    setSelectedIndices(eligible)
    setImpactPreview(null)
    setExecutionApproved(false)
  }, [])

  const loadSyntheticDemo = useCallback(
    (key: DemoKey) => {
      const demo = getSamplePipelineData(key)
      setErrorBanner(null)
      setInfoToast(`Loaded synthetic benchmark dataset: ${demo.catalogItem.title}`)
      setIsDemoMode(true)
      setDemoTitle(demo.catalogItem.title)
      setSessionId(null)
      setUploadMeta({
        session_id: `demo-${key}`,
        filename: demo.catalogItem.filename,
        format: demo.catalogItem.format.toLowerCase(),
        size_bytes: demo.catalogItem.rows * 48,
        row_count: demo.catalogItem.rows,
        column_count: demo.catalogItem.columns,
        encoding: 'utf-8',
        sheet_names: [],
        selected_sheet: null,
        json_structure: null,
        schema: (demo.analysis.profiler.columns || []).map((c: any) => ({
          column: c.name,
          dtype: c.dtype,
          nullable: c.null_count > 0,
          null_count: c.null_count,
          unique_count: c.unique_count,
        })),
        preview_rows: demo.catalogItem.samplePreviewRows,
        validation_status: 'synthetic_demo',
      })
      setAnalysisData(demo.analysis)
      setDeepDiagnostics(null)
      applyStrategyActions(demo.strategy.actions)
      setValidationData({ is_valid: true, violations: [] })
      setStrategyStatus('Synthetic demo recommendation plan loaded.')
      setExecutionData(demo.execution)
      setValidationResult(demo.quality)
      setStep(2)
    },
    [applyStrategyActions]
  )

  useEffect(() => {
    fetchWorkspaceSessions(8)
      .then((res) => setRecentSessions(res.sessions || []))
      .catch(() => {})
  }, [])

  // Hydrate from URL params (?session=... or ?demo=...)
  useEffect(() => {
    const demoParam = searchParams.get('demo') as DemoKey | null
    const sessionParam = searchParams.get('session')

    if (demoParam && ['ecommerce', 'healthcare', 'finance'].includes(demoParam)) {
      loadSyntheticDemo(demoParam)
      return
    }

    if (sessionParam && sessionParam !== sessionId) {
      let active = true
      setErrorBanner(null)
      setIsDemoMode(false)
      setDemoTitle(null)

      ;(async () => {
        try {
          const state = await fetchSessionState(sessionParam)
          if (!active) return

          const preview = await fetchDatasetPreview(state.session_id, {
            source: 'original',
            limit: 15,
          }).catch(() => ({ columns: [], rows: [] }))

          if (!active) return
          const diag = state.profiler_report
            ? await fetchDeepDiagnostics(state.session_id).catch(() => null)
            : null
          if (!active) return

          const profilerCols = state.profiler_report?.columns || []
          setSessionId(state.session_id)
          setUploadMeta({
            session_id: state.session_id,
            filename: state.filename,
            format: state.file_format || 'csv',
            size_bytes: state.file_size_bytes || 0,
            row_count: state.row_count ?? 0,
            column_count: state.column_count ?? (preview.columns?.length || 0),
            encoding: state.detected_encoding || 'utf-8',
            delimiter: state.delimiter || null,
            sheet_names: state.sheet_names || [],
            selected_sheet: state.sheet_name || null,
            json_structure: state.json_structure || null,
            processing_strategy: state.processing_strategy || 'direct',
            size_category: state.size_category || 'small',
            warnings: state.warnings || [],
            sha256: state.sha256,
            schema: profilerCols.map((c: any) => ({
              column: c.name,
              dtype: c.dtype,
              nullable: (c.null_count || 0) > 0,
              null_count: c.null_count || 0,
              unique_count: c.unique_count || 0,
            })),
            preview_rows: preview.rows || [],
            validation_status: 'passed',
          })

          if (state.profiler_report) {
            setAnalysisData({
              profiler: state.profiler_report,
              schema: state.schema_report,
              anomaly: state.anomaly_report,
            })
            if (diag) setDeepDiagnostics(diag)
          }

          if (state.strategy_raw?.actions) {
            applyStrategyActions(state.strategy_raw.actions)
          }
          if (state.strategy_validated) {
            setValidationData(state.strategy_validated)
          }
          if (state.execution_result) {
            setExecutionData(state.execution_result)
          }
          if (state.quality_report) {
            setValidationResult(state.quality_report)
          }

          if (state.quality_report && state.execution_result) setStep(4)
          else if (state.strategy_raw?.actions?.length) setStep(3)
          else if (state.profiler_report) setStep(2)
          else setStep(1)
        } catch (err: any) {
          if (active) setErrorBanner(err?.message || 'Unable to load session from workspace.')
        }
      })()

      return () => {
        active = false
      }
    }
  }, [searchParams, sessionId, loadSyntheticDemo, applyStrategyActions])

  const resetWorkspace = () => {
    xhrRef.current?.abort()
    setStep(1)
    setErrorBanner(null)
    setInfoToast(null)
    setSessionId(null)
    setIsDemoMode(false)
    setDemoTitle(null)
    setStagedFile(null)
    setClassification(null)
    setClassifying(false)
    setUploadError(null)
    setUploading(false)
    setUploadProgress(0)
    setUploadMeta(null)
    setActiveJob(null)
    setAnalysisData(null)
    setDeepDiagnostics(null)
    setActions([])
    setSelectedIndices(new Set())
    setValidationData(null)
    setStrategyStatus(null)
    setImpactPreview(null)
    setExecutionApproved(false)
    setExecutionData(null)
    setValidationResult(null)
    router.replace('/pipeline')
  }

  const handleStageFile = async (file: File) => {
    setErrorBanner(null)
    setUploadError(null)
    setInfoToast(null)
    setStagedFile(file)
    setClassification(null)

    const lowerName = file.name.toLowerCase()
    if (!ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext))) {
      const msg = 'Unsupported file extension. Supported formats: CSV (.csv), Excel (.xlsx, .xls), and JSON (.json).'
      setUploadError(msg)
      setErrorBanner(msg)
      return
    }
    if (file.size > MAX_CLIENT_BYTES) {
      const msg = 'File exceeds 1,024 MB upper limit. Split or compress before uploading.'
      setUploadError(msg)
      setErrorBanner(msg)
      return
    }

    setClassifying(true)
    try {
      const cls = await classifyDatasetUpload(file.name, file.size, file.type)
      setClassification(cls)
      if (!cls.allowed && cls.rejection_reason) {
        setErrorBanner(cls.rejection_reason)
      }
    } catch (err: any) {
      setErrorBanner(err?.message || 'Unable to classify file capacity before upload.')
    } finally {
      setClassifying(false)
    }
  }

  const startUpload = (file: File) => {
    setErrorBanner(null)
    setUploadError(null)
    setInfoToast(null)

    setUploading(true)
    setUploadProgress(2)
    setIsDemoMode(false)
    setDemoTitle(null)

    const formData = new FormData()
    formData.append('file', file)

    const xhr = new XMLHttpRequest()
    xhrRef.current = xhr
    xhr.open('POST', `${API_BASE}/pipeline/upload`)
    xhr.withCredentials = true
    const csrf = getCsrfToken()
    if (csrf) {
      xhr.setRequestHeader('X-CSRF-Token', csrf)
    }

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable) {
        const pct = Math.max(5, Math.min(96, Math.round((evt.loaded / evt.total) * 100)))
        setUploadProgress(pct)
      }
    }

    xhr.onload = () => {
      setUploading(false)
      setUploadProgress(100)
      try {
        const parsed = JSON.parse(xhr.responseText || '{}')
        if (xhr.status >= 200 && xhr.status < 300) {
          setUploadMeta(parsed)
          setStagedFile(null)
          setClassification(null)
          setUploadError(null)
          setSessionId(parsed.session_id)
          setAnalysisData(null)
          setDeepDiagnostics(null)
          setActions([])
          setValidationData(null)
          setExecutionData(null)
          setValidationResult(null)
          setImpactPreview(null)
          setExecutionApproved(false)
          fetchWorkspaceSessions(8)
            .then((res) => setRecentSessions(res.sessions || []))
            .catch(() => {})
          router.replace(`/pipeline?session=${parsed.session_id}`)
        } else {
          const msg = parsed.detail || `Upload rejected (${xhr.status}).`
          setUploadError(msg)
          setErrorBanner(msg)
        }
      } catch {
        const msg = `Upload failed with status ${xhr.status}.`
        setUploadError(msg)
        setErrorBanner(msg)
      }
    }

    xhr.onerror = () => {
      setUploading(false)
      const msg = 'Network error while uploading dataset. Ensure the FastAPI backend is reachable.'
      setUploadError(msg)
      setErrorBanner(msg)
    }

    xhr.onabort = () => {
      setUploading(false)
      setUploadProgress(0)
      setInfoToast('Upload cancelled.')
    }

    xhr.send(formData)
  }

  const handleConfirmUpload = () => {
    if (stagedFile) startUpload(stagedFile)
  }

  const handleRetryUpload = () => {
    if (stagedFile) startUpload(stagedFile)
  }

  const handleClearStagedFile = () => {
    setStagedFile(null)
    setClassification(null)
    setUploadError(null)
    setErrorBanner(null)
  }

  const handleCancelUpload = () => {
    xhrRef.current?.abort()
  }

  const handleCancelActiveJob = async () => {
    if (!activeJob?.task_id) return
    try {
      await cancelPipelineTask(activeJob.task_id)
      setInfoToast('Cancellation requested for active background job.')
    } catch (err: any) {
      setErrorBanner(err?.message || 'Unable to cancel background job.')
    }
  }

  const handleSheetChange = async (sheetName: string) => {
    if (!sessionId || isDemoMode) return
    setErrorBanner(null)
    try {
      const updated = await selectExcelSheet(sessionId, sheetName)
      setUploadMeta(updated)
      setAnalysisData(null)
      setDeepDiagnostics(null)
      setActions([])
      setInfoToast(`Switched active worksheet to "${sheetName}".`)
    } catch (err: any) {
      setErrorBanner(err?.message || 'Failed to switch worksheet.')
    }
  }

  const handleStartAnalysis = async () => {
    if (isDemoMode) {
      setStep(2)
      return
    }
    if (!sessionId) return
    setErrorBanner(null)
    setAnalyzing(true)
    try {
      const csrf = getCsrfToken()
      const res = await fetch(`${API_BASE}/pipeline/${sessionId}/analyze`, {
        method: 'POST',
        credentials: 'include',
        headers: csrf ? { 'X-CSRF-Token': csrf } : undefined,
      })
      if (!res.ok) throw new Error(`Analysis trigger failed (${res.status})`)
      const { task_id } = await res.json()
      const result = await pollTask(task_id)
      setAnalysisData(result)

      const diag = await fetchDeepDiagnostics(sessionId).catch(() => null)
      setDeepDiagnostics(diag)
      setStep(2)
    } catch (err: any) {
      setErrorBanner(err?.message || 'Statistical profiling failed.')
    } finally {
      setAnalyzing(false)
    }
  }

  const handleGenerateStrategy = async () => {
    if (isDemoMode) {
      setStep(3)
      return
    }
    if (!sessionId) return
    setErrorBanner(null)
    setStrategizing(true)
    try {
      const csrf = getCsrfToken()
      const res = await fetch(`${API_BASE}/pipeline/${sessionId}/strategy`, {
        method: 'POST',
        credentials: 'include',
        headers: csrf ? { 'X-CSRF-Token': csrf } : undefined,
      })
      if (!res.ok) throw new Error(`Strategy generation failed (${res.status})`)
      const { task_id } = await res.json()
      const result = await pollTask(task_id)

      const rawActions = result?.strategy?.actions || result?.actions || []
      applyStrategyActions(rawActions)
      setStrategyStatus(result?.status_note || result?.source || null)
      setValidationData(null)
      setStep(3)
    } catch (err: any) {
      setErrorBanner(err?.message || 'Strategy generation failed.')
    } finally {
      setStrategizing(false)
    }
  }

  const handleQueueActionFromDiagnostics = (newAct: {
    column: string
    action: string
    reason: string
    confidence: number
    parameters?: Record<string, any>
  }) => {
    setActions((prev) => {
      const existingIdx = prev.findIndex((a) => a.column === newAct.column)
      let next: any[]
      if (existingIdx >= 0) {
        next = prev.map((item, idx) => (idx === existingIdx ? { ...item, ...newAct } : item))
      } else {
        next = [...prev, newAct]
      }
      const nextSelected = new Set(selectedIndices)
      const targetIdx = existingIdx >= 0 ? existingIdx : next.length - 1
      if (newAct.action !== 'none') nextSelected.add(targetIdx)
      setSelectedIndices(nextSelected)
      return next
    })
    setImpactPreview(null)
    setExecutionApproved(false)
    setInfoToast(`Updated strategy action for "${newAct.column}" -> ${newAct.action}. Review in Step 3.`)
  }

  const selectedActionsPayload = useMemo(
    () => actions.filter((_, idx) => selectedIndices.has(idx)),
    [actions, selectedIndices]
  )

  const handlePreviewImpact = async () => {
    if (!sessionId || isDemoMode || selectedActionsPayload.length === 0) return
    setErrorBanner(null)
    setPreviewLoading(true)
    try {
      const res = await previewStrategyImpact(sessionId, selectedActionsPayload)
      setImpactPreview(res)
    } catch (err: any) {
      setErrorBanner(err?.message || 'Dry-run impact simulation failed.')
    } finally {
      setPreviewLoading(false)
    }
  }

  const handleExecute = async () => {
    if (!executionApproved || selectedActionsPayload.length === 0) return
    if (isDemoMode) {
      setStep(4)
      return
    }
    if (!sessionId) return

    setErrorBanner(null)
    setExecuting(true)
    try {
      const csrf = getCsrfToken()
      const valRes = await fetch(`${API_BASE}/pipeline/${sessionId}/validate-strategy`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          ...(csrf ? { 'X-CSRF-Token': csrf } : {}),
        },
        body: JSON.stringify({ actions: selectedActionsPayload }),
      })
      if (!valRes.ok) {
        const errJson = await valRes.json().catch(() => ({}))
        throw new Error(errJson.detail || `Validation dispatch failed (${valRes.status})`)
      }
      const valTask = await valRes.json()
      const validatedResult = await pollTask(valTask.task_id)
      setValidationData(validatedResult)

      if (!validatedResult?.is_valid) {
        throw new Error('Selected strategy failed deterministic policy checks. Inspect highlighted violations below.')
      }

      const execRes = await fetch(`${API_BASE}/pipeline/${sessionId}/execute`, {
        method: 'POST',
        credentials: 'include',
        headers: csrf ? { 'X-CSRF-Token': csrf } : undefined,
      })
      if (!execRes.ok) throw new Error(`Execution trigger failed (${execRes.status})`)
      const execTask = await execRes.json()
      const execOut = await pollTask(execTask.task_id)
      setExecutionData(execOut)

      const qualRes = await fetch(`${API_BASE}/pipeline/${sessionId}/validate-quality`, {
        method: 'POST',
        credentials: 'include',
        headers: csrf ? { 'X-CSRF-Token': csrf } : undefined,
      })
      if (!qualRes.ok) throw new Error(`Quality validation trigger failed (${qualRes.status})`)
      const qualTask = await qualRes.json()
      const qualOut = await pollTask(qualTask.task_id)
      setValidationResult(qualOut)

      setStep(4)
    } catch (err: any) {
      const rawMsg = err?.message || ''
      if (rawMsg.trim().startsWith('[')) {
        try {
          const parsedViolations = JSON.parse(rawMsg)
          if (Array.isArray(parsedViolations) && parsedViolations.length > 0 && parsedViolations[0]?.message) {
            setValidationData({ is_valid: false, violations: parsedViolations })
            const firstMsg = parsedViolations[0].message
            const colHint = parsedViolations[0].column ? ` (${parsedViolations[0].column})` : ''
            setErrorBanner(
              `Policy check flagged ${parsedViolations.length} action(s)${colHint}: ${firstMsg} Use "Edit" on highlighted actions below to supply missing parameters or choose another action.`
            )
            return
          }
        } catch {
          // fall through to generic error message
        }
      }
      setErrorBanner(rawMsg || 'Cleaning execution halted due to validation or runtime error.')
    } finally {
      setExecuting(false)
    }
  }

  const handleRollback = async () => {
    if (!sessionId || isDemoMode) return
    setRollingBack(true)
    setErrorBanner(null)
    try {
      await rollbackSessionExecution(sessionId)
      setExecutionData(null)
      setValidationResult(null)
      setExecutionApproved(false)
      setStep(3)
      setInfoToast('Cleaned dataset rolled back. Original uploaded source remains intact.')
    } catch (err: any) {
      setErrorBanner(err?.message || 'Rollback failed.')
    } finally {
      setRollingBack(false)
    }
  }

  const handleInspectColumnFromStrategy = async (column: string) => {
    if (!sessionId || isDemoMode) return
    setInspectorModal({
      title: `Inspecting missing/outlier sample for "${column}"`,
      columns: [],
      rows: [],
      loading: true,
    })
    try {
      const res = await fetchDatasetPreview(sessionId, {
        source: 'original',
        limit: 25,
        column,
      })
      setInspectorModal({
        title: `Sample records for "${column}" (${res.total_rows} rows)`,
        columns: res.columns,
        rows: res.rows,
        loading: false,
      })
    } catch {
      setInspectorModal(null)
    }
  }

  const triggerDownload = (url: string) => {
    window.open(url, '_blank', 'noopener,noreferrer')
  }

  const stepItems = [
    { num: 1 as const, label: 'Data Ingestion', icon: <AppIcon name="ingestion" size="xs" />, enabled: true },
    { num: 2 as const, label: 'Profiling & Anomalies', icon: <AppIcon name="profiling" size="xs" />, enabled: !!analysisData },
    { num: 3 as const, label: 'Strategy & Safety Gate', icon: <AppIcon name="ai_cleaning" size="xs" />, enabled: actions.length > 0 },
    { num: 4 as const, label: 'Verification & Audit', icon: <AppIcon name="validation" size="xs" />, enabled: !!executionData },
  ]

  return (
    <PageContainer className="py-8 space-y-6">
      <PageHeader
        title="Autonomous Data Cleaning Pipeline"
        subtitle={
          uploadMeta
            ? `Active dataset: ${uploadMeta.filename} (${uploadMeta.row_count.toLocaleString()} rows × ${uploadMeta.column_count} cols)`
            : 'Upload CSV, Excel, or JSON datasets for statistical profiling, policy-validated cleaning strategy, and deterministic execution.'
        }
        badge={
          isDemoMode ? (
            <StatusBadge variant="warning">Synthetic Demo Mode · {demoTitle}</StatusBadge>
          ) : sessionId ? (
            <StatusBadge variant="purple">Session {sessionId.slice(0, 8)}</StatusBadge>
          ) : null
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {(uploadMeta || isDemoMode) && (
              <button
                type="button"
                onClick={resetWorkspace}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>New Session</span>
              </button>
            )}
          </div>
        }
      />

      {/* Stepper */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {stepItems.map((s) => {
          const isActive = step === s.num
          const isCompleted = step > s.num && s.enabled
          return (
            <button
              key={s.num}
              type="button"
              disabled={!s.enabled}
              onClick={() => s.enabled && setStep(s.num)}
              className={`flex items-center gap-3 px-4 py-3 rounded-xl border text-left transition-all ${
                isActive
                  ? 'border-violet-600 bg-violet-50/70 text-violet-900 shadow-2xs'
                  : isCompleted
                  ? 'border-emerald-200 bg-white text-slate-800 hover:border-emerald-300'
                  : s.enabled
                  ? 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                  : 'border-slate-200 bg-slate-50 text-slate-400 cursor-not-allowed'
              }`}
            >
              <span
                className={`w-7 h-7 rounded-lg flex items-center justify-center text-xs font-bold shrink-0 ${
                  isActive
                    ? 'bg-violet-700 text-white'
                    : isCompleted
                    ? 'bg-emerald-600 text-white'
                    : 'bg-slate-100 text-slate-600'
                }`}
              >
                {s.icon}
              </span>
              <div className="min-w-0">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Step {s.num}
                </div>
                <div className="text-xs font-semibold truncate">{s.label}</div>
              </div>
            </button>
          )
        })}
      </div>

      {errorBanner && (
        <NoticeBanner variant="danger" title="Pipeline Notice" message={errorBanner} />
      )}
      {infoToast && (
        <NoticeBanner variant="info" title="Workspace Update" message={infoToast} />
      )}

      {/* Real-Time Processing Job Monitor */}
      {activeJob && (activeJob.status === 'PENDING' || activeJob.status === 'RUNNING') && (
        <div className="rounded-xl border border-violet-200 bg-violet-50/70 px-5 py-4 space-y-2.5 shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-bold text-violet-950">
              <Loader2 className="w-4 h-4 animate-spin text-violet-700" />
              <span>
                Stage: {JOB_STAGE_LABELS[activeJob.stage || ''] || activeJob.stage || 'Processing'}
              </span>
              {activeJob.duration_seconds !== undefined && (
                <span className="font-mono font-normal text-violet-700">
                  · {activeJob.duration_seconds.toFixed(1)}s
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              {typeof activeJob.records_processed === 'number' && activeJob.records_processed > 0 && (
                <span className="text-[11px] font-mono text-violet-900">
                  {activeJob.records_processed.toLocaleString()}
                  {activeJob.total_records ? ` / ${activeJob.total_records.toLocaleString()}` : ''} rows
                </span>
              )}
              <button
                type="button"
                onClick={handleCancelActiveJob}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white hover:bg-rose-50 text-rose-700 border border-rose-200 text-[11px] font-semibold"
              >
                <XCircle className="w-3.5 h-3.5" />
                <span>Cancel Job</span>
              </button>
            </div>
          </div>
          {activeJob.message && <p className="text-xs text-violet-800">{activeJob.message}</p>}
          <div className="w-full h-2 rounded-full bg-white border border-violet-200 overflow-hidden">
            {activeJob.progress_pct !== null && activeJob.progress_pct !== undefined ? (
              <div
                className="h-full bg-violet-700 transition-all duration-300"
                style={{ width: `${activeJob.progress_pct}%` }}
              />
            ) : (
              <div className="h-full w-1/3 bg-violet-600/80 animate-pulse rounded-full" />
            )}
          </div>
        </div>
      )}

      {/* Step 1: Ingestion */}
      {step === 1 && (
        <div className="space-y-4">
          <IngestionPanel
            stagedFile={stagedFile}
            classification={classification}
            classifying={classifying}
            uploading={uploading}
            uploadProgress={uploadProgress}
            uploadError={uploadError}
            uploadMeta={uploadMeta}
            recentSessions={recentSessions}
            onStageFile={handleStageFile}
            onConfirmUpload={handleConfirmUpload}
            onRetryUpload={handleRetryUpload}
            onClearStagedFile={handleClearStagedFile}
            onCancelUpload={handleCancelUpload}
            onSheetChange={handleSheetChange}
            onStartAnalysis={handleStartAnalysis}
            onReset={resetWorkspace}
            onSelectSession={(sid) => router.push(`/pipeline?session=${sid}`)}
          />
          {analyzing && !activeJob && (
            <div className="flex items-center gap-2 text-xs font-semibold text-violet-700 bg-violet-50 border border-violet-200 rounded-xl px-4 py-3">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Running statistical profiler, schema inference, and outlier diagnostics...</span>
            </div>
          )}
        </div>
      )}

      {/* Step 2: Profiling & Diagnostics */}
      {step === 2 && analysisData && (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-2xs">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Ready to Formulate Cleaning Strategy?</h3>
              <p className="text-xs text-slate-500">
                Inspect missingness, distributions, anomalies, and correlations below, then generate an allowlisted strategy plan.
              </p>
            </div>
            <button
              type="button"
              disabled={strategizing}
              onClick={handleGenerateStrategy}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-violet-700 hover:bg-violet-800 disabled:bg-violet-400 text-white text-xs font-semibold shrink-0"
            >
              {strategizing ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Generating Strategy...</span>
                </>
              ) : (
                <>
                  <AppIcon name="ai_cleaning" size="sm" />
                  <span>Generate Cleaning Strategy</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </>
              )}
            </button>
          </div>

          <DiagnosticsPanel
            sessionId={sessionId}
            isDemoMode={isDemoMode}
            analysisData={analysisData}
            deepDiagnostics={deepDiagnostics}
            onQueueAction={handleQueueActionFromDiagnostics}
          />
        </div>
      )}

      {/* Step 3: Strategy Review & Pre-Execution Safety Gate */}
      {step === 3 && (
        <StrategyReviewPanel
          sessionId={sessionId}
          isDemoMode={isDemoMode}
          loading={strategizing}
          executing={executing}
          actions={actions}
          selectedActionIndices={selectedIndices}
          validationData={validationData}
          strategyStatus={strategyStatus}
          impactPreview={impactPreview}
          previewLoading={previewLoading}
          executionApproved={executionApproved}
          onToggleAction={(idx) => {
            setSelectedIndices((prev) => {
              const next = new Set(prev)
              if (next.has(idx)) next.delete(idx)
              else next.add(idx)
              return next
            })
            setImpactPreview(null)
            setExecutionApproved(false)
          }}
          onSelectEligible={() => {
            const next = new Set<number>()
            actions.forEach((a, idx) => {
              if (a.action && a.action !== 'none') next.add(idx)
            })
            setSelectedIndices(next)
            setImpactPreview(null)
          }}
          onClearSelection={() => {
            setSelectedIndices(new Set())
            setImpactPreview(null)
            setExecutionApproved(false)
          }}
          onEditAction={(idx, updated) => {
            setActions((prev) => prev.map((item, i) => (i === idx ? updated : item)))
            setImpactPreview(null)
            setExecutionApproved(false)
          }}
          onPreviewImpact={handlePreviewImpact}
          onApprovalChange={setExecutionApproved}
          onExecute={handleExecute}
          onInspectColumn={handleInspectColumnFromStrategy}
        />
      )}

      {/* Step 4: Verification & Audit */}
      {step === 4 && (
        <VerificationAuditPanel
          sessionId={sessionId}
          isDemoMode={isDemoMode}
          executionData={executionData}
          validationResult={validationResult}
          analysisData={analysisData}
          rollingBack={rollingBack}
          onRollback={handleRollback}
          onExport={(fmt) =>
            sessionId && triggerDownload(`${API_BASE}/pipeline/${sessionId}/download?format=${fmt}`)
          }
          onDownloadAudit={(fmt) =>
            sessionId && triggerDownload(`${API_BASE}/pipeline/${sessionId}/audit-report?format=${fmt}`)
          }
        />
      )}

      {/* Record Inspector Modal */}
      {inspectorModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-4xl rounded-2xl bg-white border border-slate-200 shadow-xl overflow-hidden max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 bg-slate-50">
              <h3 className="text-sm font-bold text-slate-900">{inspectorModal.title}</h3>
              <button
                type="button"
                onClick={() => setInspectorModal(null)}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 overflow-auto">
              {inspectorModal.loading ? (
                <div className="text-xs text-slate-500 py-8 text-center">Loading sample rows...</div>
              ) : inspectorModal.rows.length === 0 ? (
                <div className="text-xs text-slate-500 py-8 text-center">No rows available for preview.</div>
              ) : (
                <table className="w-full text-left text-xs border border-slate-200">
                  <thead className="bg-slate-50 border-b border-slate-200">
                    <tr>
                      {inspectorModal.columns.map((col) => (
                        <th key={col} className="px-3 py-2 font-mono font-semibold text-slate-700 whitespace-nowrap">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {inspectorModal.rows.map((row, idx) => (
                      <tr key={idx}>
                        {inspectorModal.columns.map((col) => (
                          <td key={col} className="px-3 py-2 text-slate-700 whitespace-nowrap max-w-[180px] truncate">
                            {row[col] === null || row[col] === undefined ? (
                              <span className="text-rose-500 italic">null</span>
                            ) : (
                              String(row[col])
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
    </PageContainer>
  )
}

export default function PipelinePage() {
  return (
    <AuthGuard>
      <Suspense
        fallback={
          <PageContainer className="py-10">
            <div className="h-64 rounded-2xl bg-slate-100 animate-pulse border border-slate-200" />
          </PageContainer>
        }
      >
        <PipelineWorkspaceContent />
      </Suspense>
    </AuthGuard>
  )
}
