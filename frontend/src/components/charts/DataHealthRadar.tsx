'use client'

import { motion } from 'framer-motion'
import {
  Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer, Legend
} from 'recharts'

interface DataHealthRadarProps {
  before: {
    missing_pct: number
    duplicate_pct: number
    outlier_count: number
    quality_score: number
    columns_with_nulls: number
    column_count: number
  }
  after: {
    missing_pct: number
    duplicate_pct: number
    outlier_count: number
    quality_score: number
    columns_with_nulls: number
    column_count: number
  }
  totalRows: number
}

function normalizeMetric(value: number, max: number, lowerIsBetter: boolean): number {
  if (max === 0) return 100
  const raw = Math.min(value / max, 1)
  const score = lowerIsBetter ? (1 - raw) * 100 : raw * 100
  return Math.round(Math.max(0, Math.min(100, score)))
}

export function DataHealthRadar({ before, after, totalRows }: DataHealthRadarProps) {
  const dimensions = [
    {
      dimension: 'Completeness',
      before: normalizeMetric(before.missing_pct, 100, true),
      after: normalizeMetric(after.missing_pct, 100, true),
    },
    {
      dimension: 'Uniqueness',
      before: normalizeMetric(before.duplicate_pct, 100, true),
      after: normalizeMetric(after.duplicate_pct, 100, true),
    },
    {
      dimension: 'Anomaly Free',
      before: normalizeMetric(before.outlier_count, totalRows * 0.1, true),
      after: normalizeMetric(after.outlier_count, totalRows * 0.1, true),
    },
    {
      dimension: 'Quality Score',
      before: Math.round(before.quality_score),
      after: Math.round(after.quality_score),
    },
    {
      dimension: 'Column Health',
      before: before.column_count > 0
        ? normalizeMetric(before.columns_with_nulls, before.column_count, true)
        : 100,
      after: after.column_count > 0
        ? normalizeMetric(after.columns_with_nulls, after.column_count, true)
        : 100,
    },
  ]

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.5 }}
      className="flex flex-col items-center"
    >
      <ResponsiveContainer width="100%" height={320}>
        <RadarChart cx="50%" cy="50%" outerRadius="70%" data={dimensions}>
          <PolarGrid
            stroke="#e2e8f0"
            gridType="polygon"
          />
          <PolarAngleAxis
            dataKey="dimension"
            tick={{ fill: '#475569', fontSize: 11, fontWeight: 600 }}
          />
          <PolarRadiusAxis
            angle={90}
            domain={[0, 100]}
            tick={{ fill: '#94a3b8', fontSize: 9 }}
            axisLine={false}
          />
          <Radar
            name="Before"
            dataKey="before"
            stroke="#ef4444"
            fill="#ef4444"
            fillOpacity={0.12}
            strokeWidth={2}
            dot={{ r: 3, fill: '#ef4444' }}
          />
          <Radar
            name="After"
            dataKey="after"
            stroke="#10b981"
            fill="#10b981"
            fillOpacity={0.18}
            strokeWidth={2}
            dot={{ r: 3, fill: '#10b981' }}
          />
          <Legend
            wrapperStyle={{ fontSize: '12px', paddingTop: '10px', color: '#334155' }}
          />
        </RadarChart>
      </ResponsiveContainer>
    </motion.div>
  )
}
