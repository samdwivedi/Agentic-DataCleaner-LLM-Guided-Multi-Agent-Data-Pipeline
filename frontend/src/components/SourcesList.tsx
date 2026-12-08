'use client'

import { Source, getToolMeta } from '@/lib/api'
import { ExternalLink } from 'lucide-react'
import { renderToolIcon } from './ToolBadge'

interface SourcesListProps {
  sources: Source[]
}

export function SourcesList({ sources }: SourcesListProps) {
  if (!sources || sources.length === 0) return null

  return (
    <div className="mt-2">
      <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
        Sources
      </p>
      <div className="flex flex-col gap-1.5">
        {sources.map((s, i) => {
          const meta = getToolMeta(s.tool)
          let hostname = ''
          try { hostname = new URL(s.url).hostname.replace('www.', '') } catch {}
          return (
            <a
              key={i}
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2.5 px-3 py-2 rounded-xl border border-slate-200
                bg-slate-50 hover:bg-indigo-50/50 hover:border-indigo-200
                transition-all duration-200 group text-sm"
            >
              <span className="shrink-0" style={{ color: meta.color }}>
                {renderToolIcon(s.tool, 'w-3.5 h-3.5')}
              </span>
              <span className="text-slate-700 group-hover:text-indigo-700 truncate flex-1 font-mono text-xs">
                {hostname || s.url}
              </span>
              <ExternalLink className="w-3.5 h-3.5 text-slate-400 group-hover:text-indigo-600 shrink-0 transition-colors" />
            </a>
          )
        })}
      </div>
    </div>
  )
}
