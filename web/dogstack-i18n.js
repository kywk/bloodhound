/*
 * DogStack i18n 1.0.0 — language pack runtime. Synced from the DogStack repo; do not edit copies.
 * Works with React, Vue and plain JS. Pack format and rules: ARCHITECTURE.md in DogStack.
 */

// Turns { shell: { signIn: 'Sign in' } } into { 'shell.signIn': 'Sign in' }.
function flatten(pack) {
  const messages = new Map()
  for (const [namespace, entries] of Object.entries(pack)) {
    for (const [key, message] of Object.entries(entries)) messages.set(namespace + '.' + key, message)
  }
  return messages
}

/**
 * manifest: contents of locales/manifest.json
 * load(tag): returns the pack, or a promise of it, as { namespace: { key: message } }
 * initial: optional { tag, pack } that is already in the bundle
 */
export function createI18n({ manifest, load, initial }) {
  const shared = () => globalThis.window?.dogstackLocale
  const supported = tag => manifest.locales.some(locale => locale.tag === tag)
  const packs = new Map()
  const formats = new Map()
  const listeners = new Set()
  let current = manifest.default
  let turn = 0
  let shown = false

  if (initial) { packs.set(initial.tag, flatten(initial.pack)); current = initial.tag }

  async function fetchPack(tag) {
    if (!packs.has(tag)) packs.set(tag, flatten(await load(tag)))
  }
  function show(tag) {
    if (tag === current && shown) return
    current = tag
    shown = true
    for (const notify of [...listeners]) notify()
  }

  // theme.js owns the choice. Other tabs and embedding pages change it there.
  async function follow() {
    const tag = shared()?.value ?? manifest.default
    const id = ++turn
    await fetchPack(tag)
    if (id === turn) show(tag)
  }

  // theme.js has already marked the page with a language that could not be loaded.
  function keep(error) {
    const root = globalThis.document?.documentElement
    if (root) root.lang = current
    api.onError?.(error)
  }

  function format(kind, options) {
    const id = current + kind + JSON.stringify(options ?? {})
    if (!formats.has(id)) formats.set(id, new Intl[kind](current, options))
    return formats.get(id)
  }

  const api = {
    get locale() { return current },
    locales: manifest.locales,

    /** Loads the chosen language. Mount the app after this settles. Falls back to the default language. */
    async start() {
      globalThis.window?.addEventListener('dogstack:locale', () => { follow().catch(keep) })
      try { await follow() } catch (error) {
        if (!packs.has(current)) { current = manifest.default; await fetchPack(current) }
        shown = true
        keep(error)
      }
    },

    /** Switches after the pack has loaded. On failure the current language stays and the promise rejects. */
    async set(tag) {
      if (!supported(tag)) throw new RangeError('Unsupported locale: ' + tag)
      const id = ++turn
      await fetchPack(tag)
      if (id !== turn) return
      if (shared()) shared().set(tag)
      show(tag)
    },

    /** Called after every change of language. Returns the function that unsubscribes. */
    subscribe(notify) { listeners.add(notify); return () => listeners.delete(notify) },

    has: key => packs.get(current)?.has(key) ?? false,

    /** {name} inserts a value as is, {name, number} formats it. Plural messages follow params.count. */
    t(key, params = {}) {
      let message = packs.get(current)?.get(key)
      if (message === undefined) return key
      if (typeof message === 'object') message = message[format('PluralRules').select(Number(params.count))] ?? message.other
      return message.replace(/\{(\w+)(, number)?\}/g, (whole, name, number) => {
        if (!(name in params)) return whole
        return number ? format('NumberFormat').format(params[name]) : String(params[name] ?? '')
      })
    },

    /** Text the server wrote. The source language shows it as is, others look up server.<code>. */
    server(code, params, original) {
      if (current === manifest.source || !code || !api.has('server.' + code)) return original
      return api.t('server.' + code, params ?? {})
    },

    date: (value, options) => format('DateTimeFormat', options).format(new Date(value)),
    number: (value, options) => format('NumberFormat', options).format(value),
    onError: undefined,
  }
  return api
}
