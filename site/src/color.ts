/** Team colors are the page palette, so text on them has to be picked by contrast. */
const lum = (hex: string) => {
  const n = parseInt(hex.slice(1), 16)
  const [r, g, b] = [n >> 16, (n >> 8) & 255, n & 255].map(v => {
    const c = v / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export const contrast = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}

export const onColor = (bg: string) => contrast(bg, '#ffffff') >= contrast(bg, '#000000') ? '#ffffff' : '#000000'

/** Teams outside FBS have no color on file: black. */
export const colorOf = (t?: { color: string | null }) =>
  t?.color && /^#?[0-9a-f]{6}$/i.test(t.color) ? `#${t.color.replace('#', '')}` : '#000000'
