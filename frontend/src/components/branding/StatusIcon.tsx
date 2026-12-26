import React from 'react'
import clsx from 'clsx'
import { AlertCircle, AlertTriangle, CheckCircle2, Clock, Info, Loader2 } from 'lucide-react'
import { ICON_SIZE_CLASSES, ICON_STROKE_WIDTH, IconSizeKey } from '@/design-system/tokens'

export type StatusKind = 'success' | 'verified' | 'warning' | 'error' | 'info' | 'pending' | 'running'

export interface StatusIconProps {
  status: StatusKind
  size?: IconSizeKey
  withContainer?: boolean
  className?: string
  ariaLabel?: string
}

const STATUS_STYLE: Record<
  StatusKind,
  { color: string; container: string; Icon: React.ComponentType<any>; spin?: boolean }
> = {
  success: {
    color: 'text-emerald-600',
    container: 'bg-emerald-50 border-emerald-200 text-emerald-700',
    Icon: CheckCircle2,
  },
  verified: {
    color: 'text-emerald-600',
    container: 'bg-emerald-50 border-emerald-200 text-emerald-700',
    Icon: CheckCircle2,
  },
  warning: {
    color: 'text-amber-600',
    container: 'bg-amber-50 border-amber-200 text-amber-700',
    Icon: AlertTriangle,
  },
  error: {
    color: 'text-rose-600',
    container: 'bg-rose-50 border-rose-200 text-rose-700',
    Icon: AlertCircle,
  },
  info: {
    color: 'text-sky-600',
    container: 'bg-sky-50 border-sky-200 text-sky-700',
    Icon: Info,
  },
  pending: {
    color: 'text-amber-600',
    container: 'bg-amber-50 border-amber-200 text-amber-700',
    Icon: Clock,
  },
  running: {
    color: 'text-violet-700',
    container: 'bg-violet-50 border-violet-200 text-violet-700',
    Icon: Loader2,
    spin: true,
  },
}

/**
 * Semantic status icon component enforcing standardized sizing and accessible tones.
 */
export function StatusIcon({
  status,
  size = 'sm',
  withContainer = false,
  className,
  ariaLabel,
}: StatusIconProps) {
  const cfg = STATUS_STYLE[status]
  const IconComp = cfg.Icon
  const glyph = (
    <IconComp
      className={clsx(
        ICON_SIZE_CLASSES[size],
        !withContainer && cfg.color,
        cfg.spin && 'animate-spin',
        'shrink-0',
        !withContainer && className
      )}
      strokeWidth={ICON_STROKE_WIDTH}
      aria-hidden={!ariaLabel}
      aria-label={ariaLabel}
    />
  )

  if (!withContainer) return glyph

  return (
    <span
      className={clsx(
        'inline-flex items-center justify-center rounded-lg border p-1.5 shrink-0',
        cfg.container,
        className
      )}
    >
      {glyph}
    </span>
  )
}

