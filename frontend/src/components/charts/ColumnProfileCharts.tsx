'use client'

import { motion } from 'framer-motion'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from 'recharts'

interface NumericalStats {
  mean: number
  median: number
  std: number
  min: number
  max: number
  q1: number
  q3: number
  iqr: number
  skewness: number
  kurtosis: number
}

interface CategoryFrequency {
  value: string
  count: number
  frequency: number
}

interface CategoricalStats {
  top_values: CategoryFrequency[]
  mode: string | null
  mode_count: number
}

interface ColumnProfile {
  name: string
  dtype: string
  inferred_type: string
  row_count: number
  missing_count: number
  missing_pct: number
  unique_count: number
  numerical_stats?: NumericalStats | null
  categorical_stats?: CategoricalStats | null
}

interface ColumnProfileChartsProps {
  columns: ColumnProfile[]
}

const NUM_COLORS = ['#6366f1', '#4f46e5', '#8b5cf6', '#7c3aed', '#a855f7', '#0ea5e9']
const CAT_COLORS = ['#0ea5e9', '#06b6d4', '#14b8a6', '#10b981', '#22c55e', '#84cc16', '#eab308', '#f97316']

function NumBoxPlotTooltip({ active, payload }: any) {
  if (!active || !payload?.[0]) return null
  const d = payload[0].payload
  return (
    <div className="bg-white border border-slate-200 rounded-xl px-3.5 py-2.5 shadow-lg text-xs">
      <p className="text-slate-600">{d.label}: <span className="text-slate-900 font-bold">{d.value?.toFixed(2)}</span></p>
    </div>
  )
}

function NumericColumnViz({ col }: { col: ColumnProfile }) {
  const stats = col.numerical_stats
  if (!stats) return null

  const data = [
    { label: 'Min', value: stats.min },
    { label: 'Q1', value: stats.q1 },
    { label: 'Median', value: stats.median },
    { label: 'Mean', value: stats.mean },
    { label: 'Q3', value: stats.q3 },
    { label: 'Max', value: stats.max },
  ]

  return (
    <div>
      <ResponsiveContainer width="100%" height={140}>
        <BarChart data={data} margin={{ top: 5, right: 5, left: 5, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis
            dataKey="label"
            tick={{ fill: '#64748b', fontSize: 10 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis hide />
          <Tooltip content={<NumBoxPlotTooltip />} cursor={{ fill: 'rgba(99,102,241,0.05)' }} />
          <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={30}>
            {data.map((_, i) => (
              <Cell key={i} fill={NUM_COLORS[i % NUM_COLORS.length]} fillOpacity={0.85} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      <div className="grid grid-cols-3 gap-2 mt-2 text-[11px] text-slate-500">
        <div>σ = <span className="text-slate-800 font-mono font-semibold">{stats.std.toFixed(2)}</span></div>
        <div>IQR = <span className="text-slate-800 font-mono font-semibold">{stats.iqr.toFixed(2)}</span></div>
        <div>Skew = <span className="text-slate-800 font-mono font-semibold">{stats.skewness.toFixed(2)}</span></div>
      </div>
    </div>
  )
}

function CategoricalColumnViz({ col }: { col: ColumnProfile }) {
  const stats = col.categorical_stats
  if (!stats || !stats.top_values || stats.top_values.length === 0) return null

  const data = stats.top_values.slice(0, 8).map(v => ({
    name: String(v.value).length > 20 ? String(v.value).slice(0, 18) + '…' : String(v.value),
    count: v.count,
    frequency: v.frequency,
  }))

  return (
    <div>
      <ResponsiveContainer width="100%" height={Math.max(100, data.length * 24 + 30)}>
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 5, right: 10, left: 5, bottom: 5 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
          <XAxis type="number" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
          <YAxis
            dataKey="name"
            type="category"
            width={100}
            tick={{ fill: '#334155', fontSize: 10 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            content={({ active, payload }: any) => {
              if (!active || !payload?.[0]) return null
              const d = payload[0].payload
              return (
                <div className="bg-white border border-slate-200 rounded-xl px-3 py-2 shadow-lg text-xs">
                  <p className="text-slate-900 font-semibold">{d.name}</p>
                  <p className="text-slate-600">{d.count.toLocaleString()} ({(d.frequency * 100).toFixed(1)}%)</p>
                </div>
              )
            }}
            cursor={{ fill: 'rgba(14,165,233,0.06)' }}
          />
          <Bar dataKey="count" radius={[0, 6, 6, 0]} maxBarSize={18}>
            {data.map((_, i) => (
              <Cell key={i} fill={CAT_COLORS[i % CAT_COLORS.length]} fillOpacity={0.85} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>

      {stats.mode && (
        <p className="text-[11px] text-slate-500 mt-1">
          Mode: <span className="text-sky-700 font-mono font-semibold">{String(stats.mode)}</span> ({stats.mode_count.toLocaleString()})
        </p>
      )}
    </div>
  )
}

function typeBadgeColor(type: string): string {
  const map: Record<string, string> = {
    numeric_int: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    numeric_float: 'bg-violet-50 text-violet-700 border-violet-200',
    categorical: 'bg-sky-50 text-sky-700 border-sky-200',
    boolean: 'bg-amber-50 text-amber-700 border-amber-200',
    datetime: 'bg-pink-50 text-pink-700 border-pink-200',
    text: 'bg-slate-100 text-slate-700 border-slate-200',
    id_candidate: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    constant: 'bg-rose-50 text-rose-700 border-rose-200',
  }
  return map[type] || 'bg-slate-100 text-slate-700 border-slate-200'
}

export function ColumnProfileCharts({ columns }: ColumnProfileChartsProps) {
  if (!columns || columns.length === 0) return null

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {columns.map((col, i) => (
        <motion.div
          key={col.name}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.04, duration: 0.3 }}
          className="bg-slate-50/70 border border-slate-200 rounded-2xl p-5 hover:border-indigo-200 hover:bg-white transition-all"
        >
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2 min-w-0">
              <h5 className="text-sm font-bold font-mono text-slate-900 truncate">{col.name}</h5>
              <span className={`text-[10px] px-2 py-0.5 rounded-full border font-semibold shrink-0 ${typeBadgeColor(col.inferred_type)}`}>
                {col.inferred_type}
              </span>
            </div>
            <span className="text-[10px] text-slate-500 font-mono shrink-0 ml-2">{col.dtype}</span>
          </div>

          <div className="flex gap-4 mb-3 text-[11px]">
            <div>
              <span className="text-slate-500">Unique: </span>
              <span className="text-slate-900 font-semibold">{col.unique_count.toLocaleString()}</span>
            </div>
            <div>
              <span className="text-slate-500">Missing: </span>
              <span className={col.missing_pct > 0 ? 'text-amber-600 font-semibold' : 'text-emerald-600 font-semibold'}>
                {col.missing_pct.toFixed(1)}%
              </span>
            </div>
            <div>
              <span className="text-slate-500">Rows: </span>
              <span className="text-slate-700 font-medium">{col.row_count.toLocaleString()}</span>
            </div>
          </div>

          {col.numerical_stats && <NumericColumnViz col={col} />}
          {col.categorical_stats && <CategoricalColumnViz col={col} />}
          {!col.numerical_stats && !col.categorical_stats && (
            <p className="text-xs text-slate-400 py-4 text-center">No distribution data available</p>
          )}
        </motion.div>
      ))}
    </div>
  )
}
