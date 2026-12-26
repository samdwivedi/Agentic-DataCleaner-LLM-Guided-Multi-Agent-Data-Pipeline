/**
 * AgenticData Brand Design System — Refined Violet & Neutral Surface Palette
 * Engineered for WCAG AA contrast across both crisp light SaaS workspaces
 * and focused dark authentication/terminal panels.
 */
export const BRAND_COLORS = {
  brand: {
    primary: '#6D28D9', // violet-700
    primaryHover: '#5B21B6', // violet-800
    primaryDeep: '#4C1D95', // violet-900
    secondary: '#7C3AED', // violet-600
    accent: '#8B5CF6', // violet-500
    tint: '#F5F3FF', // violet-50
    tintBorder: '#DDD6FE', // violet-200
  },
  text: {
    light: {
      primary: '#0F172A', // slate-900
      secondary: '#475569', // slate-600
      muted: '#64748B', // slate-500
      subtle: '#94A3B8', // slate-400
    },
    dark: {
      primary: '#F8FAFC', // slate-50
      secondary: '#CBD5E1', // slate-300
      muted: '#94A3B8', // slate-400
      subtle: '#64748B', // slate-500
    },
  },
  surface: {
    light: {
      background: '#F8FAFC', // slate-50
      card: '#FFFFFF',
      elevated: '#F1F5F9', // slate-100
      border: '#E2E8F0', // slate-200
      borderStrong: '#CBD5E1', // slate-300
    },
    dark: {
      background: '#0F172A', // slate-900
      card: '#1E293B', // slate-800
      elevated: '#334155', // slate-700
      border: '#334155', // slate-700
      borderStrong: '#475569', // slate-600
    },
  },
  semantic: {
    success: '#059669',
    successTint: '#ECFDF5',
    successBorder: '#A7F3D0',
    warning: '#D97706',
    warningTint: '#FFFBEB',
    warningBorder: '#FDE68A',
    error: '#DC2626',
    errorTint: '#FEF2F2',
    errorBorder: '#FECACA',
    info: '#0284C7',
    infoTint: '#F0F9FF',
    infoBorder: '#BAE6FD',
  },
} as const

export type BrandTheme = 'light' | 'dark'
export type SemanticTone = 'brand' | 'success' | 'warning' | 'error' | 'info' | 'neutral'

