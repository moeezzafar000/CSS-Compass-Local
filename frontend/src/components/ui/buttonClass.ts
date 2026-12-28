export type Variant = 'primary' | 'secondary' | 'danger' | 'ghost'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-action text-on-action hover:bg-action-hover active:bg-action-pressed',
  secondary: 'border border-edge bg-surface text-heading hover:bg-sage',
  danger: 'bg-error text-canvas hover:opacity-90',
  ghost: 'text-heading hover:bg-sage',
}

const BASE =
  'inline-flex h-10 items-center justify-center gap-2 rounded-md px-4 text-[15px] font-semibold tracking-wide transition-colors disabled:pointer-events-none disabled:opacity-50'

export function buttonClass(variant: Variant = 'primary', className = '') {
  return `${BASE} ${VARIANTS[variant]} ${className}`.trim()
}
