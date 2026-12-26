'use client'

import { getToolMeta } from '@/lib/api'
import { AppIcon } from '@/components/branding'
import { DomainIconName, DOMAIN_ICON_MAP } from '@/design-system/icon-map'

function renderToolIcon(tool: string, className = 'w-3.5 h-3.5 shrink-0') {
  const iconName: DomainIconName =
    tool in DOMAIN_ICON_MAP ? (tool as DomainIconName) : 'settings'
  return <AppIcon name={iconName} size="xs" className={className} />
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
        backgroundColor: `${meta.color}12`,
        borderColor: `${meta.color}38`,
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
          <AppIcon name="model_config" size="sm" className="text-violet-700 animate-pulse" />
          <span>Reasoning on metadata…</span>
        </div>
      )}
      {tools.map((t) => (
        <ToolBadge key={t} tool={t} animated={isThinking} />
      ))}
    </div>
  )
}

export { renderToolIcon }
