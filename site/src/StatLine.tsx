import {
  fmt, scale, LABEL, ROLE_TEXT, SEASON_GAMES, STATS,
  type Comp, type Meta, type Player, type Position, type Quantiles,
} from './data.ts'

/** Projected line: one row per stat with the median, the 80% range, last season and comps on one bar. */
export default function StatLine({ player, line, comps, meta, perGame, color }: {
  player: Player; line: Record<string, Quantiles>; comps: Comp[]; meta: Meta; perGame: boolean; color: string
}) {
  const pos: Position = player.position
  const ol = player.origin_line
  const small = !!ol && ol.games < 6
  const lastPer12 = (stat: string) => ol ? ((ol.stats[stat] ?? 0) / ol.team_games) * SEASON_GAMES : null
  const comp12 = (c: Comp, stat: string) => ((c.after[stat] ?? 0) / (c.team_games || SEASON_GAMES)) * SEASON_GAMES
  return (
    <>
      <p className="legend">
        <span><i className="k-band" style={{ background: color }} /> Middle 80%</span>
        <span><i className="k-med" /> Median</span>
        {ol && <span><i className={`k-last ${small ? 'small' : ''}`} /> Last season, scaled{small ? ` (${ol.games} games only)` : ''}</span>}
        {comps.length > 0 && <span><i className="k-dot" /> Similar transfer who started</span>}
      </p>
      <ul className="stats">
        {STATS[pos].filter(s => line[s]).map(stat => {
          const [lo, med, hi] = line[stat].map(v => scale(v, perGame))
          const raw = lastPer12(stat)
          const last = raw === null ? null : scale(raw, perGame)
          // one fixed scale per stat: 0 to the P4 99th percentile; stretch only if a value would fall off the end
          const axis = meta.scales[pos]?.[stat]
          const max = Math.max(axis ? scale(axis, perGame) : hi * 1.12, hi, last ?? 0) || 1
          const at = (v: number) => Math.min(100, Math.max(0, (v / max) * 100))
          const f = (v: number) => fmt(v, perGame, stat)
          return (
            <li key={stat}>
              <span className="name">{LABEL[stat]}</span>
              <b>{f(med)}</b>
              <span className="range">{f(lo)} to {f(hi)}</span>
              <div className="field" role="img"
                aria-label={`80% range ${f(lo)} to ${f(hi)}${last === null ? '' : `, last season ${f(last)}`}`}>
                <div className="band" style={{ left: `${at(lo)}%`, width: `${Math.max(at(hi) - at(lo), 0.8)}%`, background: color }} />
                {comps.map((c, i) => (
                  <span key={i} className="dot" style={{ left: `${at(scale(comp12(c, stat), perGame))}%` }}
                    title={`${c.name}: ${f(scale(comp12(c, stat), perGame))}`} />
                ))}
                <div className="median" style={{ left: `${at(med)}%` }} />
                {last !== null && <div className={`last ${small ? 'small' : ''}`} style={{ left: `${at(last)}%` }} title={`Last season: ${f(last)}`} />}
              </div>
            </li>
          )
        })}
      </ul>
      <p className="fine">
        Median of 1,000 simulated seasons, assuming he reaches {ROLE_TEXT[pos]}. Each bar runs from 0 to the 99th
        percentile of Power 4 {pos} seasons.
      </p>
    </>
  )
}
