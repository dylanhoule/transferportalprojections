/** Draws the projection as a PNG share card. Plain canvas, no dependency. */
export interface CardRow { name: string; med: string; range: string; lo: number; med_: number; hi: number }

export interface Card {
  title: string; sub: string; start: string; note: string; color: string; rows: CardRow[]; footer: string
}

export function cardBlob(c: Card): Promise<Blob | null> {
  const W = 1200, pad = 56, rowH = 78, head = 230
  const H = head + c.rows.length * rowH + 90
  const cv = document.createElement('canvas')
  cv.width = W; cv.height = H
  const g = cv.getContext('2d')!
  const ink = '#1d3326', turf = '#2e6a44', pale = '#d9e5dc', muted = '#66766c'
  g.fillStyle = '#f2f4f0'; g.fillRect(0, 0, W, H)
  g.fillStyle = c.color; g.fillRect(pad - 20, 48, 8, 120)
  g.fillStyle = ink; g.textBaseline = 'alphabetic'
  g.font = '800 76px "Big Shoulders Display", "Arial Narrow", sans-serif'
  g.fillText(c.title, pad, 108)
  g.font = '500 26px "Instrument Sans", system-ui, sans-serif'
  g.fillText(c.sub, pad, 152)
  g.fillStyle = muted; g.font = '400 22px "Instrument Sans", system-ui, sans-serif'
  g.fillText(c.note, pad, 190)
  g.textAlign = 'right'; g.fillStyle = turf
  g.font = '800 84px "Big Shoulders Display", "Arial Narrow", sans-serif'
  g.fillText(c.start, W - pad, 116)
  g.textAlign = 'left'
  const x0 = 520, x1 = W - pad
  c.rows.forEach((r, i) => {
    const y = head + i * rowH
    g.fillStyle = ink; g.font = '600 24px "Instrument Sans", system-ui, sans-serif'
    g.fillText(r.name, pad, y + 36)
    g.font = '800 40px "Big Shoulders Display", "Arial Narrow", sans-serif'
    g.fillText(r.med, pad + 250, y + 40)
    g.fillStyle = muted; g.font = '400 18px "Instrument Sans", system-ui, sans-serif'
    g.fillText(r.range, pad + 250, y + 62)
    g.fillStyle = pale; g.fillRect(x0, y + 14, x1 - x0, 36)
    const px = (v: number) => x0 + Math.min(1, Math.max(0, v)) * (x1 - x0)
    g.fillStyle = turf; g.fillRect(px(r.lo), y + 14, Math.max(px(r.hi) - px(r.lo), 4), 36)
    g.fillStyle = '#fff'; g.fillRect(px(r.med_) - 3, y + 8, 6, 48)
  })
  g.fillStyle = muted; g.font = '400 20px "Instrument Sans", system-ui, sans-serif'
  g.fillText(c.footer, pad, H - 34)
  return new Promise(res => cv.toBlob(res, 'image/png'))
}
