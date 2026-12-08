'use client'

import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'

interface QualityScoreGaugeProps {
  scoreBefore: number
  scoreAfter: number
  label?: string
}

function scoreColor(score: number): string {
  if (score >= 80) return '#059669'
  if (score >= 60) return '#d97706'
  if (score >= 40) return '#ea580c'
  return '#dc2626'
}

export function QualityScoreGauge({ scoreBefore, scoreAfter, label = 'Quality Score' }: QualityScoreGaugeProps) {
  const [animatedScore, setAnimatedScore] = useState(0)
  const improvement = scoreAfter - scoreBefore

  useEffect(() => {
    const duration = 1200
    const startTime = Date.now()
    const endVal = scoreAfter

    const animate = () => {
      const elapsed = Date.now() - startTime
      const progress = Math.min(elapsed / duration, 1)
      const eased = 1 - Math.pow(1 - progress, 3)
      setAnimatedScore(endVal * eased)
      if (progress < 1) requestAnimationFrame(animate)
    }
    requestAnimationFrame(animate)
  }, [scoreAfter])

  const radius = 80
  const strokeWidth = 12
  const circumference = Math.PI * radius
  const normalizedScore = Math.min(Math.max(animatedScore, 0), 100)
  const strokeDashoffset = circumference - (normalizedScore / 100) * circumference
  const cx = 100
  const cy = 95

  const afterColor = scoreColor(scoreAfter)
  const beforeColor = scoreColor(scoreBefore)

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.92 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.45 }}
      className="flex flex-col items-center"
    >
      <svg width="200" height="120" viewBox="0 0 200 120">
        <defs>
          <linearGradient id="gauge-gradient-after" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor={afterColor} stopOpacity="0.7" />
            <stop offset="100%" stopColor={afterColor} />
          </linearGradient>
        </defs>

        {/* Track */}
        <path
          d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
          fill="none"
          stroke="#e2e8f0"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
        />

        {/* Before score (reference arc) */}
        <path
          d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
          fill="none"
          stroke={beforeColor}
          strokeOpacity="0.25"
          strokeWidth={strokeWidth - 4}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference - (scoreBefore / 100) * circumference}
        />

        {/* After score (main arc) */}
        <path
          d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
          fill="none"
          stroke="url(#gauge-gradient-after)"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          style={{ transition: 'stroke-dashoffset 1.2s cubic-bezier(0.4, 0, 0.2, 1)' }}
        />

        <text x={cx} y={cy - 15} textAnchor="middle" fill="#0f172a" style={{ fontSize: '32px', fontWeight: 800 }}>
          {Math.round(animatedScore)}
        </text>
        <text x={cx} y={cy + 5} textAnchor="middle" fill="#64748b" style={{ fontSize: '11px', fontWeight: 600 }}>
          / 100
        </text>
      </svg>

      <p className="text-xs font-semibold text-slate-600 mt-1">{label}</p>

      <div className="flex items-center gap-4 mt-3">
        <div className="text-center">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">Before</p>
          <p className="text-lg font-bold" style={{ color: beforeColor }}>{scoreBefore.toFixed(1)}</p>
        </div>
        <div className="text-slate-300">→</div>
        <div className="text-center">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">After</p>
          <p className="text-lg font-bold" style={{ color: afterColor }}>{scoreAfter.toFixed(1)}</p>
        </div>
        <div className={`px-2.5 py-1 rounded-full text-xs font-bold border ${
          improvement >= 0 ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-rose-50 text-rose-700 border-rose-200'
        }`}>
          {improvement >= 0 ? '+' : ''}{improvement.toFixed(1)}
        </div>
      </div>
    </motion.div>
  )
}
