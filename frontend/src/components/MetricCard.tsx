import { ReactNode } from 'react'
import { motion } from 'framer-motion'

export function MetricCard({ title, value, icon }: { title: string, value: number | string | undefined, icon?: ReactNode }) {
  return (
    <motion.div 
      whileHover={{ y: -2 }}
      className="bg-white border border-slate-200 rounded-2xl p-5 flex items-center gap-4 shadow-xs hover:border-indigo-200 hover:shadow-md transition-all cursor-default"
    >
      {icon && (
        <div className="w-11 h-11 rounded-xl bg-indigo-50 border border-indigo-100 text-indigo-600 flex items-center justify-center shrink-0">
          {icon}
        </div>
      )}
      <div>
        <p className="text-slate-500 text-xs font-semibold uppercase tracking-wider mb-1">{title}</p>
        <p className="text-2xl font-bold text-slate-900">{value ?? '-'}</p>
      </div>
    </motion.div>
  )
}
