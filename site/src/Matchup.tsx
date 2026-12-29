import Pic from './Pic.tsx'
import { colorOf, onColor } from './color.ts'
import {
  fmt, headshot, teamLogo, scale, LABEL, LEVEL_NAME, ROLE_TEXT,
  type Dest, type Player, type Position, type Team,
} from './data.ts'

export const PRIMARY: Record<Position, string> = { QB: 'pass_yds', RB: 'rush_yds', WR: 'rec_yds', TE: 'rec_yds' }
export const pct = (x: number) => `${Math.round(x * 100)}%`

const paint = (t?: Team) => ({ background: colorOf(t), color: onColor(colorOf(t)) })

/** The page's one graphic: who is moving (top or left) and where (bottom or right). Each half opens its picker. */
export default function Matchup({ player, team, dest, originTeam, destTeam, imgId, perGame, onPlayer, onTeam }: {
  player: Player | null; team?: string; dest?: Dest; originTeam?: Team; destTeam?: Team
  imgId: string | null; perGame: boolean; onPlayer: () => void; onTeam: () => void
}) {
  const stat = player && PRIMARY[player.position]
  const med = dest && stat ? dest.starter[stat]?.[1] : undefined
  return (
    <section className="matchup" aria-label="Matchup">
      <div className="half origin" style={player ? paint(originTeam) : undefined}>
        <div className="who">
          {player && <Pic src={teamLogo(player.origin)} name={player.origin} className="logo" />}
          <h1><button type="button" onClick={onPlayer}>{player ? player.name : 'Pick a player'}</button></h1>
          <p>{player
            ? `${player.position}, ${player.origin} (${LEVEL_NAME[player.origin_level]})`
            : 'Anyone in the transfer portal at QB, RB, WR or TE'}</p>
          <span className="change" aria-hidden="true">{player ? 'Change player' : 'Search players'}</span>
        </div>
        {player && <Pic key={imgId} src={imgId ? headshot(imgId) : null} name={player.name} className="head" />}
      </div>
      <div key={team ?? ''} className={`half dest ${team ? 'wipe' : ''}`} style={team ? paint(destTeam) : undefined}>
        <div className="who">
          {team && <Pic src={teamLogo(team)} name={team} className="logo" />}
          <h2><button type="button" onClick={onTeam}>{team ? `at ${team}` : 'Pick a school'}</button></h2>
          <p>{team
            ? [destTeam?.conference, player?.committed_to === team ? 'committed' : null].filter(Boolean).join(', ')
            : 'Any of the FBS teams'}</p>
          <span className="change" aria-hidden="true">{team ? 'Change school' : 'Search schools'}</span>
        </div>
        {player && dest && stat && med !== undefined && (
          <dl className="headline" aria-live="polite">
            <div>
              <dt>{LABEL[stat].toLowerCase()}{perGame ? ' a game' : ''}</dt>
              <dd>{fmt(scale(med, perGame), perGame, stat)}</dd>
            </div>
            <div title={`Chance he reaches ${ROLE_TEXT[player.position]} in a season`}>
              <dt>chance he {player.position === 'QB' ? 'starts' : 'wins a role'}</dt>
              <dd>{pct(dest.p_start)}</dd>
            </div>
          </dl>
        )}
      </div>
    </section>
  )
}
