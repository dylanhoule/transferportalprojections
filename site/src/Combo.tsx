import { useEffect, useId, useMemo, useRef, useState } from 'react'

/** Lower is better, null means no match. Tokens match word prefixes, initials ("gt"), substrings, then subsequences. */
export function score(query: string, text: string): number | null {
  const t = text.toLowerCase()
  const words = t.split(/[^a-z0-9]+/).filter(Boolean)
  const initials = words.map(w => w[0]).join('')
  let total = 0
  for (const tok of query.toLowerCase().split(/\s+/).filter(Boolean)) {
    let s: number
    if (words.some(w => w.startsWith(tok))) s = 0
    else if (initials.startsWith(tok)) s = 1
    else if (t.includes(tok)) s = 2
    else if (tok.length < 3) return null // short tokens: no loose matching
    else {
      let i = 0
      for (const ch of t) if (ch === tok[i]) i++
      if (i < tok.length) return null
      s = 3
    }
    total += s
  }
  return total
}

interface Props<T> {
  label: string; placeholder: string; options: T[]; labelOf: (o: T) => string
  searchOf: (o: T) => string; keyOf: (o: T) => string; groupOf?: (o: T) => string
  hintOf?: (o: T) => string; iconOf?: (o: T) => React.ReactNode; onClear?: () => void; current: string; onPick: (o: T) => void; limit?: number
}

export default function Combo<T>({
  label, placeholder, options, labelOf, searchOf, keyOf, groupOf, hintOf, iconOf, onClear, current, onPick, limit = 60,
}: Props<T>) {
  const id = useId()
  const [text, setText] = useState(current)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [typed, setTyped] = useState(false)
  const list = useRef<HTMLUListElement>(null)
  useEffect(() => { setText(current); setTyped(false) }, [current])

  const query = typed ? text.trim() : ''
  const shown = useMemo(() => {
    if (!query) return options.slice(0, limit * 3)
    const hits: [number, T][] = []
    for (const o of options) {
      const s = score(query, searchOf(o))
      if (s !== null) hits.push([s, o])
    }
    return hits.sort((a, b) => a[0] - b[0]).slice(0, limit).map(h => h[1])
  }, [options, query, searchOf, limit])

  useEffect(() => setActive(0), [query])
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' })
  }, [active, open])

  const pick = (o: T) => { onPick(o); setText(labelOf(o)); setTyped(false); setOpen(false) }
  const grouped = !!groupOf && !query

  return (
    <div className="picker">
      <label htmlFor={`${id}-in`}>{label}</label>
      <input id={`${id}-in`} role="combobox" aria-expanded={open} aria-controls={`${id}-list`}
        aria-autocomplete="list" aria-activedescendant={open && shown[active] ? `${id}-${active}` : undefined}
        value={text} placeholder={placeholder} autoComplete="off" autoCorrect="off" spellCheck={false}
        onFocus={e => { e.currentTarget.select(); setOpen(true) }}
        onBlur={() => { setOpen(false); setText(current); setTyped(false) }}
        onChange={e => { setText(e.target.value); setTyped(true); setOpen(true) }}
        onKeyDown={e => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive(a => Math.min(a + 1, shown.length - 1)) }
          else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(a => Math.max(a - 1, 0)) }
          else if (e.key === 'Enter' && open && shown[active]) { e.preventDefault(); pick(shown[active]) }
          else if (e.key === 'Escape') { setOpen(false); setText(current); setTyped(false) }
        }} />
      {onClear && current && (
        <button type="button" className="clear" aria-label={`Clear ${label.toLowerCase()}`}
          onMouseDown={e => e.preventDefault()} onClick={onClear}>×</button>
      )}
      {open && (
        <ul id={`${id}-list`} ref={list} role="listbox" aria-label={label} className="options">
          {shown.length === 0 && <li className="none">No match for "{text}"</li>}
          {shown.map((o, i) => {
            const g = groupOf?.(o)
            const header = grouped && g !== undefined && (i === 0 || groupOf!(shown[i - 1]) !== g)
            return [
              header && <li key={`g-${g}`} role="presentation" className="group">{g}</li>,
              <li key={keyOf(o)} id={`${id}-${i}`} role="option" aria-selected={i === active}
                className={i === active ? 'on' : ''}
                // mousedown fires before the input's blur, so the pick is not lost
                onMouseDown={e => { e.preventDefault(); pick(o) }} onMouseMove={() => setActive(i)}>
                {iconOf?.(o)}<span className="lbl">{labelOf(o)}</span>{hintOf && <span className="hint">{hintOf(o)}</span>}
              </li>,
            ]
          })}
        </ul>
      )}
    </div>
  )
}
