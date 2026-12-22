'use client'

import React from 'react'
import {
  UploadCloud,
  XCircle,
  FileSpreadsheet,
  CheckCircle2,
  ArrowRight,
  Table as TableIcon,
  Cpu,
  HardDrive,
  RefreshCw,
  Trash2,
  AlertTriangle,
  History,
} from 'lucide-react'
import {
  PipelineSessionSummary,
  UploadClassifyResponse,
  UploadDatasetResponse,
} from '@/lib/api'
import { NoticeBanner, SectionCard, StatusBadge } from '@/components/ui/Primitives'

interface IngestionPanelProps {
  stagedFile: File | null
  classification: UploadClassifyResponse | null
  classifying: boolean
  uploading: boolean
  uploadProgress: number
  uploadError: string | null
  uploadMeta: UploadDatasetResponse | null
  recentSessions: PipelineSessionSummary[]
  onStageFile: (file: File) => void
  onConfirmUpload: () => void
  onRetryUpload: () => void
  onClearStagedFile: () => void
  onCancelUpload: () => void
  onSheetChange: (sheetName: string) => void
  onStartAnalysis: () => void
  onReset: () => void
  onSelectSession: (sessionId: string) => void
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function IngestionPanel({
  stagedFile,
  classification,
  classifying,
  uploading,
  uploadProgress,
  uploadError,
  uploadMeta,
  recentSessions,
  onStageFile,
  onConfirmUpload,
  onRetryUpload,
  onClearStagedFile,
  onCancelUpload,
  onSheetChange,
  onStartAnalysis,
  onReset,
  onSelectSession,
}: IngestionPanelProps) {
  const handleDrop = (e: React.DragEvent<HTMLLabelElement>) => {
    e.preventDefault()
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      onStageFile(e.dataTransfer.files[0])
    }
  }

  return (
    <div className="space-y-6">
      {!uploadMeta ? (
        <>
          <label
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleDrop}
            className="group relative cursor-pointer flex flex-col items-center justify-center w-full p-8 sm:p-12 border-2 border-dashed border-slate-300 rounded-2xl bg-white hover:bg-violet-50/20 hover:border-violet-400 transition-all text-center shadow-2xs"
          >
            <div className="w-12 h-12 rounded-xl bg-violet-50 border border-violet-100 flex items-center justify-center mb-4 text-violet-700 group-hover:scale-105 transition-transform">
              <UploadCloud className="w-6 h-6" />
            </div>
            <h3 className="text-base sm:text-lg font-bold text-slate-900 mb-1">
              Upload Dataset for Profiling & Deterministic Cleaning
            </h3>
            <p className="text-xs text-slate-500 max-w-lg mb-4">
              Drag and drop or browse a dataset. Hardware capacity and file signatures are checked automatically before full ingestion. Original files remain immutable.
            </p>

            {/* Supported Format Indicators */}
            <div className="flex flex-wrap items-center justify-center gap-2 mb-5">
              {[
                { label: 'CSV', detail: 'Up to 1,024 MB · Streaming' },
                { label: 'XLSX', detail: 'Up to 150 MB · Multi-sheet' },
                { label: 'XLS', detail: 'Up to 50 MB · Legacy BIFF/XML' },
                { label: 'JSON', detail: 'Up to 250 MB · Records / NDJSON' },
              ].map((fmt) => (
                <span
                  key={fmt.label}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-50 border border-slate-200 text-[11px] font-medium text-slate-700"
                >
                  <strong className="font-mono text-violet-700">{fmt.label}</strong>
                  <span className="text-slate-400">·</span>
                  <span>{fmt.detail}</span>
                </span>
              ))}
            </div>

            {uploading ? (
              <div className="w-full max-w-md space-y-3" onClick={(e) => e.preventDefault()}>
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>Streaming bytes & validating signatures...</span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden border border-slate-200">
                  <div
                    className="h-full bg-violet-700 transition-all duration-200"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    onCancelUpload()
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold"
                >
                  <XCircle className="w-3.5 h-3.5" />
                  <span>Cancel Upload</span>
                </button>
              </div>
            ) : (
              <span className="px-5 py-2.5 rounded-lg bg-violet-700 group-hover:bg-violet-800 text-white font-semibold text-xs shadow-2xs transition-colors">
                Browse File from Computer
              </span>
            )}

            <input
              id="dataset-file-input"
              type="file"
              accept=".csv,.xlsx,.xls,.json"
              className="hidden"
              disabled={uploading}
              onChange={(e) => {
                if (e.target.files?.[0]) {
                  onStageFile(e.target.files[0])
                  e.target.value = ''
                }
              }}
            />
          </label>

          {/* Pre-Upload Selection & Classification Panel */}
          {stagedFile && (
            <SectionCard
              title="Pre-Upload Classification & Capacity Check"
              subtitle="Strategy automatically selected from file format, byte size, and live host memory budget."
              icon={<Cpu className="w-4 h-4" />}
              actions={
                <div className="flex flex-wrap items-center gap-2">
                  {!uploading && (
                    <button
                      type="button"
                      onClick={onClearStagedFile}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Remove File</span>
                    </button>
                  )}
                  {uploadError && !uploading && (
                    <button
                      type="button"
                      onClick={onRetryUpload}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      <span>Retry Upload</span>
                    </button>
                  )}
                  {classification?.allowed && !uploading && (
                    <button
                      type="button"
                      onClick={onConfirmUpload}
                      className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
                    >
                      <UploadCloud className="w-3.5 h-3.5" />
                      <span>Start Upload & Validation</span>
                    </button>
                  )}
                </div>
              }
            >
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-4">
                {[
                  { label: 'Dataset', value: stagedFile.name },
                  {
                    label: 'Format',
                    value: (stagedFile.name.split('.').pop() || 'unknown').toUpperCase(),
                  },
                  { label: 'File Size', value: formatBytes(stagedFile.size) },
                  { label: 'Estimated Rows', value: 'Pending analysis' },
                  {
                    label: 'Size Category',
                    value: classifying
                      ? 'Evaluating...'
                      : (classification?.size_category || 'unknown').replace('_', ' ').toUpperCase(),
                  },
                  {
                    label: 'Processing Strategy',
                    value: classifying
                      ? 'Calculating...'
                      : classification?.strategy_label || 'Pending classification',
                  },
                ].map((item) => (
                  <div key={item.label} className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      {item.label}
                    </p>
                    <p className="text-xs font-bold text-slate-900 mt-0.5 truncate" title={item.value}>
                      {item.value}
                    </p>
                  </div>
                ))}
              </div>

              {classification?.hardware && (
                <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-600 bg-slate-50 border border-slate-200/80 rounded-lg px-3.5 py-2.5 mb-3">
                  <span className="inline-flex items-center gap-1.5">
                    <HardDrive className="w-3.5 h-3.5 text-violet-700" />
                    <span>
                      Host RAM Available: <strong>{classification.hardware.available_ram_mb} MB</strong> /{' '}
                      {classification.hardware.total_ram_mb} MB
                    </span>
                  </span>
                  <span>
                    Safe Job Budget: <strong>{classification.hardware.safe_memory_budget_mb} MB</strong>
                  </span>
                  {classification.estimated_memory_mb !== undefined && (
                    <span>
                      Est. Working Memory: <strong>{classification.estimated_memory_mb} MB</strong>
                    </span>
                  )}
                  {classification.quota && (
                    <span>
                      User Quota Used: <strong>{classification.quota.used_mb} MB</strong> /{' '}
                      {classification.quota.limit_mb} MB
                    </span>
                  )}
                </div>
              )}

              {classification?.rationale && (
                <p className="text-xs text-slate-600">{classification.rationale}</p>
              )}

              {classification && !classification.allowed && (
                <div className="mt-3">
                  <NoticeBanner
                    variant="danger"
                    title="Upload Rejected by Capacity Policy"
                    message={
                      classification.rejection_reason ||
                      'File exceeds format or host capacity constraints.'
                    }
                  />
                </div>
              )}
            </SectionCard>
          )}

          {/* Upload History */}
          {recentSessions.length > 0 && (
            <SectionCard
              title="Recent Dataset Upload History"
              subtitle="Resume an existing uploaded dataset session or inspect prior quality scores."
              icon={<History className="w-4 h-4" />}
            >
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-[10px] uppercase text-slate-500">
                    <tr>
                      <th className="py-2 px-3 font-semibold">Filename</th>
                      <th className="py-2 px-3 font-semibold">Format</th>
                      <th className="py-2 px-3 font-semibold">Size</th>
                      <th className="py-2 px-3 font-semibold">Rows × Cols</th>
                      <th className="py-2 px-3 font-semibold">Strategy</th>
                      <th className="py-2 px-3 font-semibold">Status</th>
                      <th className="py-2 px-3 font-semibold text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {recentSessions.map((s) => (
                      <tr key={s.session_id} className="hover:bg-slate-50/70">
                        <td className="py-2 px-3 font-medium text-slate-900 max-w-[200px] truncate">
                          {s.filename}
                        </td>
                        <td className="py-2 px-3 font-mono text-slate-600">{s.file_format}</td>
                        <td className="py-2 px-3 font-mono text-slate-600">
                          {formatBytes(s.file_size_bytes || 0)}
                        </td>
                        <td className="py-2 px-3 font-mono text-slate-700">
                          {(s.row_count ?? 0).toLocaleString()} × {s.column_count ?? 0}
                        </td>
                        <td className="py-2 px-3 text-slate-600 capitalize">
                          {(s.processing_strategy || 'direct').replace('_', ' ')}
                        </td>
                        <td className="py-2 px-3">
                          <StatusBadge status={s.status} />
                        </td>
                        <td className="py-2 px-3 text-right">
                          <button
                            type="button"
                            onClick={() => onSelectSession(s.session_id)}
                            className="text-violet-700 hover:text-violet-900 font-semibold"
                          >
                            Open
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SectionCard>
          )}
        </>
      ) : (
        <div className="space-y-6">
          <SectionCard
            title="Ingestion Validation & Metadata"
            subtitle="Original upload is preserved immutably on isolated storage. Review schema, encoding, and processing plan before running profiling."
            icon={<FileSpreadsheet className="w-4 h-4" />}
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={uploadMeta.validation_status} />
                <button
                  onClick={onReset}
                  className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
                >
                  Replace File
                </button>
                <button
                  onClick={onStartAnalysis}
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-violet-700 hover:bg-violet-800 text-white text-xs font-semibold"
                >
                  <span>Run Profiling & Anomaly Analysis</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            }
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 mb-5">
              {[
                { label: 'Filename', value: uploadMeta.filename },
                { label: 'Format', value: uploadMeta.format.toUpperCase() },
                { label: 'File Size', value: formatBytes(uploadMeta.size_bytes) },
                { label: 'Rows', value: uploadMeta.row_count.toLocaleString() },
                { label: 'Columns', value: uploadMeta.column_count.toLocaleString() },
                { label: 'Encoding', value: uploadMeta.encoding },
                {
                  label: 'Strategy',
                  value: (uploadMeta.strategy_label || uploadMeta.processing_strategy || 'Direct').replace('_', ' '),
                },
              ].map((m) => (
                <div key={m.label} className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{m.label}</p>
                  <p className="text-xs font-bold text-slate-900 mt-0.5 truncate" title={String(m.value)}>
                    {m.value}
                  </p>
                </div>
              ))}
            </div>

            {uploadMeta.warnings && uploadMeta.warnings.length > 0 && (
              <div className="mb-5 p-3.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
                <p className="font-semibold flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                  <span>Ingestion & Strategy Notes</span>
                </p>
                <ul className="list-disc pl-5 space-y-0.5">
                  {uploadMeta.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {uploadMeta.sheet_names && uploadMeta.sheet_names.length > 0 && (
              <div className="mb-5 p-3.5 rounded-lg bg-violet-50/60 border border-violet-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold text-violet-950">Excel Workbook Sheet Selection</p>
                  <p className="text-[11px] text-violet-700">
                    Detected {uploadMeta.sheet_names.length} sheet(s). Switching sheet re-parses the immutable workbook.
                  </p>
                </div>
                <select
                  value={uploadMeta.selected_sheet || uploadMeta.sheet_names[0]}
                  onChange={(e) => onSheetChange(e.target.value)}
                  className="px-3 py-1.5 rounded-lg bg-white border border-violet-300 text-xs font-semibold text-slate-900"
                >
                  {uploadMeta.sheet_names.map((sh) => (
                    <option key={sh} value={sh}>
                      {sh}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {uploadMeta.json_structure && (
              <div className="mb-5 p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>
                  Detected JSON structure: <strong className="font-mono">{uploadMeta.json_structure}</strong>
                </span>
              </div>
            )}

            {/* Schema Inference Summary */}
            <div className="mb-5">
              <p className="text-xs font-semibold text-slate-800 mb-2">
                Inferred Schema Summary{' '}
                {uploadMeta.sampling_used && (
                  <span className="text-[11px] font-normal text-amber-700">
                    (Types inferred from initial streaming chunk)
                  </span>
                )}
              </p>
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px]">
                    <tr>
                      <th className="py-2 px-3 font-semibold">Column</th>
                      <th className="py-2 px-3 font-semibold">Detected Type</th>
                      <th className="py-2 px-3 font-semibold">Nullable</th>
                      <th className="py-2 px-3 font-semibold">Nulls</th>
                      <th className="py-2 px-3 font-semibold">Unique</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {uploadMeta.schema.map((col) => (
                      <tr key={col.column} className="hover:bg-slate-50/70">
                        <td className="py-2 px-3 font-mono font-semibold text-slate-900">{col.column}</td>
                        <td className="py-2 px-3 font-mono text-violet-700">{col.dtype}</td>
                        <td className="py-2 px-3">{col.nullable ? 'Yes' : 'No'}</td>
                        <td className="py-2 px-3 font-mono">{col.null_count}</td>
                        <td className="py-2 px-3 font-mono">{col.unique_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Dataset Preview */}
            <div>
              <p className="text-xs font-semibold text-slate-800 mb-2 flex items-center gap-1.5">
                <TableIcon className="w-3.5 h-3.5 text-violet-700" />
                <span>Dataset Preview (First {uploadMeta.preview_rows.length} rows)</span>
              </p>
              <div className="overflow-x-auto border border-slate-200 rounded-lg max-h-72">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-mono sticky top-0">
                    <tr>
                      {uploadMeta.schema.map((col) => (
                        <th key={col.column} className="py-2 px-3 font-semibold whitespace-nowrap">
                          {col.column}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {uploadMeta.preview_rows.map((row, idx) => (
                      <tr key={idx} className="hover:bg-slate-50">
                        {uploadMeta.schema.map((col) => {
                          const v = row[col.column]
                          return (
                            <td
                              key={col.column}
                              className="py-1.5 px-3 font-mono text-slate-700 whitespace-nowrap max-w-[200px] truncate"
                            >
                              {v === null || v === undefined ? (
                                <span className="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 text-[10px]">
                                  NULL
                                </span>
                              ) : (
                                String(v)
                              )}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </SectionCard>
        </div>
      )}
    </div>
  )
}
