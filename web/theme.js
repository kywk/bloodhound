/*
 * DogStack 1.6.0 — 主題切換。由 DogStack repo 同步，請勿在各專案手改。
 * 在 <head> 以 <script src="theme.js"></script> 載入，不加 defer 或 type="module"，畫面出現前就套用。
 * 沒有儲存選擇時跟隨系統。網址帶 ?theme=light 或 ?theme=dark 時固定主題且不儲存，供官網內嵌展示使用。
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
