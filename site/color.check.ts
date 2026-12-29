// run: node color.check.ts
import assert from 'node:assert'
import { readFileSync } from 'node:fs'
import { colorOf, contrast, onColor } from './src/color.ts'

assert.equal(onColor('#ffc627'), '#000000')
assert.equal(onColor('#041e42'), '#ffffff')
assert.equal(colorOf({ color: null }), '#000000')
const teams: { team: string; color: string | null }[] = JSON.parse(readFileSync(new URL('public/data/teams.json', import.meta.url), 'utf8'))
for (const t of teams) assert.ok(contrast(colorOf(t), onColor(colorOf(t))) >= 4.5, t.team)
console.log(`ok: ${teams.length} team colors readable`)
