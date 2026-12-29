export type Position = 'QB' | 'RB' | 'WR' | 'TE'
export type Level = 'P4' | 'G5' | 'FCS'
export type Quantiles = [number, number, number] // p10, median, p90 over a 12-game season
export type Line = Record<string, Quantiles>

export interface PlayerIndex {
  id: string
  name: string
  position: Position
  origin: string
  origin_level: Level
  committed_to: string | null
  has_stats: boolean
  stars: number | null
  img: string | null // ESPN athlete id when a headshot was downloaded
}

export interface Team {
  team: string
  conference: string
  level: Level
  color: string | null
}

export interface Comp {
  name: string
  cycle: number
  origin: string
  destination: string
  move_type: string
  team_games: number
  before: Record<string, number>
  after: Record<string, number>
  started: boolean
}

export interface Dest {
  line: Line; starter: Line; move_type: string; low_confidence: boolean
  p_start: number; pass_rate: number; ret_share: number | null; incoming: number
}

export interface Player {
  id: string
  name: string
  position: Position
  origin: string
  origin_level: Level
  cycle: number
  committed_to: string | null
  origin_line: { season: number; team: string; games: number; team_games: number; stats: Record<string, number> } | null
  destinations: Record<string, Dest>
  comps: Partial<Record<'P4' | 'G5', Comp[]>>
}

export interface Meta {
  cycle: number
  context_season: number
  low_conf_min: number
  generated: string
  scales: Record<Position, Record<string, number>>
}

export const SEASON_GAMES = 12

export const STATS: Record<Position, string[]> = {
  QB: ['pass_yds', 'pass_td', 'pass_int', 'pass_cmp', 'pass_att', 'rush_yds', 'rush_td'],
  RB: ['rush_yds', 'rush_td', 'rush_car', 'rec', 'rec_yds', 'rec_td'],
  WR: ['rec', 'rec_yds', 'rec_td'],
  TE: ['rec', 'rec_yds', 'rec_td'],
}

export const KEY_STATS: Record<Position, string[]> = {
  QB: ['pass_yds', 'pass_td', 'pass_int'],
  RB: ['rush_yds', 'rush_td', 'rec_yds'],
  WR: ['rec', 'rec_yds', 'rec_td'],
  TE: ['rec', 'rec_yds', 'rec_td'],
}

export const LABEL: Record<string, string> = {
  pass_att: 'Pass attempts', pass_cmp: 'Completions', pass_yds: 'Passing yards', pass_td: 'Passing TDs',
  pass_int: 'Interceptions', rush_car: 'Carries', rush_yds: 'Rushing yards', rush_td: 'Rushing TDs',
  rec: 'Receptions', rec_yds: 'Receiving yards', rec_td: 'Receiving TDs',
}

export const SHORT: Record<string, string> = {
  pass_att: 'att', pass_cmp: 'cmp', pass_yds: 'pass yds', pass_td: 'pass TD', pass_int: 'INT',
  rush_car: 'car', rush_yds: 'rush yds', rush_td: 'rush TD', rec: 'rec', rec_yds: 'rec yds', rec_td: 'rec TD',
}

export const LEVEL_NAME: Record<string, string> = { P4: 'Power 4', G5: 'Group of 5', FCS: 'FCS or lower' }

const base = import.meta.env.BASE_URL

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${base}data/${path}`)
  if (!res.ok) throw new Error(`Couldn't load ${path} (HTTP ${res.status}). Rebuild the data with "make all".`)
  return res.json() as Promise<T>
}

/** A stat value at the chosen scale: per 12-game season or per game. */
export function scale(v: number, perGame: boolean): number {
  return perGame ? v / SEASON_GAMES : v
}

export function fmt(v: number, perGame: boolean, stat: string): string {
  const small = stat.endsWith('_td') || stat === 'pass_int'
  if (perGame) return v.toFixed(small ? 2 : 1)
  return small ? v.toFixed(0) : Math.round(v).toLocaleString('en-US')
}

export function moveLabel(mt: string): string {
  const [a, b] = mt.split('->')
  return `${LEVEL_NAME[a] ?? a} to ${LEVEL_NAME[b] ?? b}`
}

/** What "winning the job" means for each position (the model's role threshold, in a 12-game season). */
export const ROLE_TEXT: Record<Position, string> = {
  QB: '150 pass attempts', RB: '60 carries', WR: '25 catches', TE: '15 catches',
}

export const teamLogo = (team: string) => `${base}img/teams/${encodeURIComponent(team)}.png`
export const headshot = (id: string) => `${base}img/players/${id}.png`

/** The one number "best destination" ranks on, from a blended line's medians. */
export const VALUE: Record<Position, { label: string; of: (l: Record<string, [number, number, number]>) => number }> = {
  QB: { label: 'passing yards', of: l => l.pass_yds?.[1] ?? 0 },
  RB: { label: 'scrimmage yards', of: l => (l.rush_yds?.[1] ?? 0) + (l.rec_yds?.[1] ?? 0) },
  WR: { label: 'receiving yards', of: l => l.rec_yds?.[1] ?? 0 },
  TE: { label: 'receiving yards', of: l => l.rec_yds?.[1] ?? 0 },
}
