#!/usr/bin/env node
// Payload extractor for hermes/desktop-plugin/plugin.js, used by hermes/audit.py.
//
// Node cannot resolve '@hermes/plugin-sdk' outside the desktop app, so this
// script swaps that import for a stub (`const THEMES_AREA = 'themes'` — the
// real value from apps/desktop/src/themes/user-themes.ts), loads the plugin
// as ESM, calls register() against a fake ctx, and prints every registration
// (id, area, data) as JSON on stdout. audit.py then compares those payloads
// against the values its own derivation produces from the Lua palette source.
//
// Usage: node hermes/check-plugin.mjs hermes/desktop-plugin/plugin.js

import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const path = process.argv[2]
if (!path) {
  console.error('usage: node check-plugin.mjs <plugin.js>')
  process.exit(2)
}

const source = readFileSync(path, 'utf8')

// Replace the plugin-sdk import with local stubs. THEMES_AREA must be the
// string 'themes' (user-themes.ts); any other named import gets undefined —
// this plugin only imports THEMES_AREA, and audit.py would flag surprises.
const stubbed = source.replace(
  /import\s*\{([^}]*)\}\s*from\s*['"]@hermes\/plugin-sdk['"]/,
  (_match, names) => names
    .split(',')
    .map((n) => n.trim())
    .filter(Boolean)
    .map((n) => `const ${n} = ${n === 'THEMES_AREA' ? "'themes'" : 'undefined'}`)
    .join('\n'),
)

if (stubbed === source) {
  console.error('check-plugin: no @hermes/plugin-sdk import found to stub')
  process.exit(1)
}

const dir = mkdtempSync(join(tmpdir(), 'hearthglass-plugin-'))
const tmp = join(dir, 'plugin.mjs')
writeFileSync(tmp, stubbed)

let plugin
try {
  const mod = await import(pathToFileURL(tmp).href)
  plugin = mod.default
} catch (error) {
  console.error(`check-plugin: import failed: ${error.message}`)
  rmSync(dir, { recursive: true, force: true })
  process.exit(1)
}
rmSync(dir, { recursive: true, force: true })

if (!plugin || typeof plugin.register !== 'function') {
  console.error('check-plugin: default export missing or has no register()')
  process.exit(1)
}

const registrations = []
plugin.register({
  register: (contribution) => registrations.push(contribution),
})

process.stdout.write(JSON.stringify({
  id: plugin.id,
  name: plugin.name,
  registrations,
}))
