import { Link } from 'react-router'

/** "CSS Compass AI", the Cambridge Botanical wordmark (set in Libre Caslon Display, spaced caps). */
export function Wordmark({ to = '/', subtitle }: { to?: string; subtitle?: string }) {
  return (
    <Link to={to} className="brand inline-flex items-center gap-2 leading-tight">
      <svg aria-hidden="true" width="34" height="34" viewBox="0 0 36 36" fill="none">
        <circle cx="18" cy="18" r="16" stroke="currentColor" strokeWidth="1.5" />
        <path d="M26 8 21 21 10 28 15 15Z" fill="currentColor" />
        <circle cx="18" cy="18" r="2.8" className="fill-brass" />
      </svg>
      <span>
        <b className="block font-serif text-[18px] font-medium">
          CSS Compass <em className="text-brass-text">AI</em>
        </b>
        {subtitle && <span className="block text-[13px] text-muted">{subtitle}</span>}
      </span>
    </Link>
  )
}
