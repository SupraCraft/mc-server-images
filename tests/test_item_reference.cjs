'use strict'
const assert = require('node:assert/strict')
const { representative: pick } = require('../tools/patch_item_reference.cjs')
const plain = model => ({ type: 'minecraft:model', model })
const special = { type: 'minecraft:special', base: 'minecraft:item/template', model: { pose: 'standing' } }
const range = { type: 'minecraft:range_dispatch', entries: [{ model: plain('item/ring') }] }
assert.equal(pick({ type: 'minecraft:condition', on_false: range }), 'item/ring')
assert.equal(pick({ type: 'minecraft:composite', models: [null, plain('block/head')] }), 'block/head')
assert.equal(pick({ type: 'minecraft:select', fallback: special }), special.base)
assert.equal(pick({ type: 'minecraft:select', cases: [{ model: range }] }), 'item/ring')
assert.equal(pick({ ...range, fallback: plain('item/fallback') }), 'item/fallback')
const loop = { type: 'minecraft:condition' }
loop.on_false = loop
for (const node of [null, loop, plain({}), plain('item/../invalid'), {}, { ...range, entries: [] }]) {
  assert.equal(pick(node), null)
}
console.log('5 model selections and 6 negative controls passed')

if (process.argv[2]) {
  const fs = require('node:fs')
  const rows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))
  const targets = ['compass']
  const colors = 'white orange magenta light_blue yellow lime pink gray light_gray cyan purple blue brown green red black straw'
  targets.push(...colors.split(' ').map(c => c + '_bed'))
  for (const wax of ['', 'waxed_']) {
    for (const stage of ['', 'exposed_', 'weathered_', 'oxidized_']) {
      targets.push(wax + stage + 'copper_golem_statue')
    }
  }
  for (const name of targets) {
    const matches = rows.filter(row => row.name === name)
    assert.equal(matches.length, 1, name)
    const value = matches[0].texture
    assert.ok(typeof value === 'string' && value.length && !value.includes('missingno'), name)
  }
  console.log(JSON.stringify({ representatives: targets.length, inventoryArtAccepted: false }))
}
