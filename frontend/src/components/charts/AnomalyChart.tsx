'use client'

import { motion } from 'framer-motion'
import { CheckCircle2 } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from 'recharts'

interface AnomalyColumn {
  column_name: string
  outlier_count: number
  outlier_pct: number
  method: string
  iqr_lower_bound?: number | null
  iqr_upper_bound?: number | null
}

interface AnomalyChartProps {
  columnReports: AnomalyColumn[]
  totalRows: number
}

const ANOMALY_COLORS = [
  '#ef4444', '#f97316', '#f59e0b', '#6366f1', '#ec4899',
  '#10b981', '#0ea5e9', '#8b5cf6', '#f43f5e', '#eab308',
]

function CustomTooltip({ active, payload }: any) {
  if (!active || !payload?.[0]) return null
  const d = payload[0].payload
  return (
    <div className="bg-white border border-slate-200 rounded-xl px-4 py-3 shadow-lg">
      <p className="font-mono text-indigo-700 text-xs font-bold mb-1">{d.column_name}</p>
      <p className="text-slate-700 text-xs">
        <span className="text-rose-600 font-bold">{d.outlier_count.toLocaleString()}</span> outliers ({d.outlier_pct.toFixed(1)}%)
      </p>
      <p className="text-slate-500 text-xs mt-1">Method: {d.method}</p>
      {d.iqr_lower_bound != null && d.iqr_upper_bound != null && (
        <p className="text-slate-500 text-xs">
          IQR bounds: [{d.iqr_lower_bound.toFixed(2)}, {d.iqr_upper_bound.toFixed(2)}]
        </p>
      )}
    </div>
  )
}

export function AnomalyChart({ columnReports, totalRows }: AnomalyChartProps) {
  if (!columnReports || columnReports.length === 0) {
    return (
      <div className="text-slate-500 py-8 text-center bg-slate-50 rounded-2xl border border-slate-200 text-xs">
        No anomalies detected — data looks clean!
      </div>
    )
  }

  const data = [...columnReports]
    .filter(c => c.outlier_count > 0)
    .sort((a, b) => b.outlier_count - a.outlier_count)

  if (data.length === 0) {
    return (
      <div className="text-emerald-700 py-8 text-center bg-emerald-50 rounded-2xl border border-emerald-200 text-xs font-semibold flex items-center justify-center gap-2">
        <CheckCircle2 className="w-4 h-4 text-emerald-600" />
        <span>No outliers detected in any column</span>
      </div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <ResponsiveContainer width="100%" height={Math.max(200, data.length * 48 + 60)}>
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 10, right: 30, left: 10, bottom: 10 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
          <XAxis
            type="number"
            tick={{ fill: '#64748b', fontSize: 11 }}
            axisLine={{ stroke: '#cbd5e1' }}
          />
          <YAxis
            dataKey="column_name"
            type="category"
            width={120}
            tick={{ fill: '#334155', fontSize: 12, fontFamily: 'monospace' }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(99,102,241,0.05)' }} />
          <Bar dataKey="outlier_count" radius={[0, 8, 8, 0]} maxBarSize={28}>
            {data.map((_, index) => (
              <Cell key={index} fill={ANOMALY_COLORS[index % ANOMALY_COLORS.length]} fillOpacity={0.85} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      <div className="flex items-center justify-center gap-6 mt-4 text-xs text-slate-500">
        <span>Total rows: <strong className="text-slate-900">{totalRows.toLocaleString()}</strong></span>
        <span>Columns with outliers: <strong className="text-rose-600">{data.length}</strong></span>
      </div>
    </motion.div>
  )
}
