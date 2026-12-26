import React from 'react'
import clsx from 'clsx'

export interface BrandSymbolProps {
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl'
  variant?: 'light' | 'dark' | 'monochrome'
  surface?: 'badge' | 'plain'
  decorative?: boolean
  className?: string
}

const BOX_SIZE_MAP: Record<NonNullable<BrandSymbolProps['size']>, string> = {
  xs: 'w-6 h-6 rounded-md',
  sm: 'w-7 h-7 rounded-lg',
  md: 'w-8 h-8 rounded-lg',
  lg: 'w-10 h-10 rounded-xl',
  xl: 'w-12 h-12 rounded-2xl',
}

const MARK_SIZE_MAP: Record<NonNullable<BrandSymbolProps['size']>, string> = {
  xs: 'w-4 h-4',
  sm: 'w-[18px] h-[18px]',
  md: 'w-5 h-5',
  lg: 'w-6 h-6',
  xl: 'w-7 h-7',
}

/**
 * AgenticData geometric brand symbol: the Precision A-Delta Lattice.
 * Convergence rails meet at an intelligent apex node while a deterministic
 * crossbar gate verifies data quality before emission.
 */
export function BrandSymbol({
  size = 'md',
  variant = 'light',
  surface = 'badge',
  decorative = false,
  className,
}: BrandSymbolProps) {
  const isMono = variant === 'monochrome'
  const isDark = variant === 'dark'

  const glyphSvg = (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      role={decorative ? undefined : 'img'}
      aria-hidden={decorative ? 'true' : undefined}
      aria-label={decorative ? undefined : 'AgenticData Brand Mark'}
      className={clsx(
        surface === 'plain' ? BOX_SIZE_MAP[size] : MARK_SIZE_MAP[size],
        surface === 'badge'
          ? isMono
            ? 'text-slate-900'
            : 'text-white'
          : isMono
          ? 'text-slate-900'
          : isDark
          ? 'text-violet-300'
          : 'text-violet-700',
        surface === 'plain' && className
      )}
    >
      {/* A-Delta convergence rails */}
      <path
        d="M5.5 18.5L12 5.2L18.5 18.5"
        stroke="currentColor"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Deterministic verification crossbar */}
      <path
        d="M7.8 14H16.2"
        stroke="currentColor"
        strokeOpacity={surface === 'badge' && !isMono ? 0.85 : 0.7}
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      {/* Apex reasoning node */}
      <circle cx="12" cy="5.2" r="1.9" fill="currentColor" />
      {/* Center verification lock */}
      <rect x="10.4" y="12.4" width="3.2" height="3.2" rx="0.8" fill="currentColor" />
      {/* Base tabular anchors */}
      <circle cx="5.5" cy="18.5" r="1.35" fill="currentColor" fillOpacity="0.8" />
      <circle cx="18.5" cy="18.5" r="1.35" fill="currentColor" fillOpacity="0.8" />
    </svg>
  )

  if (surface === 'plain') {
    return glyphSvg
  }

  return (
    <span
      className={clsx(
        BOX_SIZE_MAP[size],
        'inline-flex items-center justify-center shrink-0 transition-colors',
        isMono
          ? 'bg-transparent border-[1.5px] border-slate-900'
          : isDark
          ? 'bg-violet-600 ring-1 ring-inset ring-violet-300/35 shadow-xs'
          : 'bg-gradient-to-br from-violet-700 to-violet-900 ring-1 ring-inset ring-white/15 shadow-xs',
        className
      )}
    >
      {glyphSvg}
    </span>
  )
}

