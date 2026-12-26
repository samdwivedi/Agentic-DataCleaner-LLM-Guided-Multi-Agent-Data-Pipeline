import React from 'react'
import clsx from 'clsx'

export type IllustrationKind =
  | 'empty_datasets'
  | 'cleaning_success'
  | 'file_upload'
  | 'ai_analysis'
  | 'no_search_results'
  | 'no_activity'
  | 'processing'
  | 'error_recovery'

export interface BrandIllustrationProps {
  kind: IllustrationKind
  theme?: 'light' | 'dark'
  size?: 'sm' | 'md' | 'lg'
  className?: string
  title?: string
}

const SIZE_CLASSES: Record<NonNullable<BrandIllustrationProps['size']>, string> = {
  sm: 'w-14 h-14',
  md: 'w-20 h-20',
  lg: 'w-24 h-24',
}

/**
 * Original, lightweight SVG state illustrations calibrated for AgenticData's
 * geometric brand aesthetic across both light and dark workspace surfaces.
 */
export function BrandIllustration({
  kind,
  theme = 'light',
  size = 'md',
  className,
  title,
}: BrandIllustrationProps) {
  const isDark = theme === 'dark'
  const cardFill = isDark ? '#1E293B' : '#FFFFFF'
  const surfaceFill = isDark ? '#0F172A' : '#F8FAFC'
  const borderStroke = isDark ? '#475569' : '#CBD5E1'
  const mutedStroke = isDark ? '#64748B' : '#94A3B8'
  const brandFill = isDark ? '#8B5CF6' : '#6D28D9'
  const brandSoft = isDark ? 'rgba(139, 92, 246, 0.18)' : '#F5F3FF'
  const brandStroke = isDark ? '#A78BFA' : '#7C3AED'
  const successStroke = '#059669'
  const successFill = isDark ? 'rgba(16, 185, 129, 0.16)' : '#ECFDF5'
  const warningStroke = '#D97706'
  const errorStroke = '#DC2626'
  const errorFill = isDark ? 'rgba(220, 38, 38, 0.16)' : '#FEF2F2'

  const ariaProps = title
    ? { role: 'img' as const, 'aria-label': title }
    : { 'aria-hidden': true as const }

  return (
    <svg
      viewBox="0 0 96 96"
      fill="none"
      className={clsx(SIZE_CLASSES[size], 'shrink-0 mx-auto', className)}
      {...ariaProps}
    >
      {/* Shared subtle geometric backing */}
      <rect x="8" y="8" width="80" height="80" rx="20" fill={surfaceFill} stroke={borderStroke} strokeWidth="1.25" />

      {kind === 'empty_datasets' && (
        <>
          <rect x="22" y="24" width="52" height="44" rx="6" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          <path d="M22 35H74" stroke={borderStroke} strokeWidth="1.5" />
          <path d="M39 35V68M57 35V68" stroke={borderStroke} strokeWidth="1.25" strokeDasharray="3 2.5" />
          <rect x="28" y="28" width="12" height="3.5" rx="1.75" fill={brandStroke} fillOpacity="0.45" />
          <rect x="44" y="28" width="14" height="3.5" rx="1.75" fill={mutedStroke} fillOpacity="0.4" />
          <circle cx="66" cy="64" r="12" fill={brandSoft} stroke={brandStroke} strokeWidth="1.5" />
          <path d="M66 59V69M61 64H71" stroke={brandFill} strokeWidth="2" strokeLinecap="round" />
        </>
      )}

      {kind === 'cleaning_success' && (
        <>
          <rect x="20" y="22" width="52" height="46" rx="6" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          <path d="M20 33H72M36 33V68M54 33V68" stroke={borderStroke} strokeWidth="1.25" />
          <rect x="25" y="39" width="7" height="3" rx="1.5" fill={brandStroke} fillOpacity="0.6" />
          <rect x="41" y="39" width="8" height="3" rx="1.5" fill={successStroke} fillOpacity="0.6" />
          <rect x="25" y="48" width="7" height="3" rx="1.5" fill={mutedStroke} fillOpacity="0.5" />
          <rect x="41" y="48" width="8" height="3" rx="1.5" fill={brandStroke} fillOpacity="0.6" />
          <circle cx="66" cy="62" r="13" fill={successFill} stroke={successStroke} strokeWidth="1.75" />
          <path d="M60.5 62L64.3 65.8L71.8 58.2" stroke={successStroke} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        </>
      )}

      {kind === 'file_upload' && (
        <>
          <rect x="20" y="26" width="56" height="46" rx="8" fill={cardFill} stroke={brandStroke} strokeWidth="1.5" strokeDasharray="4 3" />
          <rect x="34" y="18" width="28" height="10" rx="5" fill={brandSoft} stroke={brandStroke} strokeWidth="1.25" />
          <path d="M48 56V36M41.5 42.5L48 36L54.5 42.5" stroke={brandFill} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          <rect x="32" y="61" width="32" height="4" rx="2" fill={brandStroke} fillOpacity="0.35" />
        </>
      )}

      {kind === 'ai_analysis' && (
        <>
          <rect x="20" y="22" width="56" height="48" rx="6" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          {/* Precision normal/anomaly curve */}
          <path
            d="M25 57C31 57 35 33 44 33C53 33 57 57 71 57"
            stroke={brandFill}
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <path d="M25 61H71" stroke={borderStroke} strokeWidth="1.25" />
          <circle cx="44" cy="33" r="3" fill={brandFill} />
          <circle cx="62" cy="48" r="3" fill={cardFill} stroke={warningStroke} strokeWidth="2" />
          <path d="M44 26V30" stroke={brandStroke} strokeWidth="1.5" strokeLinecap="round" />
        </>
      )}

      {kind === 'no_search_results' && (
        <>
          <rect x="22" y="26" width="44" height="36" rx="6" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          <path d="M29 36H48M29 44H56M29 52H42" stroke={mutedStroke} strokeWidth="2" strokeLinecap="round" strokeOpacity="0.55" />
          <circle cx="60" cy="54" r="12" fill={brandSoft} stroke={brandStroke} strokeWidth="1.75" />
          <path d="M68.5 62.5L76 70" stroke={brandFill} strokeWidth="2.4" strokeLinecap="round" />
          <path d="M56.5 54H63.5" stroke={brandFill} strokeWidth="1.8" strokeLinecap="round" />
        </>
      )}

      {kind === 'no_activity' && (
        <>
          <rect x="22" y="22" width="52" height="52" rx="8" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          <path d="M35 35V61" stroke={borderStroke} strokeWidth="1.75" strokeDasharray="3 3" />
          <circle cx="35" cy="35" r="3.5" fill={brandSoft} stroke={brandStroke} strokeWidth="1.5" />
          <circle cx="35" cy="48" r="3.5" fill={surfaceFill} stroke={mutedStroke} strokeWidth="1.5" />
          <circle cx="35" cy="61" r="3.5" fill={surfaceFill} stroke={mutedStroke} strokeWidth="1.5" />
          <rect x="44" y="33" width="22" height="4" rx="2" fill={brandStroke} fillOpacity="0.35" />
          <rect x="44" y="46" width="18" height="4" rx="2" fill={mutedStroke} fillOpacity="0.3" />
          <rect x="44" y="59" width="14" height="4" rx="2" fill={mutedStroke} fillOpacity="0.25" />
        </>
      )}

      {kind === 'processing' && (
        <>
          <circle cx="48" cy="48" r="24" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          <path d="M48 24A24 24 0 0 1 72 48" stroke={brandFill} strokeWidth="2.5" strokeLinecap="round" />
          <path d="M41.5 55L48 39L54.5 55" stroke={brandFill} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M43.8 50.5H52.2" stroke={brandStroke} strokeWidth="2" strokeLinecap="round" />
          <circle cx="48" cy="39" r="2" fill={brandFill} />
        </>
      )}

      {kind === 'error_recovery' && (
        <>
          <rect x="20" y="24" width="56" height="46" rx="7" fill={cardFill} stroke={borderStroke} strokeWidth="1.5" />
          <path
            d="M36 42A12 12 0 1 1 38 56"
            stroke={brandFill}
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <path d="M32 39L36 43L40.5 39" stroke={brandFill} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="66" cy="60" r="11" fill={errorFill} stroke={errorStroke} strokeWidth="1.75" />
          <path d="M66 55.5V60.5M66 64V64.5" stroke={errorStroke} strokeWidth="2.2" strokeLinecap="round" />
        </>
      )}
    </svg>
  )
}

