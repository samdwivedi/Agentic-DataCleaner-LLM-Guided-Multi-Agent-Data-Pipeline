/**
 * AgenticData Typography Scale & Semantic Type Hierarchy
 */
export const TYPOGRAPHY_SCALE = {
  fontFamily: {
    sans: "var(--font-inter), 'Inter', system-ui, -apple-system, sans-serif",
    mono: "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace",
  },
  roles: {
    display: 'text-4xl sm:text-5xl font-bold tracking-tight leading-[1.12]',
    pageHeading: 'text-2xl font-bold tracking-tight leading-snug',
    sectionHeading: 'text-sm font-semibold tracking-tight leading-snug',
    cardTitle: 'text-sm font-semibold leading-5',
    body: 'text-sm font-normal leading-relaxed',
    label: 'text-xs font-semibold leading-4',
    caption: 'text-[11px] font-medium leading-4',
    eyebrow: 'text-[11px] font-semibold uppercase tracking-wider leading-4',
    numeric: 'font-bold tabular-nums tracking-tight',
    code: 'font-mono text-xs',
  },
} as const

