// A1.21 (NFR-06, NFR-07): in-page layout and text-contrast checks.
//
// Paste into the browser console (or run through a browser tool) on any screen of the app at
// 360, 768 or 1366 CSS px wide. It returns a JSON report and changes nothing on the page.
//
// - overflow: the page scrolls sideways (scrollWidth > clientWidth).
// - clipped: a visible button, link, input or select whose text overflows it, or which sits
//   partly outside the viewport sideways.
// - contrast: visible text whose WCAG 2 contrast ratio against its effective background is
//   under 4.5:1 (under 3:1 for large text: 24 px, or 18.66 px bold). The background is found by
//   walking up to the first opaque ancestor and blending translucent layers on the way. Text
//   over an image or a gradient is listed as "unknown", not passed.
// Limits: it reads the screen as it is (no hover or focus states), and it does not judge
// meaning, reading order or screen-reader names.
;(() => {
  const parse = (value) => {
    const m = value.match(/rgba?\(([^)]+)\)/)
    if (!m) return null
    const parts = m[1].split(/[ ,/]+/).filter(Boolean).map(Number)
    return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 }
  }
  const blend = (top, bottom) => {
    const a = top.a + bottom.a * (1 - top.a)
    if (a === 0) return { r: 0, g: 0, b: 0, a: 0 }
    const mix = (k) => (top[k] * top.a + bottom[k] * bottom.a * (1 - top.a)) / a
    return { r: mix('r'), g: mix('g'), b: mix('b'), a }
  }
  const luminance = ({ r, g, b }) => {
    const lin = (c) => {
      const s = c / 255
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
    }
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  }
  const ratio = (a, b) => {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  }
  const visible = (el) => {
    const style = getComputedStyle(el)
    const rect = el.getBoundingClientRect()
    return (
      rect.width > 0 &&
      rect.height > 0 &&
      style.visibility !== 'hidden' &&
      style.display !== 'none' &&
      Number(style.opacity) > 0 &&
      !el.closest('[aria-hidden="true"], .sr-only')
    )
  }
  const background = (el) => {
    const layers = []
    for (let node = el; node; node = node.parentElement) {
      const style = getComputedStyle(node)
      if (style.backgroundImage && style.backgroundImage !== 'none') return null
      const color = parse(style.backgroundColor)
      if (color && color.a > 0) {
        layers.push(color)
        if (color.a >= 1) break
      }
    }
    let result = { r: 255, g: 255, b: 255, a: 1 } // the canvas
    for (const layer of layers.reverse()) result = blend(layer, result)
    return result
  }
  const label = (el) =>
    (el.getAttribute('aria-label') || el.textContent || el.value || el.tagName)
      .trim()
      .replace(/\s+/g, ' ')
      .slice(0, 60)

  const width = document.documentElement.clientWidth
  const report = {
    url: location.pathname + location.search,
    viewport: [window.innerWidth, window.innerHeight],
    overflow: document.documentElement.scrollWidth > width,
    scrollWidth: document.documentElement.scrollWidth,
    clipped: [],
    contrast: [],
    unknownBackground: 0,
    textChecked: 0,
  }
  for (const el of document.querySelectorAll('button, a, input, select, textarea, [role="button"]')) {
    if (!visible(el)) continue
    const rect = el.getBoundingClientRect()
    const overflowsItself =
      el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA' && el.scrollWidth > el.clientWidth + 1
    if (overflowsItself || rect.left < -1 || rect.right > width + 1) {
      report.clipped.push({ control: label(el), left: Math.round(rect.left), right: Math.round(rect.right) })
    }
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  const seen = new Set()
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const el = node.parentElement
    if (!el || seen.has(el) || !node.textContent.trim() || !visible(el)) continue
    if (['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(el.tagName)) continue
    seen.add(el)
    const style = getComputedStyle(el)
    const fg = parse(style.color)
    const bg = background(el)
    if (!fg || !bg) {
      report.unknownBackground += 1
      continue
    }
    report.textChecked += 1
    const size = parseFloat(style.fontSize)
    const bold = Number(style.fontWeight) >= 700
    const large = size >= 24 || (bold && size >= 18.66)
    const needed = large ? 3 : 4.5
    const value = ratio(blend(fg, bg), bg)
    if (value < needed) {
      report.contrast.push({
        text: label(el),
        ratio: Math.round(value * 100) / 100,
        needed,
        color: style.color,
        background: `rgb(${Math.round(bg.r)}, ${Math.round(bg.g)}, ${Math.round(bg.b)})`,
        fontSize: style.fontSize,
      })
    }
  }
  return JSON.stringify(report)
})()
