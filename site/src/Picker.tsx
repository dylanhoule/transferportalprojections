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
  title: string; placeholder: string; options: T[]; labelOf: (o: T) => string
  searchOf: (o: T) => string; keyOf: (o: T) => string; groupOf?: (o: T) => string
  hintOf?: (o: T) => string; iconOf?: (o: T) => React.ReactNode; filters?: React.ReactNode
  onPick: (o: T) => void; onClose: () => void; limit?: number
}

/** Search sheet in a native modal dialog (full screen on phones). Mounted only while open. */
export default function Picker<T>({
  title, placeholder, options, labelOf, searchOf, keyOf, groupOf, hintOf, iconOf, filters, onPick, onClose, limit = 60,
}: Props<T>) {
  const id = useId()
  const [text, setText] = useState('')
  const [active, setActive] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  const list = useRef<HTMLUListElement>(null)
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
    dialog.current?.querySelector('input')?.focus() // showModal would land on the Close button
  }, [])

  const query = text.trim()
  const shown = useMemo(() => {
    if (!query) return options.slice(0, limit * 3)
    const hits: [number, T][] = []
    for (const o of options) {
      const s = score(query, searchOf(o))
      if (s !== null) hits.push([s, o])
    }
    return hits.sort((a, b) => a[0] - b[0]).slice(0, limit).map(h => h[1])
  }, [options, query, searchOf, limit])

  useEffect(() => setActive(0), [query, options])
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' })
  }, [active])

  const pick = (o: T) => { onPick(o); dialog.current?.close() }

  return (
    <dialog ref={dialog} className="sheet" aria-label={title} onClose={onClose}
      onClick={e => { if (e.target === dialog.current) dialog.current.close() }}>
      <div className="sheet-in">
        <div className="sheet-head">
          <h2>{title}</h2>
          <button type="button" className="textbtn" onClick={() => dialog.current?.close()}>Close</button>
        </div>
        <input role="combobox" aria-expanded="true" aria-controls={`${id}-list`} aria-autocomplete="list"
          aria-label={title} aria-activedescendant={shown[active] ? `${id}-${active}` : undefined}
          value={text} placeholder={placeholder} autoComplete="off" autoCorrect="off" spellCheck={false}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setActive(a => Math.min(a + 1, shown.length - 1)) }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(a => Math.max(a - 1, 0)) }
            else if (e.key === 'Enter' && shown[active]) { e.preventDefault(); pick(shown[active]) }
          }} />
        {filters}
        <ul id={`${id}-list`} ref={list} role="listbox" aria-label={title} className="options">
          {shown.length === 0 && <li className="none">No match for "{text}". Try a last name or a school.</li>}
          {shown.map((o, i) => {
            const g = groupOf?.(o)
            const header = !query && g !== undefined && (i === 0 || groupOf!(shown[i - 1]) !== g)
            return [
              header && <li key={`g-${g}`} role="presentation" className="group">{g}</li>,
              <li key={keyOf(o)} id={`${id}-${i}`} role="option" aria-selected={i === active}
                onClick={() => pick(o)} onMouseMove={() => setActive(i)}>
                {iconOf?.(o)}<span className="lbl">{labelOf(o)}</span>{hintOf && <span className="hint">{hintOf(o)}</span>}
              </li>,
            ]
          })}
        </ul>
      </div>
    </dialog>
  )
}
