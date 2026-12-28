export function Footer({ width = 'max-w-6xl' }: { width?: string }) {
  return (
    <footer className="border-t border-line text-[13px] text-muted">
      <div className={`mx-auto px-6 py-4 md:px-10 ${width}`}>
        CSS Compass AI. Academic project, not affiliated with or endorsed by FPSC.
      </div>
    </footer>
  )
}
