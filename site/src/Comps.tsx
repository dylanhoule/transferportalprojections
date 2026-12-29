import { fmt, KEY_STATS, LEVEL_NAME, SHORT, type Comp, type Position } from './data.ts'

const NOUN: Record<Position, string> = { QB: 'passing', RB: 'rushing', WR: 'receiving', TE: 'receiving' }

export default function Comps({ comps, pos, level }: { comps: Comp[]; pos: Position; level: 'P4' | 'G5' }) {
  const line = (s: Record<string, number>) =>
    KEY_STATS[pos].map(k => `${fmt(s[k] ?? 0, false, k)} ${SHORT[k].replace(/^(pass|rush|rec) /, '')}`).join(', ')
  return (
    <section className="block comps">
      <h2>Similar players who won the job</h2>
      <p className="fine">
        The closest {pos} profiles among past transfers to {LEVEL_NAME[level]} schools who reached the starter
        threshold, with what they really did ({NOUN[pos]}).
      </p>
      {comps.length === 0 && <p>No close match reached the starter threshold.</p>}
      <ul>
        {comps.map(c => (
          <li key={`${c.name}-${c.cycle}`}>
            <div><h3>{c.name}</h3><p>{c.origin} to {c.destination}, {c.cycle}</p></div>
            <dl>
              <div><dt>Before</dt><dd>{line(c.before)}</dd></div>
              <div><dt>After</dt><dd><b>{line(c.after)}</b> in {c.team_games} games</dd></div>
            </dl>
          </li>
        ))}
      </ul>
    </section>
  )
}
