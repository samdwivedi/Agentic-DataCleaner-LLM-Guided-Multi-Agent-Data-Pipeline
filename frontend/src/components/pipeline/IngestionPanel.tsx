'use client'

import React from 'react'
import {
  UploadCloud,
  XCircle,
  FileSpreadsheet,
  CheckCircle2,
  ArrowRight,
  Table as TableIcon,
} from 'lucide-react'
import { UploadDatasetResponse } from '@/lib/api'
import { SectionCard, StatusBadge } from '@/components/ui/Primitives'

interface IngestionPanelProps {
  uploading: boolean
  uploadProgress: number
  uploadMeta: UploadDatasetResponse | null
  onFileSelect: (file: File) => void
  onCancelUpload: () => void
  onSheetChange: (sheetName: string) => void
  onStartAnalysis: () => void
  onReset: () => void
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function IngestionPanel({
  uploading,
  uploadProgress,
  uploadMeta,
  onFileSelect,
  onCancelUpload,
  onSheetChange,
  onStartAnalysis,
  onReset,
}: IngestionPanelProps) {
  const handleDrop = (e: React.DragEvent<HTMLLabelElement>) => {
    e.preventDefault()
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      onFileSelect(e.dataTransfer.files[0])
    }
  }

  return (
    <div className="space-y-6">
      {!uploadMeta ? (
        <>
          <label
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleDrop}
            className="group relative cursor-pointer flex flex-col items-center justify-center w-full p-10 sm:p-14 border-2 border-dashed border-slate-300 rounded-2xl bg-white hover:bg-violet-50/20 hover:border-violet-400 transition-all text-center shadow-2xs"
          >
            <div className="w-14 h-14 rounded-xl bg-violet-50 border border-violet-100 flex items-center justify-center mb-4 text-violet-700 group-hover:scale-105 transition-transform">
              <UploadCloud className="w-7 h-7" />
            </div>
            <h3 className="text-lg font-bold text-slate-900 mb-1">Upload Dataset for Profiling</h3>
            <p className="text-xs text-slate-500 max-w-md mb-5">
              Drag and drop a CSV, Excel (.xlsx, .xls), or JSON file (max 50 MB). Original uploads are preserved unchanged.
            </p>

            {uploading ? (
              <div className="w-full max-w-sm space-y-3" onClick={(e) => e.preventDefault()}>
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>Uploading & validating...</span>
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
                Select File from Computer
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
                  onFileSelect(e.target.files[0])
                  e.target.value = ''
                }
              }}
            />
          </label>
        </>
      ) : (
        <div className="space-y-6">
          <SectionCard
            title="Ingestion Validation & Metadata"
            subtitle="Original upload is stored immutably; confirm sheet and schema before running statistical analysis."
            icon={<FileSpreadsheet className="w-4 h-4" />}
            actions={
              <div className="flex items-center gap-2">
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
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 mb-5">
              {[
                { label: 'Filename', value: uploadMeta.filename },
                { label: 'Format', value: uploadMeta.format.toUpperCase() },
                { label: 'File Size', value: formatBytes(uploadMeta.size_bytes) },
                { label: 'Rows', value: uploadMeta.row_count.toLocaleString() },
                { label: 'Columns', value: uploadMeta.column_count.toLocaleString() },
                { label: 'Encoding', value: uploadMeta.encoding },
              ].map((m) => (
                <div key={m.label} className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">{m.label}</p>
                  <p className="text-xs font-bold text-slate-900 mt-0.5 truncate" title={String(m.value)}>
                    {m.value}
                  </p>
                </div>
              ))}
            </div>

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
              <p className="text-xs font-semibold text-slate-800 mb-2">Inferred Schema Summary</p>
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
                            <td key={col.column} className="py-1.5 px-3 font-mono text-slate-700 whitespace-nowrap max-w-[200px] truncate">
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

