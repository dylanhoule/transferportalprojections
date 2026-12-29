/** Draws the projection as a PNG share card. Plain canvas, no dependency. */
import { onColor } from './color.ts'

export interface CardRow { name: string; med: string; range: string; lo: number; mid: number; hi: number }

export interface Card {
  name: string; from: string; to: string; originColor: string; destColor: string
  headline: string; start: string; rows: CardRow[]; footer: string
}

const HEAD = '"Sofia Sans Extra Condensed", "Arial Narrow", sans-serif'
const BODY = '"Sofia Sans", system-ui, sans-serif'

export function cardBlob(c: Card): Promise<Blob | null> {
  const W = 1200, pad = 56, rowH = 78, top = 440
  const H = top + c.rows.length * rowH + 90
  const cv = document.createElement('canvas')
  cv.width = W; cv.height = H
  const g = cv.getContext('2d')!
  const text = (s: string, x: number, y: number, font: string, fill: string, max?: number) => {
    g.font = font; g.fillStyle = fill; g.fillText(s, x, y, max)
  }
  g.fillStyle = '#fff'; g.fillRect(0, 0, W, H)
  g.fillStyle = c.originColor; g.fillRect(0, 0, W, 190)
  g.fillStyle = c.destColor; g.fillRect(0, 196, W, 220)
  text(c.name, pad, 108, `900 92px ${HEAD}`, onColor(c.originColor), W - pad * 2)
  text(c.from, pad, 154, `600 28px ${BODY}`, onColor(c.originColor))
  const d = onColor(c.destColor)
  text(c.to, pad, 270, `900 64px ${HEAD}`, d, W - pad * 2)
  text(c.headline, pad, 342, `900 58px ${HEAD}`, d)
  text(c.start, pad, 388, `600 28px ${BODY}`, d)
  const x0 = 520, x1 = W - pad
  c.rows.forEach((r, i) => {
    const y = top + i * rowH
    text(r.name, pad, y + 36, `600 24px ${BODY}`, '#000')
    text(r.med, pad + 250, y + 42, `900 46px ${HEAD}`, '#000')
    text(r.range, pad + 250, y + 64, `400 18px ${BODY}`, '#555')
    g.fillStyle = '#e7e9ec'; g.fillRect(x0, y + 14, x1 - x0, 36)
    const px = (v: number) => x0 + Math.min(1, Math.max(0, v)) * (x1 - x0)
    g.fillStyle = c.destColor; g.fillRect(px(r.lo), y + 14, Math.max(px(r.hi) - px(r.lo), 4), 36)
    g.fillStyle = '#000'; g.fillRect(px(r.mid) - 5, y + 6, 10, 52)
    g.fillStyle = '#ffd100'; g.fillRect(px(r.mid) - 3, y + 8, 6, 48)
  })
  text(c.footer, pad, H - 34, `400 20px ${BODY}`, '#555')
  return new Promise(res => cv.toBlob(res, 'image/png'))
}
