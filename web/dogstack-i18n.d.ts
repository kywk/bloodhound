// DogStack i18n 1.0.0. Synced from the DogStack repo; do not edit copies.
export type Message = string | (Partial<Record<Intl.LDMLPluralRule, string>> & { other: string })
export type Pack = Record<string, Record<string, Message>>
export type Params = Record<string, string | number | null | undefined>
export interface Manifest {
  /** Language of the text the server writes. */
  source: string
  default: string
  locales: { tag: string; name: string }[]
}
export interface I18n<Key extends string = string> {
  readonly locale: string
  readonly locales: Manifest['locales']
  start(): Promise<void>
  set(tag: string): Promise<void>
  subscribe(notify: () => void): () => void
  has(key: string): boolean
  t(key: Key, params?: Params): string
  server(code: string | null | undefined, params: Params | null | undefined, original: string): string
  date(value: Date | number | string, options?: Intl.DateTimeFormatOptions): string
  number(value: number, options?: Intl.NumberFormatOptions): string
  onError?: (error: unknown) => void
}
/** Every "namespace.key" of a pack, for typing t(). */
export type KeysOf<P> = { [N in keyof P & string]: `${N}.${keyof P[N] & string}` }[keyof P & string]
export function createI18n<Key extends string = string>(options: {
  manifest: Manifest
  load(tag: string): Pack | Promise<Pack>
  initial?: { tag: string; pack: Pack }
}): I18n<Key>
