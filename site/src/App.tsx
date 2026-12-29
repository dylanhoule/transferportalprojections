import { useEffect, useMemo, useState } from 'react'
import About from './About.tsx'
import Combo from './Combo.tsx'
import { cardBlob } from './card.ts'
import {
  getJSON, fmt, headshot, teamLogo, VALUE, moveLabel, scale, KEY_STATS, LABEL, LEVEL_NAME, ROLE_TEXT, SEASON_GAMES, SHORT, STATS,
  type Comp, type Dest, type Meta, type Player, type PlayerIndex, type Position, type Quantiles, type Team,
} from './data.ts'

type Route = { page: 'project' | 'about'; player?: string; team?: string; scale?: 's' | 'g' }

function readHash(): Route {
  const h = location.hash.replace(/^#\/?/, '')
  if (h.startsWith('about')) return { page: 'about' }
  const q = new URLSearchParams(h)
  const sc = q.get('scale')
  return {
    page: 'project', player: q.get('p') ?? undefined, team: q.get('t') ?? undefined,
    scale: sc === 's' || sc === 'g' ? sc : undefined,
  }
}

function writeHash(r: { player?: string; team?: string; scale?: string }) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries({ p: r.player, t: r.team, scale: r.scale })) if (v) q.set(k, v)
  history.replaceState(null, '', `#${q.toString()}`)
}

export default function App() {
  const [route, setRoute] = useState<Route>(readHash)
  useEffect(() => {
    const on = () => setRoute(readHash())
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  const [meta, setMeta] = useState<Meta | null>(null)
  useEffect(() => { getJSON<Meta>('meta.json').then(setMeta).catch(() => {}) }, [])
  useEffect(() => { if (route.page === 'about') document.title = 'About the model | Portal Projections' }, [route.page])

  return (
    <div className="page">
      <header className="masthead">
        <a className="wordmark" href="#">Portal Projections</a>
        <nav aria-label="Pages">
          <a href="#" aria-current={route.page === 'project' ? 'page' : undefined}>Projections</a>
          <a href="#about" aria-current={route.page === 'about' ? 'page' : undefined}>About the model</a>
        </nav>
      </header>
      {route.page === 'about'
        ? <About />
        : <Projector key={`${route.player}|${route.team}`} initial={route} meta={meta} />}
      <footer className="foot">
        Data from CollegeFootballData.com.{meta && ` ${meta.cycle} portal cycle, updated ${meta.generated}.`}
      </footer>
    </div>
  )
}

const pct = (x: number) => `${Math.round(x * 100)}%`
const NOUN: Record<Position, string> = { QB: 'passing', RB: 'rushing', WR: 'receiving', TE: 'receiving' }

/** Headshot or logo with initials fallback when the file is missing. */
function Pic({ src, name, round, size = 40 }: { src: string | null; name: string; round?: boolean; size?: number }) {
  const [bad, setBad] = useState(false)
  useEffect(() => setBad(false), [src])
  const style = { width: size, height: size }
  if (!src || bad) {
    const ini = name.split(/\s+/).map(w => w[0]).join('').slice(0, 2)
    return <span className={`pic fallback ${round ? 'round' : ''}`} style={style} aria-hidden="true">{ini}</span>
  }
  return <img className={`pic ${round ? 'round' : 'logo'}`} style={style} src={src} alt="" loading="lazy" onError={() => setBad(true)} />
}

const colorOf = (t?: Team) => (t?.color ? `#${t.color.replace('#', '')}` : null)

function Projector({ initial, meta }: { initial: Route; meta: Meta | null }) {
  const [players, setPlayers] = useState<PlayerIndex[]>([])
  const [teams, setTeams] = useState<Team[]>([])
  const [error, setError] = useState<string | null>(null)
  const [pos, setPos] = useState<Position | 'All'>('All')
  const [playerId, setPlayerId] = useState(initial.player)
  const [team, setTeam] = useState(initial.team)
  const [player, setPlayer] = useState<Player | null>(null)
  const [loading, setLoading] = useState(false)
  const [perGame, setPerGame] = useState(initial.scale === 'g')

  useEffect(() => {
    Promise.all([getJSON<PlayerIndex[]>('players.json'), getJSON<Team[]>('teams.json')])
      .then(([p, t]) => { setPlayers(p); setTeams(t) })
      .catch((e: Error) => setError(e.message))
  }, [])

  // lazy-load the selected player's projections
  useEffect(() => {
    if (!playerId) { setPlayer(null); return }
    let live = true
    setLoading(true)
    getJSON<Player>(`players/${encodeURIComponent(playerId)}.json`)
      .then(p => {
        if (!live) return
        setPlayer(p)
        setTeam(t => t ?? p.committed_to ?? undefined)
      })
      .catch((e: Error) => live && setError(e.message))
      .finally(() => live && setLoading(false))
    return () => { live = false }
  }, [playerId])

  useEffect(() => writeHash({ player: playerId, team, scale: perGame ? 'g' : undefined }), [playerId, team, perGame])

  useEffect(() => {
    document.title = player && team ? `${player.name} → ${team}` : player ? `${player.name} | Portal Projections` : 'Portal Projections'
  }, [player, team])

  const shown = useMemo(() => players.filter(p => pos === 'All' || p.position === pos), [players, pos])
  const selectedIndex = players.find(p => p.id === playerId)
  const teamNow = teams.find(t => t.team === team)

  const pickers = (pId: string | undefined, tName: string | undefined, onPlayer: (p: PlayerIndex) => void,
    onTeam: (t: Team) => void, clear?: () => void) => {
    const sel = players.find(p => p.id === pId)
    const tm = teams.find(t => t.team === tName)
    return <>
      <Combo label="Player" placeholder={`Search ${shown.length} players`} options={shown}
        labelOf={pLabel} searchOf={p => `${p.name} ${p.position} ${p.origin}`} keyOf={p => p.id}
        hintOf={p => p.committed_to ? `to ${p.committed_to}` : ''}
        iconOf={p => <Pic src={p.img ? headshot(p.img) : null} name={p.name} round size={28} />}
        current={sel ? pLabel(sel) : ''} onPick={onPlayer} onClear={clear} />
      <span className="arrow" aria-hidden="true">→</span>
      <Combo label="Destination" placeholder={`Search ${teams.length} FBS teams`} options={teams}
        labelOf={t => t.team} searchOf={t => `${t.team} ${t.conference}`} keyOf={t => t.team}
        groupOf={t => t.conference} hintOf={t => t.conference}
        iconOf={t => <Pic src={teamLogo(t.team)} name={t.team} size={24} />}
        current={tm ? tm.team : tName ?? ''} onPick={onTeam} />
    </>
  }

  const posPills = (
    <fieldset className="positions">
      <legend>Position</legend>
      {(['All', 'QB', 'RB', 'WR', 'TE'] as const).map(p => (
        <label key={p} className={pos === p ? 'on' : ''}>
          <input type="radio" name="pos" value={p} checked={pos === p} onChange={() => setPos(p)} />
          {p}
        </label>
      ))}
    </fieldset>
  )

  return (
    <main>
      {error && <p className="notice" role="alert">{error}</p>}
      {!playerId && !error && (
        <Landing meta={meta} players={players} posPills={posPills}
          render={(pId, tName, onP, onT) => pickers(pId, tName, onP, onT)}
          go={(id, t) => { setPlayerId(id); if (t) setTeam(t) }} />
      )}
      {playerId && (
        <>
          <section className="bar" aria-label="Choose a player and a destination">
            <label className="possel">
              <span className="sr">Position</span>
              <select value={pos} onChange={e => setPos(e.target.value as Position | 'All')}>
                {['All', 'QB', 'RB', 'WR', 'TE'].map(p => <option key={p}>{p}</option>)}
              </select>
            </label>
            {pickers(playerId, team, p => setPlayerId(p.id), t => setTeam(t.team), () => { setPlayerId(undefined); setTeam(undefined) })}
          </section>
          {loading && !player && <p className="notice">Loading projections…</p>}
          {player && meta && (!team || player.destinations[team]) && (
            <Projection player={player} team={team} meta={meta}
              perGame={perGame} setPerGame={setPerGame}
              imgId={selectedIndex?.img ?? null} onPickTeam={setTeam} originTeam={teams.find(t => t.team === player.origin)}
              destTeam={teamNow} />
          )}
        </>
      )}
    </main>
  )
}

const pLabel = (p: PlayerIndex) => `${p.name}, ${p.position}, ${p.origin}`

function Landing({ meta, players, posPills, render, go }: {
  meta: Meta | null; players: PlayerIndex[]; posPills: React.ReactNode
  render: (pId: string | undefined, tName: string | undefined, onP: (p: PlayerIndex) => void, onT: (t: Team) => void) => React.ReactNode
  go: (id: string, team?: string) => void
}) {
  const [pid, setPid] = useState<string>()
  const [tname, setTname] = useState<string>()
  // a few starting points: the highest-rated transfers with stats, one per position
  const picks = (['QB', 'RB', 'WR', 'TE'] as const).map(p =>
    players.filter(x => x.position === p && x.has_stats).sort((a, b) => (b.stars ?? 0) - (a.stars ?? 0))[0],
  ).filter(Boolean)
  const withStats = players.filter(p => p.has_stats)
  return (
    <>
      <section className="hero">
        <h1>Pick a portal player and a school. See what he does there.</h1>
        <p className="sub">Projections for the {meta?.cycle ?? ''} transfer portal, built from 1,000 simulated seasons and the past transfers most like him.</p>
      </section>
      <form className="search-card" onSubmit={e => { e.preventDefault(); if (pid) go(pid, tname) }}>
        {posPills}
        <div className="pickrow">
          {render(pid, tname, p => setPid(p.id), t => setTname(t.team))}
          <button type="submit" className="primary" disabled={!pid}>See projection</button>
        </div>
      </form>
      {picks.length > 0 && (
        <section className="starts">
          <div className="starts-head">
            <h2>Not sure where to start?</h2>
            <button type="button" className="ghost"
              onClick={() => go(withStats[Math.floor(Math.random() * withStats.length)].id)}>
              Random player
            </button>
          </div>
          <ul>
            {picks.map(p => (
              <li key={p.id}>
                <button type="button" onClick={() => go(p.id)}>
                  <span className="tagpos">{p.position}</span>
                  <strong>{p.name}</strong>
                  <span className="lvl"><Pic src={teamLogo(p.origin)} name={p.origin} size={16} /> {p.origin}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

/** One or two plain sentences on why this destination moved the numbers. */
function why(d: Dest, team: string, pos: Position): string[] {
  const out: string[] = []
  const r = d.ret_share
  if (r >= 0.75) out.push(`${team} brings back about ${pct(r)} of its ${pos} workload, so the job is harder to win.`)
  else if (r <= 0.35) out.push(`${team} brings back only ${pct(r)} of its ${pos} workload, so the job is more open.`)
  else out.push(`${team} brings back about ${pct(r)} of its ${pos} workload.`)
  if (d.incoming > 0) out.push(`${d.incoming} other ${pos}${d.incoming > 1 ? 's' : ''} from the portal are also headed there.`)
  out.push(`${team} passed on ${pct(d.pass_rate)} of its plays last season.`)
  return out
}

function Projection({ player, team, meta, perGame, setPerGame, imgId, onPickTeam, originTeam, destTeam }: {
  player: Player; team?: string; meta: Meta; perGame: boolean; setPerGame: (b: boolean) => void
  imgId: string | null; onPickTeam: (t: string) => void
  originTeam?: Team; destTeam?: Team
}) {
  const [copied, setCopied] = useState(false)
  const pos = player.position
  const dest = team ? player.destinations[team] : undefined
  const isQB = pos === 'QB'
  // every number on the page is the "if he starts" case; the chance he starts is shown beside it
  const line = dest ? dest.starter : null
  const ol = player.origin_line
  const small = !!ol && ol.games < 6
  const lastPer12 = (stat: string) =>
    ol && ol.stats[stat] !== undefined ? (ol.stats[stat] / ol.team_games) * SEASON_GAMES : ol ? 0 : null
  const destLevel = (dest ? dest.move_type.split('->')[1] : destTeam?.level ?? 'P4') as 'P4' | 'G5'
  const allComps = player.comps[destLevel] ?? []
  const comps = allComps.filter(c => c.started)
  const comp12 = (c: Comp, stat: string) => ((c.after[stat] ?? 0) / (c.team_games || SEASON_GAMES)) * SEASON_GAMES
  const axis = (stat: string) => meta.scales[pos]?.[stat]
  const lastLabel = ol ? `${ol.season} at ${ol.team}${small ? `, ${ol.games} gms` : ''}` : ''
  const oc = colorOf(originTeam) ?? '#1d3326', dc = colorOf(destTeam)
  const best = useMemo(() => Object.entries(player.destinations)
    .map(([name, d]) => {
      const v = VALUE[pos].of(d.starter as never) // yards if he starts
      return { name, d, v, ev: v * d.p_start }
    })
    .sort((a, b) => b.ev - a.ev).slice(0, 3), [player, pos])

  const copy = async () => {
    try { await navigator.clipboard.writeText(location.href); setCopied(true); setTimeout(() => setCopied(false), 1800) } catch { /* no clipboard */ }
  }
  const saveImage = async () => {
    if (!dest || !line) return
    const rows = STATS[pos].filter(s => line[s]).map(s => {
      const [lo, med, hi] = line[s].map(v => scale(v, perGame))
      const max = Math.max((axis(s) ?? hi * 1.12) / (perGame ? SEASON_GAMES : 1), hi) || 1
      return { name: LABEL[s], med: fmt(med, perGame, s), range: `${fmt(lo, perGame, s)} to ${fmt(hi, perGame, s)}`,
        lo: lo / max, med_: med / max, hi: hi / max }
    })
    const blob = await cardBlob({
      title: player.name, sub: `${pos} from ${player.origin} to ${team}`, start: `Starts ${pct(dest.p_start)}`,
      note: 'If he starts, 12-game season',
      color: dc ?? '#2e6a44', rows, footer: 'Portal Projections. Bars share one scale per stat. Band is the middle 80% of 1,000 simulated seasons.',
    })
    if (!blob) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${player.id}-${team}.png`.replace(/\s+/g, '-')
    a.click()
    URL.revokeObjectURL(a.href)
  }

  const bestList = (
    <ol className="bestlist">
      {best.map((b, i) => (
        <li key={b.name}>
          <button type="button" className={b.name === team ? 'on' : ''} onClick={() => onPickTeam(b.name)}>
            <span className="rank">{i + 1}</span>
            <Pic src={teamLogo(b.name)} name={b.name} size={26} />
            <span className="bt"><strong>{b.name}</strong>
              <span className="lvl">{Math.round(b.v).toLocaleString('en-US')} yds if he starts · {pct(b.d.p_start)}</span></span>
            {b.name === team && <span className="check" aria-label="selected">✓</span>}
          </button>
        </li>
      ))}
    </ol>
  )
  const bestCards = (
    <ol className="bestcards">
      {best.map((b, i) => (
        <li key={b.name}>
          <button type="button" onClick={() => onPickTeam(b.name)}>
            <span className="bc-top"><span className="rank">{i + 1}</span><Pic src={teamLogo(b.name)} name={b.name} size={24} /><strong>{b.name}</strong></span>
            <span className="bc-nums">
              <span><b>{Math.round(b.v).toLocaleString('en-US')}</b><small>{VALUE[pos].label} if he starts</small></span>
              <span><b>{pct(b.d.p_start)}</b><small>chance to {isQB ? 'start' : 'win a role'}</small></span>
            </span>
          </button>
        </li>
      ))}
    </ol>
  )
  const lastSeason = (
    <section className="card last-card">
      <h3>Last season</h3>
      {ol ? (<>
        <p className="fine">{ol.season} at {ol.team}, {ol.games} of {ol.team_games} games with a recorded stat.{small ? ' Small sample, so the comps carry more weight.' : ''}</p>
        <dl className="tiles-sm">
          {lastTiles(pos, ol.stats).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      </>) : (
        <p className="fine">No recorded stats at {player.origin} in {player.cycle - 1}. This projection leans on recruiting rating, position averages and the destination's depth chart.</p>
      )}
    </section>
  )

  return (
    <article className="projection" aria-live="polite">
      <header className="hcard">
        <div className="topbar" style={{ background: team && dc
          ? `linear-gradient(90deg, ${oc} 50%, ${dc} 50%)` : `linear-gradient(90deg, ${oc} 35%, var(--rule) 35%)` }} />
        <div className="h-main">
          <Pic src={imgId ? headshot(imgId) : null} name={player.name} round size={116} />
          <div className="h-name">
            <span className="eyebrow">{pos} · {player.cycle} transfer portal</span>
            <h2>{player.name}</h2>
            <p className="move">
              {team ? <>
                <Pic src={teamLogo(player.origin)} name={player.origin} size={18} /> <strong>{player.origin}</strong> <span className="lvl">{LEVEL_NAME[player.origin_level]}</span>
                <span className="to">→</span>
                <Pic src={teamLogo(team)} name={team} size={18} /> <strong>{team}</strong> <span className="lvl">{destTeam?.conference}</span>
                {player.committed_to === team && <span className="committed">Committed</span>}
              </> : <>From <strong>{player.origin}</strong> <span className="lvl">({LEVEL_NAME[player.origin_level]})</span></>}
            </p>
          </div>
          {dest ? (
            <div className="h-start">
              <div className="start" title={`Chance he reaches ${ROLE_TEXT[pos]} in a season`}>
                <span className="start-num">{pct(dest.p_start)}</span>
                <span className="start-lbl">chance he {isQB ? 'starts' : 'wins a role'}</span>
              </div>
              <ul className="why">{why(dest, team!, pos).map(w => <li key={w}>{w}</li>)}</ul>
            </div>
          ) : (
            <div className="h-pick">
              <h3>Pick a destination</h3>
              <p>Start with a best fit below, or search any FBS team above.</p>
            </div>
          )}
        </div>
      </header>
      {dest?.low_confidence && (
        <p className="flag" role="note">
          <span className="flag-icon" aria-hidden="true" />
          Low confidence: fewer than {meta.low_conf_min} past {pos}s have moved from {moveLabel(dest.move_type).replace(' to ', ' to a ')} school, so this projection has little history behind it.
        </p>
      )}

      {dest && line ? <>
        <div className="sec-head">
          <div>
            <h3>Projected {player.cycle} line</h3>
            <p className="fine">Median of 1,000 simulated seasons, middle 80% below each number.</p>
          </div>
          <span className="share">
            <button type="button" onClick={copy}>{copied ? 'Copied' : 'Copy link'}</button>
            <button type="button" onClick={saveImage}>Save image</button>
          </span>
        </div>
        <dl className="tiles">
          {STATS[pos].filter(s => line[s]).map(s => {
            const [lo, med, hi] = line[s].map(v => scale(v, perGame))
            return (
              <div key={s}><dt>{LABEL[s]}</dt><dd>{fmt(med, perGame, s)}</dd>
                <small>{fmt(lo, perGame, s)} to {fmt(hi, perGame, s)}</small></div>
            )
          })}
        </dl>
        <div className="toggles">
          <Toggle name="Scale" value={perGame ? 'g' : 's'} onChange={v => setPerGame(v === 'g')}
            options={[['s', '12-game season'], ['g', 'Per game']]} />
          <p className="mode">
            Assumes he wins {isQB ? 'the job' : 'a role'} ({ROLE_TEXT[pos]}). The {pct(dest.p_start)} above is the odds that happens.
          </p>
        </div>

        <div className="cols">
          <section className="card range">
            <h3>Range of outcomes</h3>
            <p className="legend">
              <span><span className="key key-band" aria-hidden="true" /> Middle 80%</span>
              <span><span className="key key-med" aria-hidden="true" /> Median</span>
              {ol && <span><LastMark small={small} /> Last season, scaled{small ? ` (${ol.games} gms, small sample)` : ''}</span>}
              {comps.length > 0 && <span><span className="dot" aria-hidden="true" /> Comp, started</span>}
                          </p>
            <ul className="strips">
              {STATS[pos].map(stat => line[stat] && (
                <Strip key={stat} stat={stat} q={line[stat]} last={lastPer12(stat)} small={small} perGame={perGame}
                  lastLabel={lastLabel} axisMax={axis(stat)}
                  dots={comps.map(c => ({ v: comp12(c, stat), started: c.started, name: c.name }))} />
              ))}
            </ul>
            <p className="fine">
              Each bar runs from 0 to the 99th percentile of Power 4 {pos} seasons.{' '}
              If he starts: volume from past transfers who reached {ROLE_TEXT[pos]}; efficiency is unchanged.
            </p>
          </section>
          <aside className="side">
            <section className="card">
              <h3>Best fit</h3>
              <p className="fine">Ranked by the chance he {isQB ? 'starts' : 'wins a role'} times his projected {VALUE[pos].label} if he does.</p>
              {bestList}
            </section>
            {lastSeason}
          </aside>
        </div>
      </> : <>
        <section className="best">
          <h3>Best fit</h3>
          <p className="fine">Ranked by the chance he {isQB ? 'starts' : 'wins a role'} times his projected {VALUE[pos].label} if he does.</p>
          {bestCards}
        </section>
        {lastSeason}
      </>}

      <section className="comps">
        <h3>Comps who won the job</h3>
        <p className="fine">
          Closest origin profiles among past {pos}s who moved to a {LEVEL_NAME[destLevel]} school
          {' '}and reached the starter threshold.
          {' '}Season after is their actual line.
        </p>
        <div className="card flush">
          <table>
            <thead>
              <tr><th scope="col">Player</th><th scope="col">Move</th>
                <th scope="col">Season before, {NOUN[pos]}</th><th scope="col">Season after, {NOUN[pos]}</th></tr>
            </thead>
            <tbody>
              {comps.map(c => <CompRow key={`${c.name}-${c.cycle}`} c={c} pos={pos} />)}
            </tbody>
          </table>
        </div>
      </section>
    </article>
  )
}

/** Compact last-season stat list for the tiles. */
function lastTiles(pos: Position, s: Record<string, number>): [string, string][] {
  const n = (k: string) => fmt(s[k] ?? 0, false, k)
  const rows: [string, string][] = []
  if (pos === 'QB') {
    rows.push(['Pass yds', n('pass_yds')], ['Pass TD', n('pass_td')], ['Cmp/Att', `${s.pass_cmp ?? 0}/${s.pass_att ?? 0}`],
      ['Rush yds', n('rush_yds')], ['Rush TD', n('rush_td')])
  } else {
    for (const k of STATS[pos]) if (s[k] !== undefined) rows.push([SHORT[k].replace(/^./, c => c.toUpperCase()), n(k)])
  }
  return rows
}

function CompRow({ c, pos }: { c: Comp; pos: Position }) {
  const line = (s: Record<string, number>) =>
    KEY_STATS[pos].map(k => `${fmt(s[k] ?? 0, false, k)} ${SHORT[k].replace(/^(pass|rush|rec) /, '')}`).join(', ')
  return (
    <tr>
      <th scope="row">{c.name}
        <span className={`tag ${c.started ? '' : 'bench'}`}>{c.started ? '✓ ' : ''}{c.cycle}, {c.started ? 'started' : 'did not start'}</span>
      </th>
      <td data-label="Move">{c.origin} → {c.destination}</td>
      <td data-label="Before" className="dim">{line(c.before)}</td>
      <td data-label="After"><b>{line(c.after)}</b> <span className="lvl">{c.team_games} games</span></td>
    </tr>
  )
}

function Toggle({ name, value, options, onChange }: {
  name: string; value: string; options: [string, string][]; onChange: (v: string) => void
}) {
  return (
    <fieldset className="toggle">
      <legend className="sr">{name}</legend>
      {options.map(([v, label]) => (
        <label key={v} className={value === v ? 'on' : ''}>
          <input type="radio" name={name} value={v} checked={value === v} onChange={() => onChange(v)} />
          {label}
        </label>
      ))}
    </fieldset>
  )
}

/** Last-season marker. Hollow and dashed when the sample is small. */
function LastMark({ small }: { small: boolean }) {
  return (
    <svg className="key-last" width="14" height="11" viewBox="0 0 14 11" aria-hidden="true">
      <polygon points="1,1 13,1 7,10" fill={small ? 'none' : 'currentColor'} stroke="currentColor"
        strokeWidth="1.5" strokeDasharray={small ? '2.5 1.5' : undefined} />
    </svg>
  )
}

function Strip({ stat, q, last, small, perGame, lastLabel, axisMax, dots }: {
  stat: string; q: Quantiles; last: number | null; small: boolean; perGame: boolean; lastLabel: string
  axisMax?: number; dots: { v: number; started: boolean; name: string }[]
}) {
  const [lo, med, hi] = q.map(v => scale(v, perGame))
  const l = last === null ? null : scale(last, perGame)
  // one fixed scale per stat: 0 to the P4 99th percentile; stretch only if a value would fall off the end
  const fixed = axisMax ? scale(axisMax, perGame) : hi * 1.12
  const max = Math.max(fixed, hi, l ?? 0) || 1
  const at = (v: number) => Math.min(100, Math.max(0, (v / max) * 100))
  const said = `${LABEL[stat]}: median ${fmt(med, perGame, stat)}, 80% range ${fmt(lo, perGame, stat)} to ${fmt(hi, perGame, stat)}` +
    (l !== null ? `, ${lastLabel} ${fmt(l, perGame, stat)}` : '')
  return (
    <li className="strip">
      <div className="stat-name">{LABEL[stat]}</div>
      <div className="field" role="img" aria-label={said}>
        <div className="band" style={{ left: `${at(lo)}%`, width: `${Math.max(at(hi) - at(lo), 0.8)}%` }} />
        {dots.map((d, i) => (
          <span key={i} className={`dot ${d.started ? '' : 'bench'}`} style={{ left: `${at(scale(d.v, perGame))}%` }}
            title={`${d.name}: ${fmt(scale(d.v, perGame), perGame, stat)}`} />
        ))}
        <div className="median" style={{ left: `${at(med)}%` }} />
        {l !== null && (
          <div className="last" style={{ left: `${at(l)}%` }} title={`${lastLabel}: ${fmt(l, perGame, stat)}`}>
            <LastMark small={small} />
          </div>
        )}
      </div>
    </li>
  )
}
