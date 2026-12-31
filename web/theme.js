/*
 * DogStack 1.8.0 — 主題與語言。由 DogStack repo 同步，請勿在各專案手改。
 * 在 <head> 以 <script src="theme.js"></script> 載入，不加 defer 或 type="module"，畫面出現前就套用。
 * 沒有儲存選擇時跟隨系統。網址帶 ?theme=light 或 ?theme=dark 時固定主題且不儲存，供官網內嵌展示使用。
 * 語言由 <script src="theme.js" data-locales="zh-TW en"> 列出，第一個是預設。記住選擇並同步 <html lang>。
 * ?lang=en 固定語言且不儲存。翻譯內容放在各產品的語言包，由 dogstack-i18n.js 載入。
 */
(() => {
  const key = 'dogstack.theme'
  const root = document.documentElement
  const system = matchMedia('(prefers-color-scheme: dark)')
  const valid = value => value === 'light' || value === 'dark' ? value : 'system'
  const pinned = valid(new URLSearchParams(location.search).get('theme'))
  const read = () => { try { return valid(localStorage.getItem(key)) } catch { return 'system' } }
  let choice = pinned === 'system' ? read() : pinned

  function apply() {
    if (choice === 'system') root.removeAttribute('data-theme')
    else root.dataset.theme = choice
    dispatchEvent(new CustomEvent('dogstack:theme', { detail: { choice, dark: theme.dark } }))
  }
  const theme = window.dogstackTheme = {
    get choice() { return choice },
    get dark() { return choice === 'dark' || (choice === 'system' && system.matches) },
    set(value) {
      choice = valid(value)
      if (pinned === 'system') {
        try { choice === 'system' ? localStorage.removeItem(key) : localStorage.setItem(key, choice) } catch { /* 無法儲存時仍套用於本頁 */ }
      }
      apply()
    },
  }
  system.addEventListener('change', apply)
  addEventListener('storage', event => {
    if (pinned === 'system' && (event.key === key || event.key === null)) { choice = read(); apply() }
  })
  apply()
})()

;(() => {
  const key = 'dogstack.locale'
  // 頁面以 data-locales 列出支援的語言，第一個是預設。內容與語言包的 manifest.json 一致。
  const locales = (document.currentScript?.dataset.locales ?? 'zh-TW en').split(' ')
  const valid = value => locales.includes(value) ? value : null
  const pinned = valid(new URLSearchParams(location.search).get('lang'))
  const read = () => { try { return valid(localStorage.getItem(key)) } catch { return null } }
  let value = pinned ?? read() ?? locales[0]

  function apply() {
    document.documentElement.lang = value
    dispatchEvent(new CustomEvent('dogstack:locale', { detail: { value } }))
  }
  window.dogstackLocale = {
    get value() { return value },
    locales,
    set(next) {
      value = valid(next) ?? locales[0]
      if (!pinned) try { localStorage.setItem(key, value) } catch { /* 無法儲存時仍套用於本頁 */ }
      apply()
    },
  }
  addEventListener('storage', event => {
    if (!pinned && (event.key === key || event.key === null)) { value = read() ?? locales[0]; apply() }
  })
  apply()
})()
