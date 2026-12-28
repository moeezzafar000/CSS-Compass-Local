/** The white play disc on the dark video stage. Decorative: the link or player names the lecture. */
export function PlayIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <circle cx="32" cy="32" r="32" fill="#ffffff" />
      <path d="M26 20 L46 32 L26 44 Z" fill="#183d32" />
    </svg>
  )
}
