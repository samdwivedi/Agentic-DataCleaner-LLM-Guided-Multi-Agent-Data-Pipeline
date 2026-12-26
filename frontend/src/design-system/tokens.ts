/**
 * AgenticData Optical Sizing, Stroke Geometry & Layout Spacing Tokens
 */
export const ICON_SIZES = {
  xs: 14, // compact metadata / table indicators
  sm: 16, // inline text and secondary buttons
  md: 18, // standard navigation links
  lg: 20, // primary interface / section headers
  xl: 24, // feature cards and category anchors
  empty: 40, // empty states and onboarding cards (32-48px range)
} as const

export type IconSizeKey = keyof typeof ICON_SIZES

export const ICON_SIZE_CLASSES: Record<IconSizeKey, string> = {
  xs: 'w-3.5 h-3.5',
  sm: 'w-4 h-4',
  md: 'w-[18px] h-[18px]',
  lg: 'w-5 h-5',
  xl: 'w-6 h-6',
  empty: 'w-10 h-10',
}

export const ICON_STROKE_WIDTH = 1.75

export const COMPONENT_TOKENS = {
  radius: {
    card: 'rounded-xl',
    modal: 'rounded-2xl',
    button: 'rounded-lg',
    badge: 'rounded-full',
    iconContainer: 'rounded-lg',
  },
  spacing: {
    pageContainer: 'max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8',
    cardPadding: 'p-5',
    headerGap: 'mb-6 pb-5',
    gridGap: 'gap-4',
  },
  shadow: {
    card: 'shadow-2xs',
    elevated: 'shadow-xs',
    popover: 'shadow-lg',
  },
} as const

