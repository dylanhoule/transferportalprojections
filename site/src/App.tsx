import { useEffect, useMemo, useState } from 'react'
import About from './About.tsx'
import Comps from './Comps.tsx'
import Matchup, { pct, PRIMARY } from './Matchup.tsx'
import Picker from './Picker.tsx'
import Pic from './Pic.tsx'
import StatLine from './StatLine.tsx'
import { cardBlob } from './card.ts'
import { colorOf } from './color.ts'
import {
  getJSON, fmt, headshot, teamLogo, VALUE, moveLabel, scale, LABEL, ROLE_TEXT, SHORT, STATS,
  type Dest, type Meta, type Player, type PlayerIndex, type Position, type Team,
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
  // `n` remounts the projector on every hash navigation, including back to an empty one
  const [{ route, n }, setNav] = useState(() => ({ route: readHash(), n: 0 }))
  useEffect(() => {
    const on = () => setNav(s => ({ route: readHash(), n: s.n + 1 }))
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
          {route.page === 'about' ? <a href="#">Projections</a> : <a href="#about">About the model</a>}
        </nav>
      </header>
      {route.page === 'about' ? <About /> : <Projector key={n} initial={route} meta={meta} />}
      <footer className="foot">
        Data from CollegeFootballData.com.{meta && ` ${meta.cycle} portal cycle, updated ${meta.generated}.`}
      </footer>
    </div>
  )
}

const POSITIONS = ['All', 'QB', 'RB', 'WR', 'TE'] as const

function Projector({ initial, meta }: { initial: Route; meta: Meta | null }) {
  const [players, setPlayers] = useState<PlayerIndex[]>([])
  const [teams, setTeams] = useState<Team[]>([])
  const [error, setError] = useState<string | null>(null)
  const [pos, setPos] = useState<Position | 'All'>('All')
  const [playerId, setPlayerId] = useState(initial.player)
  const [team, setTeam] = useState(initial.team)
  const [loaded, setPlayer] = useState<Player | null>(null)
  const [perGame, setPerGame] = useState(initial.scale === 'g')
  const [picking, setPicking] = useState<'player' | 'team' | null>(null)
  // never show the previous player's numbers while the next one loads
  const player = loaded?.id === playerId ? loaded : null

  useEffect(() => {
    Promise.all([getJSON<PlayerIndex[]>('players.json'), getJSON<Team[]>('teams.json')])
      .then(([p, t]) => { setPlayers(p); setTeams(t) })
      .catch((e: Error) => setError(e.message))
  }, [])

  // lazy-load the selected player's projections
  useEffect(() => {
    if (!playerId) return
    let live = true
    setError(null)
    getJSON<Player>(`players/${encodeURIComponent(playerId)}.json`)
      .then(p => {
        if (!live) return
        setPlayer(p)
        setTeam(t => t ?? p.committed_to ?? undefined)
      })
      .catch((e: Error) => live && setError(e.message))
    return () => { live = false }
  }, [playerId])

  useEffect(() => writeHash({ player: playerId, team, scale: perGame ? 'g' : undefined }), [playerId, team, perGame])

  useEffect(() => {
    document.title = player && team ? `${player.name} at ${team}` : player ? `${player.name} | Portal Projections` : 'Portal Projections'
  }, [player, team])

  const shown = useMemo(() => players.filter(p => pos === 'All' || p.position === pos), [players, pos])
  const dest = team ? player?.destinations[team] : undefined
  const destTeam = teams.find(t => t.team === team)
  const originTeam = teams.find(t => t.team === player?.origin)

  // picking a new player drops the old destination, so his own commitment can fill it
  const choosePlayer = (id: string) => { if (playerId && id !== playerId) setTeam(undefined); setPlayerId(id) }

  return (
    <main>
      {error && <p className="notice" role="alert">{error}</p>}
      <Matchup player={player} team={team} dest={dest} originTeam={originTeam} destTeam={destTeam}
        imgId={players.find(p => p.id === playerId)?.img ?? null} perGame={perGame}
        onPlayer={() => setPicking('player')} onTeam={() => setPicking('team')} />

      {!playerId && <Starters players={players} go={choosePlayer} />}
      {playerId && !player && !error && <p className="notice">Loading projections…</p>}
      {player && meta && (
        <Projection player={player} team={team} dest={dest} meta={meta} perGame={perGame} setPerGame={setPerGame}
          onPickTeam={setTeam} originTeam={originTeam} destTeam={destTeam} />
      )}

      {picking === 'player' && (
        <Picker title="Pick a player" placeholder={`Search ${shown.length} players`} options={shown}
          labelOf={p => p.name} searchOf={p => `${p.name} ${p.position} ${p.origin}`} keyOf={p => p.id}
          hintOf={p => `${p.position}, ${p.origin}`}
          iconOf={p => <Pic src={p.img ? headshot(p.img) : null} name={p.name} className="face" size={36} />}
          filters={
            <fieldset className="segments">
              <legend className="sr">Position</legend>
              {POSITIONS.map(p => (
                <label key={p}><input type="radio" name="pos" checked={pos === p} onChange={() => setPos(p)} /><span>{p}</span></label>
              ))}
            </fieldset>
          }
          onPick={p => choosePlayer(p.id)} onClose={() => setPicking(null)} />
      )}
      {picking === 'team' && (
        <Picker title="Pick a school" placeholder={`Search ${teams.length} FBS teams`} options={teams}
          labelOf={t => t.team} searchOf={t => `${t.team} ${t.conference}`} keyOf={t => t.team}
          groupOf={t => t.conference} iconOf={t => <Pic src={teamLogo(t.team)} name={t.team} size={28} />}
          onPick={t => setTeam(t.team)} onClose={() => setPicking(null)} />
      )}
    </main>
  )
}

/** First visit: the top-rated transfer with stats at each position. */
function Starters({ players, go }: { players: PlayerIndex[]; go: (id: string) => void }) {
  const withStats = players.filter(p => p.has_stats)
  const picks = (['QB', 'RB', 'WR', 'TE'] as const).map(p =>
    withStats.filter(x => x.position === p).sort((a, b) => (b.stars ?? 0) - (a.stars ?? 0))[0],
  ).filter(Boolean)
  if (!picks.length) return null
  return (
    <section className="block starters">
      <h2>Top players in the portal</h2>
      <ul className="rows">
        {picks.map(p => (
          <li key={p.id}>
            <button type="button" onClick={() => go(p.id)}>
              <b className="pos">{p.position}</b>
              <Pic src={teamLogo(p.origin)} name={p.origin} size={32} />
              <span><strong>{p.name}</strong><small>{p.origin}</small></span>
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="solid"
        onClick={() => go(withStats[Math.floor(Math.random() * withStats.length)].id)}>Random player</button>
    </section>
  )
}

/** Plain sentences on why this destination moved the numbers. */
function why(d: Dest, team: string, pos: Position): string[] {
  const out: string[] = []
  const r = d.ret_share
  if (r !== null) {
    const effect = r >= 0.75 ? ', so the job is harder to win' : r <= 0.35 ? ', so the job is more open' : ''
    out.push(`${pct(r)} of ${team}'s ${pos} usage last season did not leave through the portal${effect}. Graduations are not counted.`)
  }
  if (d.incoming > 0) out.push(`${d.incoming} other ${pos}${d.incoming > 1 ? 's' : ''} from the portal are also headed there.`)
  out.push(`${team} passed on ${pct(d.pass_rate)} of its plays last season.`)
  return out
}

function Projection({ player, team, dest, meta, perGame, setPerGame, onPickTeam, originTeam, destTeam }: {
  player: Player; team?: string; dest?: Dest; meta: Meta; perGame: boolean; setPerGame: (b: boolean) => void
  onPickTeam: (t: string) => void; originTeam?: Team; destTeam?: Team
}) {
  const [copied, setCopied] = useState(false)
  const pos = player.position
  // every number on the page is the "if he starts" case; the chance he starts is shown beside it
  const line = dest?.starter
  const ol = player.origin_line
  const small = !!ol && ol.games < 6
  const destLevel = (dest ? dest.move_type.split('->')[1] : destTeam?.level ?? 'P4') as 'P4' | 'G5'
  const comps = (player.comps[destLevel] ?? []).filter(c => c.started)
  const best = useMemo(() => Object.entries(player.destinations)
    .map(([name, d]) => {
      const v = VALUE[pos].of(d.starter)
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
      const axis = meta.scales[pos]?.[s]
      const max = Math.max(axis ? scale(axis, perGame) : hi * 1.12, hi) || 1
      return { name: LABEL[s], med: fmt(med, perGame, s), range: `${fmt(lo, perGame, s)} to ${fmt(hi, perGame, s)}`,
        lo: lo / max, mid: med / max, hi: hi / max }
    })
    const stat = PRIMARY[pos]
    const blob = await cardBlob({
      name: player.name, from: `${pos}, ${player.origin}`, to: `at ${team}`,
      originColor: colorOf(originTeam), destColor: colorOf(destTeam), rows,
      headline: `${fmt(scale(line[stat][1], perGame), perGame, stat)} ${LABEL[stat].toLowerCase()}${perGame ? ' a game' : ''}`,
      start: `${pct(dest.p_start)} chance he ${pos === 'QB' ? 'starts' : 'wins a role'}`,
      footer: `Portal Projections. If he reaches ${ROLE_TEXT[pos]}. Bars show the middle 80%.`,
    })
    if (!blob) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${player.id}-${team}.png`.replace(/\s+/g, '-')
    a.click()
    URL.revokeObjectURL(a.href)
  }

  return (
    <article>
      {dest?.low_confidence && (
        <p className="flag" role="note">
          Low confidence: fewer than {meta.low_conf_min} past {pos}s have moved from {moveLabel(dest.move_type).replace(' to ', ' to a ')} school,
          so this projection has little history behind it.
        </p>
      )}
      <div className="cols">
        {line && (
          <section className="block line">
            <div className="block-head">
              <h2>Projected {player.cycle} line</h2>
              <fieldset className="segments">
                <legend className="sr">Scale</legend>
                <label><input type="radio" name="scale" checked={!perGame} onChange={() => setPerGame(false)} /><span>Season</span></label>
                <label><input type="radio" name="scale" checked={perGame} onChange={() => setPerGame(true)} /><span>Per game</span></label>
              </fieldset>
            </div>
            <StatLine player={player} line={line} comps={comps} meta={meta} perGame={perGame} color={colorOf(destTeam)} />
            <div className="share">
              <button type="button" className="solid" onClick={copy}>{copied ? 'Copied' : 'Copy link'}</button>
              <button type="button" className="solid" onClick={saveImage}>Save image</button>
            </div>
          </section>
        )}
        <div className="side">
          <section className="block">
            <h2>Best fits</h2>
            <p className="fine">Ranked by the chance he {pos === 'QB' ? 'starts' : 'wins a role'} times his {VALUE[pos].label} if he does.</p>
            <ol className="rows">
              {best.map((b, i) => (
                <li key={b.name}>
                  <button type="button" aria-pressed={b.name === team} onClick={() => { onPickTeam(b.name); scrollTo({ top: 0 }) }}>
                    <b className="pos">{i + 1}</b>
                    <Pic src={teamLogo(b.name)} name={b.name} size={32} />
                    <span><strong>{b.name}</strong>
                      <small>{Math.round(b.v).toLocaleString('en-US')} yards, {pct(b.d.p_start)} to {pos === 'QB' ? 'start' : 'win a role'}</small></span>
                  </button>
                </li>
              ))}
            </ol>
          </section>
          {dest && team && (
            <section className="block">
              <h2>Why this school</h2>
              <ul className="why">{why(dest, team, pos).map(w => <li key={w}>{w}</li>)}</ul>
            </section>
          )}
          <section className="block">
            <h2>Last season</h2>
            {ol ? (<>
              <p className="fine">{ol.season} at {ol.team}, {ol.games} of {ol.team_games} games with a recorded stat.{small ? ' Small sample, so the similar players carry more weight.' : ''}</p>
              <dl className="tiles">
                {lastTiles(pos, ol.stats).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
              </dl>
            </>) : (
              <p className="fine">No recorded stats at {player.origin} in {player.cycle - 1}. This projection leans on recruiting rating, position averages and the destination's depth chart.</p>
            )}
          </section>
        </div>
      </div>
      <Comps comps={comps} pos={pos} level={destLevel} />
    </article>
  )
}

/** Compact last-season stat list. */
function lastTiles(pos: Position, s: Record<string, number>): [string, string][] {
  const n = (k: string) => fmt(s[k] ?? 0, false, k)
  if (pos === 'QB') {
    return [['Pass yds', n('pass_yds')], ['Pass TD', n('pass_td')], ['Cmp/att', `${s.pass_cmp ?? 0}/${s.pass_att ?? 0}`],
      ['Rush yds', n('rush_yds')], ['Rush TD', n('rush_td')]]
  }
  return STATS[pos].filter(k => s[k] !== undefined).map(k => [SHORT[k].replace(/^./, c => c.toUpperCase()), n(k)])
}
