import React from 'react'
import clsx from 'clsx'
import { BrandSymbol } from './BrandSymbol'

export interface BrandLogoProps {
  size?: 'xs' | 'sm' | 'md' | 'lg'
  variant?: 'light' | 'dark' | 'monochrome'
  layout?: 'horizontal' | 'stacked' | 'compact'
  showText?: boolean
  subtitle?: string
  className?: string
}

const SYMBOL_MAP: Record<NonNullable<BrandLogoProps['size']>, 'xs' | 'sm' | 'md' | 'lg'> = {
  xs: 'xs',
  sm: 'sm',
  md: 'md',
  lg: 'lg',
}

const TEXT_SIZE_MAP: Record<NonNullable<BrandLogoProps['size']>, string> = {
  xs: 'text-xs',
  sm: 'text-[13px]',
  md: 'text-[15px]',
  lg: 'text-lg',
}

/**
 * Unified AgenticData Brand Logo component supporting horizontal, stacked,
 * and compact sidebar lockups in light, dark, and monochrome variants.
 */
export function BrandLogo({
  size = 'md',
  variant = 'light',
  layout = 'horizontal',
  showText = true,
  subtitle,
  className,
}: BrandLogoProps) {
  const effectiveShowText = layout === 'compact' ? false : showText
  const symbolSize = layout === 'compact' ? 'sm' : SYMBOL_MAP[size]

  const wordmark = effectiveShowText && (
    <span
      className={clsx(
        TEXT_SIZE_MAP[size],
        'font-bold tracking-tight leading-none select-none',
        variant === 'dark'
          ? 'text-white'
          : variant === 'monochrome'
          ? 'text-slate-900'
          : 'text-slate-900'
      )}
    >
      Agentic
      <span
        className={
          variant === 'dark'
            ? 'text-violet-300'
            : variant === 'monochrome'
            ? 'text-slate-900'
            : 'text-violet-700'
        }
      >
        Data
      </span>
    </span>
  )

  if (layout === 'stacked') {
    return (
      <div
        className={clsx('inline-flex flex-col items-center gap-2.5 text-center shrink-0', className)}
        aria-label="AgenticData"
      >
        <BrandSymbol size={size === 'lg' ? 'xl' : 'lg'} variant={variant} decorative />
        <div className="space-y-0.5">
          {wordmark}
          {subtitle && (
            <p
              className={clsx(
                'text-[11px] font-medium',
                variant === 'dark' ? 'text-slate-400' : 'text-slate-500'
              )}
            >
              {subtitle}
            </p>
          )}
        </div>
      </div>
    )
  }

  return (
    <div
      className={clsx('inline-flex items-center gap-2.5 shrink-0', className)}
      aria-label={effectiveShowText ? undefined : 'AgenticData'}
    >
      <BrandSymbol size={symbolSize} variant={variant} decorative />
      {effectiveShowText && (
        <div className="flex flex-col">
          {wordmark}
          {subtitle && (
            <span
              className={clsx(
                'text-[10px] font-medium leading-tight mt-0.5',
                variant === 'dark' ? 'text-slate-400' : 'text-slate-500'
              )}
            >
              {subtitle}
            </span>
          )}
        </div>
      )}
    </div>
  )
}

