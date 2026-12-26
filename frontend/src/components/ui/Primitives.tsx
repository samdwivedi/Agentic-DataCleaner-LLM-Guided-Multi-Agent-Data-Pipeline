'use client'

import React from 'react'
import { X } from 'lucide-react'
import { StatusIcon, BrandIllustration, IllustrationKind } from '@/components/branding'
import clsx from 'clsx'

export function PageContainer({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={clsx('min-h-[calc(100vh-4rem)] bg-slate-50 text-slate-900', className)}>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">{children}</div>
    </div>
  )
}

export function PageHeader({
  eyebrow,
  title,
  description,
  subtitle,
  badge,
  actions,
}: {
  eyebrow?: string
  title: string
  description?: string
  subtitle?: string
  badge?: React.ReactNode
  actions?: React.ReactNode
}) {
  const descText = description || subtitle
  return (
    <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6 pb-5 border-b border-slate-200/80">
      <div>
        <div className="flex flex-wrap items-center gap-2 mb-1">
          {eyebrow && (
            <p className="text-[11px] font-semibold uppercase tracking-wider text-violet-700">
              {eyebrow}
            </p>
          )}
          {badge}
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
        {descText && <p className="text-sm text-slate-500 mt-1 max-w-2xl">{descText}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  )
}

export function SectionCard({
  title,
  subtitle,
  icon,
  actions,
  children,
  className,
}: {
  title?: string
  subtitle?: string
  icon?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
  className?: string
}) {
  return (
    <section
      className={clsx(
        'bg-white border border-slate-200/90 rounded-xl shadow-2xs',
        className
      )}
    >
      {(title || actions) && (
        <div className="px-5 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            {icon && (
              <div className="w-8 h-8 rounded-lg bg-violet-50 border border-violet-100 text-violet-700 flex items-center justify-center shrink-0">
                {icon}
              </div>
            )}
            <div>
              {title && <h2 className="text-sm font-semibold text-slate-900">{title}</h2>}
              {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

export function StatusBadge({
  status,
  variant,
  children,
}: {
  status?: string
  variant?: 'success' | 'warning' | 'danger' | 'purple' | 'neutral'
  children?: React.ReactNode
}) {
  const s = (status || 'unknown').toLowerCase()
  const styles: Record<string, string> = {
    verified: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    executed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    cleaned: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    valid: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    validated: 'bg-violet-50 text-violet-700 border-violet-200',
    strategy_ready: 'bg-amber-50 text-amber-700 border-amber-200',
    analyzed: 'bg-sky-50 text-sky-700 border-sky-200',
    uploaded: 'bg-slate-100 text-slate-700 border-slate-200',
    rolled_back: 'bg-amber-50 text-amber-800 border-amber-200',
    rejected: 'bg-rose-50 text-rose-700 border-rose-200',
    failed: 'bg-rose-50 text-rose-700 border-rose-200',
    success: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    warning: 'bg-amber-50 text-amber-700 border-amber-200',
    danger: 'bg-rose-50 text-rose-700 border-rose-200',
    purple: 'bg-violet-50 text-violet-700 border-violet-200',
    neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  }
  const labels: Record<string, string> = {
    strategy_ready: 'Pending Review',
    rolled_back: 'Rolled Back',
  }
  const colorKey = variant || s
  return (
    <span
      className={clsx(
        'inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold border',
        !children && 'capitalize',
        styles[colorKey] || 'bg-slate-100 text-slate-700 border-slate-200'
      )}
    >
      {children ?? (labels[s] || s.replace(/_/g, ' '))}
    </span>
  )
}

export function NoticeBanner({
  variant = 'info',
  title,
  message,
  onDismiss,
}: {
  variant?: 'info' | 'warning' | 'error' | 'danger' | 'success'
  title?: string
  message: string
  onDismiss?: () => void
}) {
  const normalizedVariant = variant === 'danger' ? 'error' : variant
  const config = {
    info: {
      wrap: 'bg-sky-50 border-sky-200 text-sky-900',
      icon: <StatusIcon status="info" size="sm" className="mt-0.5" />,
    },
    warning: {
      wrap: 'bg-amber-50 border-amber-200 text-amber-900',
      icon: <StatusIcon status="warning" size="sm" className="mt-0.5" />,
    },
    error: {
      wrap: 'bg-rose-50 border-rose-200 text-rose-900',
      icon: <StatusIcon status="error" size="sm" className="mt-0.5" />,
    },
    success: {
      wrap: 'bg-emerald-50 border-emerald-200 text-emerald-900',
      icon: <StatusIcon status="success" size="sm" className="mt-0.5" />,
    },
  }[normalizedVariant]

  return (
    <div className={clsx('rounded-xl border px-4 py-3 text-xs flex items-start justify-between gap-3', config.wrap)}>
      <div className="flex items-start gap-2.5">
        {config.icon}
        <div>
          {title && <p className="font-semibold mb-0.5">{title}</p>}
          <p className="leading-relaxed">{message}</p>
        </div>
      </div>
      {onDismiss && (
        <button
          onClick={onDismiss}
          className="p-1 rounded-md hover:bg-black/5 transition-colors shrink-0"
          aria-label="Dismiss"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      )}
    </div>
  )
}

export function EmptyState({
  icon,
  illustration,
  title,
  description,
  action,
}: {
  icon?: React.ReactNode
  illustration?: IllustrationKind
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="py-12 px-6 text-center bg-white border border-dashed border-slate-300 rounded-xl">
      {illustration ? (
        <div className="mb-4">
          <BrandIllustration kind={illustration} size="md" />
        </div>
      ) : (
        <div className="w-12 h-12 rounded-xl bg-violet-50 border border-violet-100 text-violet-700 flex items-center justify-center mx-auto mb-4">
          {icon}
        </div>
      )}
      <h3 className="text-base font-semibold text-slate-900 mb-1.5">{title}</h3>
      <p className="text-xs text-slate-500 max-w-md mx-auto mb-5 leading-relaxed">{description}</p>
      {action && <div className="flex justify-center">{action}</div>}
    </div>
  )
}

export function SkeletonBlock({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-lg bg-slate-200/70', className)} />
}
