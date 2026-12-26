import React from 'react'
import clsx from 'clsx'
import {
  CustomVectorKind,
  DOMAIN_ICON_MAP,
  DomainIconName,
} from '@/design-system/icon-map'
import {
  ICON_SIZE_CLASSES,
  ICON_STROKE_WIDTH,
  IconSizeKey,
} from '@/design-system/tokens'

export interface AppIconProps {
  name: DomainIconName | string
  size?: IconSizeKey
  filled?: boolean
  useCustomVector?: boolean
  className?: string
  ariaLabel?: string
}

function CustomDomainSvg({
  kind,
  className,
  filled,
  ariaLabel,
}: {
  kind: CustomVectorKind
  className: string
  filled?: boolean
  ariaLabel?: string
}) {
  const ariaProps = ariaLabel
    ? { role: 'img' as const, 'aria-label': ariaLabel }
    : { 'aria-hidden': true as const }

  switch (kind) {
    case 'missing_values':
      return (
        <svg viewBox="0 0 24 24" fill="none" className={className} {...ariaProps}>
          <rect
            x="3.5"
            y="4.5"
            width="17"
            height="15"
            rx="2.5"
            stroke="currentColor"
            strokeWidth={ICON_STROKE_WIDTH}
          />
          <path
            d="M9 4.5V19.5M15 4.5V19.5M3.5 10H20.5"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeOpacity="0.65"
          />
          {/* Dashed missing cell indicator */}
          <rect
            x="10.25"
            y="11.75"
            width="3.5"
            height="5.5"
            rx="0.75"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeDasharray="1.8 1.4"
            fill={filled ? 'currentColor' : 'none'}
            fillOpacity={filled ? 0.2 : 0}
          />
        </svg>
      )

    case 'anomalies':
      return (
        <svg viewBox="0 0 24 24" fill="none" className={className} {...ariaProps}>
          {/* Upper & lower statistical band rails */}
          <path
            d="M3 16.5H21"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeDasharray="2.5 2"
            strokeOpacity="0.55"
          />
          {/* Signal curve with sharp statistical excursion */}
          <path
            d="M3 14.5H7.5L10 11L12.5 4.5L15 15L17.5 13H21"
            stroke="currentColor"
            strokeWidth={ICON_STROKE_WIDTH}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle
            cx="12.5"
            cy="4.5"
            r="2"
            fill={filled ? 'currentColor' : '#FFFFFF'}
            stroke="currentColor"
            strokeWidth="1.6"
          />
        </svg>
      )

    case 'ai_cleaning':
      return (
        <svg viewBox="0 0 24 24" fill="none" className={className} {...ariaProps}>
          {/* Source noisy matrix -> deterministic transformation beam -> clean cell */}
          <rect
            x="3"
            y="5"
            width="6.5"
            height="14"
            rx="1.5"
            stroke="currentColor"
            strokeWidth={ICON_STROKE_WIDTH}
            strokeDasharray="2 1.5"
          />
          <path
            d="M11 12H14.5M13 9.5L15.5 12L13 14.5"
            stroke="currentColor"
            strokeWidth={ICON_STROKE_WIDTH}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect
            x="15.5"
            y="5"
            width="5.5"
            height="14"
            rx="1.5"
            stroke="currentColor"
            strokeWidth={ICON_STROKE_WIDTH}
            fill={filled ? 'currentColor' : 'none'}
            fillOpacity={filled ? 0.16 : 0}
          />
          <path d="M17.2 9.5H19.3M17.2 14.5H19.3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      )

    case 'model_config':
      return (
        <svg viewBox="0 0 24 24" fill="none" className={className} {...ariaProps}>
          {/* Precision 3-node model lattice */}
          <path
            d="M6.5 7.5L12 12M6.5 16.5L12 12M12 12H17.5"
            stroke="currentColor"
            strokeWidth={ICON_STROKE_WIDTH}
            strokeLinecap="round"
          />
          <circle cx="5.5" cy="7" r="2" stroke="currentColor" strokeWidth="1.6" fill={filled ? 'currentColor' : 'none'} />
          <circle cx="5.5" cy="17" r="2" stroke="currentColor" strokeWidth="1.6" fill={filled ? 'currentColor' : 'none'} />
          <circle cx="12" cy="12" r="2.3" fill="currentColor" />
          <rect x="16.5" y="9.5" width="4.5" height="5" rx="1.2" stroke="currentColor" strokeWidth="1.6" />
        </svg>
      )
  }
}

/**
 * Centralized domain icon wrapper guaranteeing uniform optical sizing, stroke weight,
 * and domain-specific semantics across AgenticData.
 */
export function AppIcon({
  name,
  size = 'sm',
  filled = false,
  useCustomVector = true,
  className,
  ariaLabel,
}: AppIconProps) {
  const entry = DOMAIN_ICON_MAP[name as DomainIconName]
  const sizeClass = ICON_SIZE_CLASSES[size]

  if (!entry) {
    const Fallback = DOMAIN_ICON_MAP.settings.lucideIcon
    return (
      <Fallback
        className={clsx(sizeClass, 'shrink-0', className)}
        strokeWidth={ICON_STROKE_WIDTH}
        aria-hidden={!ariaLabel}
        aria-label={ariaLabel}
      />
    )
  }

  if (useCustomVector && entry.customVector) {
    return (
      <CustomDomainSvg
        kind={entry.customVector}
        filled={filled}
        ariaLabel={ariaLabel}
        className={clsx(sizeClass, 'shrink-0', className)}
      />
    )
  }

  const LucideComp = entry.lucideIcon
  return (
    <LucideComp
      className={clsx(sizeClass, 'shrink-0', className)}
      strokeWidth={filled ? 2.1 : ICON_STROKE_WIDTH}
      aria-hidden={!ariaLabel}
      aria-label={ariaLabel}
    />
  )
}

