'use client'

import { getToolMeta } from '@/lib/api'
import {
  Search,
  Globe,
  Calculator,
  Database,
  FolderTree,
  Terminal,
  Info,
  Settings,
  Brain,
} from 'lucide-react'

function renderToolIcon(tool: string, className = 'w-3.5 h-3.5 shrink-0') {
  switch (tool) {
    case 'web_search':
      return <Search className={className} />
    case 'web_scraper':
      return <Globe className={className} />
    case 'calculator':
      return <Calculator className={className} />
    case 'database_query':
      return <Database className={className} />
    case 'database_schema':
      return <FolderTree className={className} />
    case 'code_executor':
      return <Terminal className={className} />
    case 'info':
      return <Info className={className} />
    default:
      return <Settings className={className} />
  }
}

interface ToolBadgeProps {
  tool: string
  animated?: boolean
}

export function ToolBadge({ tool, animated = false }: ToolBadgeProps) {
  const meta = getToolMeta(tool)
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border
        transition-all duration-200 ${animated ? 'animate-pulse-soft' : ''}`}
      style={{
        backgroundColor: `${meta.color}14`,
        borderColor: `${meta.color}40`,
        color: meta.color,
      }}
    >
      {renderToolIcon(tool, 'w-3.5 h-3.5 shrink-0')}
      <span>{meta.label}</span>
    </span>
  )
}

interface ToolActivityProps {
  tools: string[]
  isThinking?: boolean
}

export function ToolActivity({ tools, isThinking }: ToolActivityProps) {
  if (!isThinking && tools.length === 0) return null

  return (
    <div className="flex flex-wrap items-center gap-2 mt-2">
      {isThinking && tools.length === 0 && (
        <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
          <Brain className="w-4 h-4 text-indigo-600 animate-pulse" />
          <span>Thinking…</span>
        </div>
      )}
      {tools.map((t) => (
        <ToolBadge key={t} tool={t} animated={isThinking} />
      ))}
    </div>
  )
}

export { renderToolIcon }
