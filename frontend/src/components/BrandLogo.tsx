import React from 'react'
import clsx from 'clsx'

interface BrandLogoProps {
  size?: 'sm' | 'md' | 'lg'
  variant?: 'light' | 'dark'
  showText?: boolean
  className?: string
}

/**
 * Unified AgenticData brand mark and wordmark rendered consistently across
 * navigation, footer, and authentication surfaces.
 */
export function BrandLogo({
  size = 'md',
  variant = 'light',
  showText = true,
  className,
}: BrandLogoProps) {
  const iconBoxClasses =
    size === 'sm'
      ? 'w-7 h-7 rounded-lg'
      : size === 'lg'
      ? 'w-10 h-10 rounded-xl'
      : 'w-8 h-8 rounded-lg'

  const svgClasses =
    size === 'sm' ? 'w-4 h-4' : size === 'lg' ? 'w-5 h-5' : 'w-4.5 h-4.5'

  const textSizeClasses =
    size === 'sm'
      ? 'text-xs'
      : size === 'lg'
      ? 'text-base'
      : 'text-sm'

  return (
    <div className={clsx('inline-flex items-center gap-2.5 shrink-0', className)}>
      <div
        className={clsx(
          iconBoxClasses,
          'bg-gradient-to-br from-violet-700 via-violet-600 to-indigo-600 flex items-center justify-center shadow-xs ring-1 ring-inset ring-white/20 shrink-0'
        )}
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
          className={clsx(svgClasses, 'text-white')}
        >
          {/* Outer hexagonal data-governance frame */}
          <path
            d="M12 2.5L20 7V17L12 21.5L4 17V7L12 2.5Z"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinejoin="round"
          />
          {/* Connected node bars representing structured profiling & deterministic pipeline */}
          <path
            d="M12 2.5V8.5M20 7L14.8 10M4 7L9.2 10M12 21.5V15.5"
            stroke="currentColor"
            strokeOpacity="0.6"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          {/* Verified diamond core */}
          <path
            d="M12 8.2L15.4 12L12 15.8L8.6 12L12 8.2Z"
            fill="currentColor"
          />
        </svg>
      </div>

      {showText && (
        <span
          className={clsx(
            textSizeClasses,
            'font-bold tracking-tight',
            variant === 'dark' ? 'text-white' : 'text-slate-900'
          )}
        >
          Agentic
          <span className={variant === 'dark' ? 'text-violet-300' : 'text-violet-700'}>
            Data
          </span>
        </span>
      )}
    </div>
  )
}

