'use strict'
// Target only the pinned disposable extractor. Find a static reference for the
// existing single-texture index. This cannot represent transforms or poses.
const fs = require('node:fs')
const { createHash } = require('node:crypto')

function representative (node, depth = 0) {
  if (depth > 32 || !node || typeof node !== 'object') return null
  const next = value => representative(value, depth + 1)
  const first = values => {
    if (!Array.isArray(values)) return null
    for (const value of values) {
      const result = next(value)
      if (result) return result
    }
    return null
  }
  switch (node.type) {
    case 'minecraft:special':
    case 'minecraft:model': {
      const name = node.type === 'minecraft:special' ? node.base : node.model
      return typeof name === 'string' && /^(minecraft:)?(item|block)\/[a-z0-9_/-]+$/.test(name) ? name : null
    }
    case 'minecraft:condition': return next(node.on_false) || next(node.on_true)
    case 'minecraft:composite': return first(node.models)
    case 'minecraft:select':
    case 'minecraft:range_dispatch': {
      const entries = node.type === 'minecraft:select' ? node.cases : node.entries
      return next(node.fallback) || (Array.isArray(entries) && first(entries.map(x => x && x.model))) || null
    }
    default: return null
  }
}

function patch (file) {
  const raw = fs.readFileSync(file)
  const id = createHash('sha1').update('blob ' + raw.length + '\0').update(raw).digest('hex')
  if (id !== '13c47fc34ea3283f4996d360b49b9f9db25a0165') throw Error('extractor source drift')
  const src = raw.toString()
  const start = src.indexOf('        switch (t.model.type) {')
  const end = src.indexOf('\n      }', start)
  if (start < 0 || end < start) throw Error('model switch drift')
  const replacement = [
    '        const ref = representative(t.model)',
    '        if (!ref) {',
    '          console.warn("UNRESOLVED_ITEM_REFERENCE", name, t.model.type)',
    '          return null',
    '        }',
    '        return extractModel(ref, path)'
  ].join('\n')
  fs.writeFileSync(file, src.slice(0, start) + replacement + src.slice(end) +
    '\n' + representative.toString() + '\n')
}

if (require.main === module) patch(process.argv[2])
module.exports = { representative, patch }
