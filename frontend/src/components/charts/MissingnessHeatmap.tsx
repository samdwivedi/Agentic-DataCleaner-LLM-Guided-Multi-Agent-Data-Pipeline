'use client'

import { motion } from 'framer-motion'

interface ColumnMissing {
  name: string
  missing_pct: number
  missing_count: number
  row_count: number
}

interface MissingnessHeatmapProps {
  columns: ColumnMissing[]
}

function heatBg(pct: number): string {
  if (pct === 0) return '#ecfdf5'
  if (pct < 5) return '#fefce8'
  if (pct < 20) return '#fff7ed'
  return '#fef2f2'
}

function heatBorder(pct: number): string {
  if (pct === 0) return '#a7f3d0'
  if (pct < 5) return '#fde047'
  if (pct < 20) return '#fdba74'
  return '#fca5a5'
}

function heatText(pct: number): string {
  if (pct === 0) return '#047857'
  if (pct < 5) return '#a16207'
  if (pct < 20) return '#c2410c'
  return '#b91c1c'
}

export function MissingnessHeatmap({ columns }: MissingnessHeatmapProps) {
  if (!columns || columns.length === 0) return null

  const sorted = [...columns].sort((a, b) => b.missing_pct - a.missing_pct)

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between mb-2">
        <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">Missing Data by Column</h4>
        <div className="flex items-center gap-3 text-xs text-slate-500 font-medium">
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded" style={{ background: '#ecfdf5', border: '1px solid #a7f3d0' }} />
            0%
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded" style={{ background: '#fff7ed', border: '1px solid #fdba74' }} />
            20%
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded" style={{ background: '#fef2f2', border: '1px solid #fca5a5' }} />
            50%+
          </span>
        </div>
      </div>

      <div className="grid gap-2.5" style={{ gridTemplateColumns: `repeat(auto-fill, minmax(${columns.length > 8 ? '130px' : '165px'}, 1fr))` }}>
        {sorted.map((col, i) => (
          <motion.div
            key={col.name}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.03, duration: 0.25 }}
            className="rounded-xl p-3.5 cursor-default group relative shadow-2xs"
            style={{
              background: heatBg(col.missing_pct),
              border: `1px solid ${heatBorder(col.missing_pct)}`,
            }}
          >
            <p className="text-xs font-mono font-semibold text-slate-800 truncate mb-1.5" title={col.name}>
              {col.name}
            </p>
            <p className="text-lg font-bold" style={{ color: heatText(col.missing_pct) }}>
              {col.missing_pct.toFixed(1)}%
            </p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {col.missing_count.toLocaleString()} / {col.row_count.toLocaleString()}
            </p>

            <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-3 py-2 bg-slate-900 text-white rounded-lg text-xs opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none whitespace-nowrap z-20 shadow-lg">
              <strong>{col.name}</strong>: {col.missing_count.toLocaleString()} missing ({col.missing_pct.toFixed(2)}%)
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  )
}
