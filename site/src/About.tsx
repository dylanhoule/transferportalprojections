import { useEffect, useState } from 'react'
import { getJSON, LABEL } from './data.ts'

interface StatRow {
  position: string; stat: string; n: number; model_mae: number; baseline_mae: number; skill: number
  coverage80: number; mean_actual: number
}
interface Evaluation {
  holdout: number
  cv_cycles: number[]
  stats: StatRow[]
  starter: { n: number; model_mae: number; baseline_mae: number }
  starter_by_pos?: Record<string, { n: number; model_mae: number; baseline_mae: number }>
  eff_use_prior: Record<string, Record<string, boolean>>
  train_counts: Record<string, number>
  holdout_counts: Record<string, number>
}

const EFF_NAME: Record<string, string> = {
  cmp_rate: 'completion rate', ypa: 'yards per attempt', pass_td_rate: 'TD rate', int_rate: 'INT rate',
  ypc: 'yards per carry', rush_td_rate: 'rushing TD rate', ypr: 'yards per catch', rec_td_rate: 'receiving TD rate',
}
const pct = (x: number) => `${x >= 0 ? '+' : ''}${(x * 100).toFixed(0)}%`

export default function About() {
  const [ev, setEv] = useState<Evaluation | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { getJSON<Evaluation>('evaluation.json').then(setEv).catch((e: Error) => setErr(e.message)) }, [])
  if (err) return <p className="notice" role="alert">{err}</p>
  if (!ev) return <p className="notice">Loading the evaluation…</p>

  const avgCov = ev.stats.reduce((a, r) => a + r.coverage80, 0) / ev.stats.length
  const covLo = Math.min(...ev.stats.map(r => r.coverage80))
  const covHi = Math.max(...ev.stats.map(r => r.coverage80))
  const priorUsed = Object.entries(ev.eff_use_prior).flatMap(([p, d]) =>
    Object.entries(d).filter(([, v]) => v).map(([s]) => `${p} ${EFF_NAME[s] ?? s}`))
  const losers = ev.stats.filter(r => r.skill < 0)
  const thin = ev.stats.filter(r => r.skill >= 0 && r.skill < 0.05)
  const trained = Object.values(ev.train_counts).reduce((a, b) => a + b, 0)

  return (
    <main className="about">
      <h1>About the model</h1>
      <p>
        Each projection splits a stat into two parts: how much a player gets used (attempts, carries, or catches per
        team game) and what he does with each touch (yards per attempt, TD rate, and so on). Those parts are modeled
        separately, then multiplied together in 1,000 simulated seasons. The middle 80% of those seasons is the range
        you see; the median is the headline number.
      </p>
      <p>
        Everything the model knows comes from before the season starts: the player's last two seasons, his recruiting
        rating, his old and new teams' pace, pass rate, talent and line play from last year, how much of the new
        team's production at his position is leaving through the portal, and how many other transfers at his position
        are coming in. Teams are described only by those traits, never by name, so any player can be projected at any
        school.
      </p>

      <h2>How it was tested</h2>
      <p>
        The model was trained on {trained.toLocaleString()} transfers from the 2021 to {ev.holdout - 1} cycles and
        then scored on the {ev.holdout} cycle, which it never saw. The yardstick is a simple baseline: last season's
        rates, pulled toward the position average when the sample is small. A model that can't beat that isn't worth
        using.
      </p>
      <p>
        Error is mean absolute error per 12 games. Improvement is how much smaller the model's error is than the
        baseline's. Coverage is how often the real season landed inside the 80% range.
      </p>
      <div className="table-wrap">
        <table className="eval">
          <thead>
            <tr><th scope="col">Stat</th><th scope="col">Model error</th><th scope="col">Baseline error</th>
              <th scope="col">Improvement</th><th scope="col">In 80% range</th></tr>
          </thead>
          <tbody>
            {['QB', 'RB', 'WR', 'TE'].map(pos => ev.stats.filter(r => r.position === pos).map((r, i) => (
              <tr key={pos + r.stat} className={i === 0 ? 'group-start' : ''}>
                <th scope="row">{pos} {LABEL[r.stat]?.toLowerCase()}</th>
                <td>{r.model_mae.toFixed(1)}</td>
                <td>{r.baseline_mae.toFixed(1)}</td>
                <td className={r.skill < 0.05 ? 'weak' : ''}>{pct(r.skill)}</td>
                <td>{(r.coverage80 * 100).toFixed(0)}%</td>
              </tr>
            )))}
          </tbody>
        </table>
      </div>
      <p>
        The projection shown on the site is the "if he starts" case: the same model, trained only on past transfers who
        reached a meaningful role (150 pass attempts, 60 carries, 25 catches for a receiver, 15 for a tight end). A
        separate model gives the chance he gets there. Scored on holdout players who did reach the role, the
        starter models missed primary volume per game by{' '}
        {Object.entries(ev.starter_by_pos ?? { QB: ev.starter }).map(([pos, v], i) =>
          `${i ? '; ' : ''}${pos} ${v.model_mae.toFixed(2)} (baseline ${v.baseline_mae.toFixed(2)})`).join('')}.
        The table above scores the older all-seasons model, which is no longer what the site shows.
      </p>

      <h2>Where it is weak</h2>
      <ul className="weak-list">
        {losers.length > 0 && (
          <li>It does worse than the baseline on {losers.map(r => `${r.position} ${LABEL[r.stat].toLowerCase()}`).join(', ')}.</li>
        )}
        {thin.length > 0 && (
          <li>
            It barely beats the baseline (under 5%) on {thin.map(r => `${r.position} ${LABEL[r.stat].toLowerCase()}`).join(', ')}.
            Running backs are the hardest position: carries depend on depth charts and coaching decisions the data can't see.
          </li>
        )}
        <li>
          Almost all of the gain comes from projecting usage, not efficiency. For {priorUsed.length} of the 14 efficiency
          rates ({priorUsed.join(', ')}), the machine-learning model did no better than the baseline in cross-validation,
          so the site uses the baseline rate there. A player's yards per catch at a new school is mostly his old yards per
          catch, pulled toward average.
        </li>
        <li>
          The ranges are a little wide: on average {(avgCov * 100).toFixed(0)}% of real seasons landed inside the 80% range
          (from {(covLo * 100).toFixed(0)}% to {(covHi * 100).toFixed(0)}% depending on the stat). Touchdown ranges are the
          widest because touchdowns come in whole numbers.
        </li>
        <li>
          The chance of starting is the weakest number on the page. It comes from a small classifier with out-of-fold
          AUC of roughly 0.65 to 0.77, and it has no depth chart or roster data, only last season's usage at the
          destination. Treat 12% and 18% as the same answer.
        </li>
        <li>
          The data has no targets, so receivers are projected from catches. There is also no snap count, so "starting"
          is defined by volume, such as 150 pass attempts for a quarterback.
        </li>
        <li>
          Players without stats last season (redshirts, deep backups, many lower-division players) lean on recruiting
          rating and averages. About a quarter of transfers could not be matched to any recorded stats.
        </li>
        <li>
          Transfer portal records start with the 2021 cycle, so there are only six cycles of history, and the 2021
          cycle followed the shortened COVID season. Rare moves, like a lower-division quarterback jumping to a Power 4
          school, are flagged as low confidence.
        </li>
        <li>
          Destinations are described by last season. The model doesn't know about coaching changes, new offensive
          schemes, injuries, or who else a school signs after the projection was built.
        </li>
      </ul>
      <p className="fine">
        The full evaluation, including feature importance (SHAP) and results by cycle, is in reports/evaluation.md in the
        project repository.
      </p>
    </main>
  )
}
