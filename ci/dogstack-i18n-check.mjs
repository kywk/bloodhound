#!/usr/bin/env node
// DogStack i18n 1.0.0 — checks language packs. Synced from the DogStack repo; do not edit copies.
// node dogstack-i18n-check.mjs <locales dir> [--html <page with theme.js>]... [--codes <JSON array of server codes>]
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseArgs } from 'node:util'

const { values, positionals: [dir] } = parseArgs({
  allowPositionals: true,
  options: { html: { type: 'string', multiple: true, default: [] }, codes: { type: 'string' } },
})
if (!dir) { console.error('Usage: dogstack-i18n-check.mjs <locales dir> [--html file] [--codes file]'); process.exit(2) }

const problems = []
const json = path => JSON.parse(readFileSync(path, 'utf8'))
const same = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())
const forms = message => typeof message === 'string' ? [message] : Object.values(message)
const names = text => new Set([...text.matchAll(/\{(\w+)(?:, number)?\}/g)].map(match => match[1]))
const all = message => new Set(forms(message).flatMap(text => [...names(text)]))

const manifest = json(join(dir, 'manifest.json'))
const tags = manifest.locales.map(locale => locale.tag)
const folders = readdirSync(dir, { withFileTypes: true }).filter(entry => entry.isDirectory()).map(entry => entry.name)
if (!same(tags, folders)) problems.push(`manifest.json lists ${tags}, folders are ${folders}`)
for (const role of ['source', 'default']) if (!tags.includes(manifest[role])) problems.push(`manifest.json: ${role} is not a listed locale`)
for (const { tag, name } of manifest.locales) {
  if (!name) problems.push(`manifest.json: ${tag} has no name`)
  if (Intl.getCanonicalLocales(tag)[0] !== tag) problems.push(`manifest.json: write ${tag} as ${Intl.getCanonicalLocales(tag)[0]}`)
}

const packs = {}
for (const tag of tags.filter(tag => folders.includes(tag))) {
  packs[tag] = Object.fromEntries(readdirSync(join(dir, tag)).filter(file => file.endsWith('.json'))
    .map(file => [file.slice(0, -5), json(join(dir, tag, file))]))
}
const source = packs[manifest.source] ?? {}
const codes = values.codes ? json(values.codes) : null

for (const [tag, pack] of Object.entries(packs)) {
  // The source language shows the server's own words, so it needs no server.json.
  const { server, ...ui } = pack
  if (tag === manifest.source) { if (server) problems.push(`${tag}/server.json: the server already writes this language`) }
  else if (codes && !same(codes, Object.keys(server ?? {}))) {
    const have = new Set(Object.keys(server ?? {}))
    problems.push(`${tag}/server.json: missing ${codes.filter(code => !have.has(code))}; unknown ${[...have].filter(code => !codes.includes(code))}`)
  }
  if (!same(Object.keys(ui), Object.keys(source))) problems.push(`${tag}: files differ from ${manifest.source}`)

  const required = new Intl.PluralRules(tag).resolvedOptions().pluralCategories
  for (const [file, entries] of Object.entries(pack)) {
    for (const [key, message] of Object.entries(entries)) {
      const at = `${tag}/${file}.json ${key}`
      if (typeof message === 'object') {
        const lack = required.filter(category => !(category in message))
        if (lack.length || !message.other) problems.push(`${at}: plural needs ${required}`)
      }
      if (forms(message).some(text => typeof text !== 'string' || !text.trim())) problems.push(`${at}: empty`)
      if (/\{(?!\w+(?:, number)?\})/.test(forms(message).join(''))) problems.push(`${at}: malformed placeholder`)
    }
    if (file === 'server' || tag === manifest.source) continue
    const base = source[file] ?? {}
    for (const key of new Set([...Object.keys(base), ...Object.keys(entries)])) {
      const at = `${tag}/${file}.json ${key}`
      if (!(key in entries)) problems.push(`${at}: missing`)
      else if (!(key in base)) problems.push(`${at}: not in ${manifest.source}`)
      else {
        // count may appear in one language only: some need the number for grammar, others leave it out.
        const [a, b] = [all(base[key]), all(entries[key])].map(set => { set.delete('count'); return set })
        if (!same(a, b)) problems.push(`${at}: placeholders are ${[...b]}, expected ${[...a]}`)
      }
    }
  }
}

const expected = [manifest.default, ...tags.filter(tag => tag !== manifest.default)].join(' ')
for (const page of values.html) {
  const found = existsSync(page) && readFileSync(page, 'utf8').match(/<script[^>]*theme\.js[^>]*data-locales="([^"]*)"/)?.[1]
  if (found !== expected) problems.push(`${page}: theme.js needs data-locales="${expected}"`)
}

for (const problem of problems) console.error(problem)
console.log(problems.length ? `${problems.length} problem(s)` : `Language packs OK: ${tags.join(', ')}`)
process.exitCode = problems.length ? 1 : 0
