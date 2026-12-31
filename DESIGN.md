---
design-version: 1.7.0
navigation-pattern: topbar
---

# Bloodhound 介面設計

> **共用設計以 [DogStack](https://github.com/kywk/DogStack) 為準。** 任何介面、版型或樣式工作開始前，必須先讀 DogStack 的 [DESIGN.md](https://github.com/kywk/DogStack/blob/main/DESIGN.md)（本機位於 `~/workspace/DogStack`）。嚴格共用層與本檔衝突時，以 DogStack 為準。本專案的 `web/dogstack.css`、`web/theme.js`、`web/dogstack-i18n.js` 與 `ci/dogstack-i18n-check.mjs` 由 DogStack 同步，禁止直接修改；共用元件的異動先改 DogStack，再同步回來。主色由本專案的 `--color-brand-*` 覆寫。

Bloodhound 讓維運工程師分析 API 欄位異動對下游服務與畫面的影響。影響分析建立可重驗的報告，架構探索提供唯讀呼叫圖與清單。兩頁共用 [shell.css](web/shell.css) 和 [shell.js](web/shell.js)，並在其後載入 [dogstack.css](web/dogstack.css)。

## 保留差異

| 差異 | 理由 |
|---|---|
| 頂部導覽 | 只有兩個主要頁面，工作台與關聯圖需要整個寬度。全線僅本產品使用。 |
| 架構探索固定深色 | 長時間檢視大量節點與連線，深底讓服務顏色與線型容易分辨。不受主題選擇影響，只有列印改用淺色。帳號選單因此不顯示主題列，避免誤以為會改變該頁。 |
| 雙欄工作區各自捲動 | 編輯變更案時要對照報告。面板內距由各欄自訂，間距由格線提供。 |
| 探索工具列、目錄與視角控制 | 與畫布高度、收合面板連動，矮視窗需要壓縮。檢視切換保留原生單選鈕，外觀比照 `ds-switch`。 |
| 依據標籤的實線與虛線框 | 對應圖上的直接呼叫與推論線型，不使用 `ds-status`。 |
| 驗證入口滿寬按鈕，高 44 px | 整頁只有一個動作。 |
| 路徑搜尋寬 240 px | 完整顯示可搜尋的項目提示。 |

## 品牌與色彩

[品牌目錄](web/brand/) 的尋血獵犬圖像為暫定版。完整識別用 logo.png，頂欄用 mark.svg，分頁用 favicon.svg，驗證入口用 hero.webp（1280 × 640，由 README 的 [hero.png](docs/assets/brand/hero.png) 轉出）。logo.png 只供文件與對外使用，網頁不載入。工作台保留報告空間，頂欄以圖標搭配文字。

| CSS 變數 | 用途與值 |
|---|---|
| `--color-brand-primary`、`--color-brand-hover`、`--color-brand-subtle` | 主操作 #A65718、懸停 #88430F、淡底 #FCF1E6。深色主題以 #EBA066 為主色，懸停與淡底由它混合 |
| `--nav` | 主色 34% 混合 #091629，深底配白字。深色主題改以主色 10% 混合深色頁底，比面板暗，下緣加細線 |
| `--header-height` | 頂欄 64 px |

判定與狀態使用 `ds-status` 的語意色。文字、圖示與淡底成對出現，不能只靠顏色傳達。

| 語意 | 顏色 | 圖示 |
|---|---|---|
| 有影響 | danger | 閃電 |
| 待確認 | warning | 圓框問號 |
| 已排除 | success | 圓框勾號 |
| 風險提示 | warning | 三角驚嘆號 |
| 錯誤 | #A13633，底 #FFF1EE。深色用 danger | 無，用 `role="alert"` |
| 資料缺口 | #845009，底 #FFF5DF，框 #F6DFB6。深色用 warning | 可收合清單 |
| 完成提示 | #FFF，底 #12654C | 無，用 `role="status"` |

互動狀態一律用 `--accent`、`--accent-hover`、`--tint`。

### 主題

- 工作台與驗證入口支援系統、淺色、深色，預設跟隨系統。顏色寫成 `light-dark(淺色, 深色)`，深色底盤引用 `--ds-dark-*`。
- 登入後在右上「更多功能」切換，驗證入口在右上「顯示設定」切換。兩處由 [shell.js](web/shell.js) 的 `preferences` 產生，主題在上、語言在下。架構探索固定深色，只顯示語言列。
- 欄位在深色主題使用頁底色與 `--ds-dark-field` 邊框，和面板區分。程式碼節錄維持深底。
- 驗證入口插畫用 `.ds-art`，兩種主題都是淺底深字，完整顯示不裁切。只有右側登入區隨主題切換。
- 官網維持淺色，內嵌展示以 `?theme=light` 固定，獨立展示跟隨系統。

### 語言

- 工作台、架構探索與驗證入口提供繁體中文與英文，預設繁體中文。狀態只用 [theme.js](web/theme.js) 的 `dogstackLocale`。切換後選單保持開啟，輸入、篩選、分頁與展開狀態不變。
- 文字放在 [web/locales/](web/locales/manifest.json) 的語言包，由 DogStack 的 `dogstack-i18n.js` 讀取，[i18n.js](web/i18n.js) 只負責接到畫面。HTML 只標 `data-i18n` 鍵，頁面在 `<html data-packs>` 列出需要的檔案。只下載目前語言，就緒後才顯示畫面。載入失敗時保留原語言並提供重試。
- 整句翻譯，數值用 `{count}` 或 `{count, number}` 代入，單複數寫成 `one`、`other`。日期與數字依介面語言格式化，時區不變。
- 新增語言時加入語言包、`manifest.json` 一列與兩頁 `theme.js` 的 `data-locales`，不必改程式。選單依 `manifest.json` 產生，超過三種改用下拉選單。
- 伺服器的判定理由、風險、用途標籤、資料缺口與錯誤訊息附有代碼，譯文在各語言的 `server.json`。中文介面、沒有代碼的舊報告與未知代碼顯示伺服器原文。使用者填寫的內容、契約檔的說明、AI 產出、證據與合成資料不翻譯。送往伺服器的值與語言無關。
- 中文以外的語言較長，只在 `html:not(:lang(zh))` 調整窄欄排列，中文版面不變。

頂欄導覽 15 px、項目高 40 px、圖示 20 px。內容外距左右隨視窗調整為 16 至 40 px。600 px 以下欄位高 44 px。緊密的圖表工具及行內連結可縮小，保留鍵盤焦點和文字名稱。線條粗 1.8、圓角端點、24 × 24 座標。對話框使用原生 dialog、具名標題與可捲動內容，頁首與頁尾固定。操作與欄位選單寬 580 px、證據 800 px、時間與版本 520 px。多行欄位隨內容增高，上限 40vh。完成提示在右上約 3 秒，錯誤留在操作附近，進度與判定保留文字。

轉場 0.15 秒，只用在顏色與邊框。未分析示意圖的流向動畫播放一次。`prefers-reduced-motion` 時全部取消。

## 身分與導覽

- 身分由站點代理處理。首次載入目錄或呼叫圖收到 401 時，顯示企業驗證入口。站點登入後按「重新驗證身分」重載原網址。代理未提供通用登入或登出網址，前端不收密碼、不建立登入狀態。
- 驗證頁桌機左 55% 放完整插畫、產品名和定位，右 45% 面板底色、內容上限 400 px。左側單色淡底，不用漸層。寬度 800 px 以下上下排列，高度 540 px 以下優先顯示操作。
- 頂欄圖標回工作台。次導覽顯示目前專案、頁面與示範狀態。右上「更多功能」顯示工作區和站點帳號，僅工作台管理者可進入 AI 設定。寬度 960 px 以下由左上按鈕開合主導覽。Esc 或點選空白處關閉並回復焦點，切至其他控制項時保留新焦點。跨越 960 px 斷點時，若焦點仍在即將收起的「AI 設定」，焦點回到「更多功能」。

## 工作台

頁面由上至下為 64 px 頂欄、44 px 專案脈絡、72 px 頁首與工作區。工作區兩欄是相隔 16 px 的 `ds-panel`，欄內以分隔線區分，不再放卡片。左欄寬 `clamp(365px, 29vw, 420px)`，右欄填滿剩餘寬度、內容上限 1160 px。

1. **左欄**　依序放變更案與重設、部署環境與時間版本、上游操作與目錄、編號變更。每筆變更先選種類和方向，再填欄位、新舊規則及可收合的範例。左欄內容獨立捲動，底部同列放 AI 管道與「開始分析」。
2. **未分析**　右欄標示「尚未分析」，示意圖從上游分流至下游服務與 API，再匯入前端功能。操作提示在旁，1110 px 以下移到下方。接著是僅示範站提供的三個套用案例，最後是三種判定的解釋。
3. **已分析**　報告標題、狀態與三個外框按鈕同列，依序為「帶入變更案」、「複製摘要」、「複製連結」。600 px 以下按鈕另起一列等分，425 px 以下只留文字。瀏覽器分頁標題前加操作識別碼。案件摘要下方，先列去重的服務、API、前端功能，再列可直接篩選的路徑數。非零判定數字加底線。顏色與圖示依[語意色](#品牌與色彩)。資料缺口維持在分頁上方。其下用分頁切換「影響路徑」、「AI 判讀」與「變更內容」，停用 AI 時不顯示該頁。切換不清除搜尋、篩選與展開狀態。按判定數字會回到「影響路徑」。輪詢更新保留目前分頁，新報告從「影響路徑」開始。AI 狀態顯示在分頁名稱旁，並由輔助科技播報。
4. **路徑**　同一工具列左側用切換鈕篩選判定、風險與多欄位，右側放筆數、搜尋與展開控制，換頁在下方。每列先列判定、服務流向與跳數，再列變更編號、終點、風險及理由。各路徑以分隔線區分，展開後逐跳呈現服務、操作、版本、欄位、用途與證據。共同用途按各變更重新從 1 編號。
5. **窄版**　1110 px 以下統計改兩排三欄。900 px 以下頁名區高 64 px，編輯與報告改上下排列，提供「返回變更案」。600 px 以下搜尋獨占一列，路徑流向另起一行。長路由、版本與來源允許折行。

### 快速鍵

| 按鍵 | 工作台 | 架構探索 |
|---|---|---|
| Ctrl／⌘ K | 開啟「選擇上游操作」並聚焦搜尋 | 展開目錄並聚焦、全選搜尋文字 |
| Enter（搜尋框） | 選取第一筆 | 開啟第一筆 |
| ↑ ↓ | 在搜尋框與結果間移動 | 相同 |
| Ctrl／⌘ Enter | 送出分析 | 無 |

對話框開啟時停用全域快速鍵，輸入法選字時不觸發。按鍵提示依作業系統顯示，900 px 以下隱藏。

### 固定文案

動作在按鈕、提示與文件中使用同一名稱。判定、種類與方向的代碼集中在 [terms.js](web/terms.js)，各語言的文字在語言包。英文譯名見[詞彙表](GLOSSARY.md#英文譯名)。

| 位置 | 文案 |
|---|---|
| 頁名 | 影響分析工作台、架構探索 |
| 區塊 | 變更案、欄位變更、分析報告 |
| 報告分頁 | 影響路徑、AI 判讀、變更內容 |
| 報告狀態 | 尚未分析、分析中…、分析完成、已儲存報告、先前報告、讀取失敗 |
| 判定 | 有影響、待確認、已排除 |
| 路徑篩選 | 全部、三種判定、有風險、多欄位。後兩者僅在有符合項目時出現 |
| 變更種類 | 語意變更、新增欄位、移除欄位、型別變更、新增列舉值、操作下架 |
| 方向 | 輸入、輸出、雙向、表格 |
| 未分析標題 | 欄位變更會影響哪些服務與畫面？ |
| 空結果 | 沒有符合條件的路徑。沒有符合的上游操作 |
| 探索提示 | 沒有線不代表沒有呼叫。動態呼叫與未索引的服務可能缺漏。 |

## 架構探索

依[探索規格](docs/requirements/architecture-explorer.md)保留深色頁面，畫布、面板、文字與操作強調使用共用深色底盤與深色主色。桌機左目錄、中央工具列與圖面、右明細。兩側各 320 px，901–1180 px 各 250 px，可獨立收合，皆收合時圖面滿寬。

- 預設服務總覽。鍵盤操作見[快速鍵](#快速鍵)。操作視圖以黃色 #FFD23F 標起點，呼叫端在左、被呼叫端在右。HTTP 用圓形、SAP 菱形、前端圓角方形。保留仍可見服務的顏色，依節點數由多至少補滿八色，其餘用灰藍色。直接呼叫用實線箭頭，推論用虛線箭頭。圖例、線型與內部方法見[圖形契約](docs/architecture/architecture-explorer.md)。
- 960 × 540 px 仍用 3D 圖。高度 720 px 以下的桌機圖例在畫布下方獨立換行，工具列換行時無須捲動即可重設視角。900 px 以下依序顯示目錄、等價清單與明細，600 px 以下每列附欄名。保留分享重查及帶入同版操作。

## 驗收

以[合成驗收基準](docs/requirements/spec.md#合成驗收基準)比對報告與圖形。桌機 1440 × 960、1024 × 768 和手機 390 × 844、320 × 680 都要能完成同一流程。

以 WCAG 2.2 AA 為目標。驗收鍵盤、焦點、減少動態、200% 放大與整頁無橫向溢位。依[驗收命令](.agent-rules/verification.md)重播，涵蓋站點拒絕與重試、窄版選單、時間與版本錯誤、報告和探索。截圖只用合成資料。

## 官網設計規範 / Website Design Specification

### 定位與組裝來源 / Scope & Build Entrypoint

- **繁體中文（zh-TW）**：Bloodhound 官方介紹網站原始碼位於 [site/](site/)（`index.html`、`site.css`、`frame.css`、`site.js`、`demo-api.js`、`build.sh`），透過 `sh site/build.sh <out>` 組裝靜態網頁與合成資料互動展示版（`./demo/`）。展示版由 [web/](web/) 介面、合成基準 [fixtures/go-demo/](fixtures/go-demo/) 與靜態攔截層 [site/demo-api.js](site/demo-api.js) 組成，不更動核心應用原始碼。
- **English (en)**: The Bloodhound homepage source lives under [site/](site/) and builds via `sh site/build.sh <out>` into a static site plus a self-contained synthetic Live Demo (`./demo/`). The demo stages [web/](web/) alongside [fixtures/go-demo/](fixtures/go-demo/) and [site/demo-api.js](site/demo-api.js) without modifying core application source files.

### 頂欄導覽契約 / Top Navigation Bar Contract

- **繁體中文（zh-TW）**：頂欄 `.site-header` 固定高 64 px，採用產品主色 `--color-brand-primary`（`#A65718`）配 `#FFFFFF` 文字與柔和陰影。左側品牌圖標依下方共用規格呈現。每個主導覽文字連結前皆附 18 px 線性 SVG 圖示；右側依序配置分段式語言切換器（`EN` / `繁中`，`role="group"`、`data-locale`、`aria-pressed`）、`Live Demo`（`./demo/`，`data-nav-demo="true"`）與 `GitHub`（`https://github.com/kywk/bloodhound`）。視口寬度 `< 1280 px` 時由漢堡按鈕開合選單，支援 `Escape` 與點擊外部關閉並回復焦點，桌面與行動版皆零水平溢位。
- **English (en)**: The sticky 64 px `.site-header` uses `--color-brand-primary` (`#A65718`) with `#FFFFFF` foreground text. Use the shared mark treatment below. Every `<nav>` link renders an 18 px inline stroke SVG icon before its label. Right-aligned controls provide the segmented `EN` / `繁中` language switcher (`role="group"`, `data-locale`, `aria-pressed`), `Live Demo` (`./demo/`, `data-nav-demo="true"`), and `GitHub` (`https://github.com/kywk/bloodhound`). At `< 1280 px`, a drawer toggle opens and closes cleanly via click or `Escape` (restoring focus) with zero horizontal overflow.

### 官網共用版心 / Shared website frame v1

- 七站共用同一份 `frame.css`，最後載入。頂列、首屏、各節（含預覽）及頁尾各使用一層 `.site-frame`，背景可滿版。以可用頁寬減 48px，上限 1280px，水平置中，不再加左右內距。1440px 時左右界為 80 / 1360，1280px 時為 24 / 1256。
- 頂列高 64px，34px 品牌圖靠左，導覽與品牌間隔 24px，操作列靠右。低於 1280px 改為右側選單。首屏欄寬 11:9，間隔 48px，900px 以下含 900px 改單欄。產品預覽內部保留原生版型。
- Load the identical frame.css last across all seven sites. Use one centered frame per header, hero, section, preview and footer. Cap content at 1280px with 24px minimum gutters. Align the brand left and controls right in a 64px bar. Collapse navigation below 1280px and stack the 11:9 hero at 900px or narrower. Keep product layouts inside previews.

建置保留首頁 CSS 與 JS 原檔，HTML 引用加上各檔內容的 SHA-256 查詢參數 `?v=`。The build versions homepage stylesheet and script URLs by content while keeping filenames unchanged.

### 首頁閱讀順序 / Homepage Reading Order

| 錨點 | 繁體中文 | English |
|---|---|---|
| `#top` | 短標題說明能找出受影響的服務與畫面，一句交代如何追蹤欄位。保留插畫與流向圖，主按鈕開啟線上展示，次按鈕前往預覽。 | Name the affected services and screens in the headline. Explain field tracing in one sentence. Keep the artwork and flow diagram. Lead with Live Demo and offer only the preview as a secondary action. |
| `#core-value` | 用預設的含稅金額案例各舉一條有影響、待確認、已排除的路徑，省略重複的徽章與痛點介紹。 | Use the default tax example to illustrate Affected, Needs Review and Excluded with one path each. Skip badges and repeated introductions. |
| `#workbench`、`#explorer` | 分頁切換變更案、影響報告與架構探索，保留完整展示入口。原探索錨點直接選取探索。 | Switch between change editing, impact reports and architecture exploration. Keep Full Demo visible and open the graph on the original explorer link. |
| `#capabilities` | 欄位證據、版本、AI 判讀和讀取權限放在預設收合的原生 `details`。 | Put evidence rules, version scope, AI review and read access in a native `details` element, closed by default. |
| `#quickstart` | 保留 Go 版本、可複製的本機合成試跑指令與文件連結。 | Show the Go requirement, copyable local demo commands and documentation links. |

### 雙語與零外部依賴 / Bilingual Scope & Zero-CDN Policy

- **雙語範圍 / Bilingual Scope**：文字放在 [site/locales/](site/locales/manifest.json)，格式與產品相同，語言按鈕由 `manifest.json` 產生。初始 HTML 與英文語言包一致，由 [i18n.mjs](tests/i18n.mjs) 核對。官網預設以英文載入（`<html lang="en">`），透過頂欄切換器在原頁切換英文（`en`）與繁體中文（`zh-TW`），涵蓋頁面、功能分頁與操作說明。內嵌展示直接載入合成資料 Demo，以 `?lang=` 帶入官網語言，切換時同步且不重新載入，並隱藏重複導覽。獨立展示與產品頁使用自己的[語言選擇](#語言)。Bloodhound 示範模式依既有設計免登入直接進入工作台（正式環境由反向代理驗證身分）。
- **零外部 CDN / Zero External CDN**：字體僅使用本機 `"Inter", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif` 與等寬字堆疊，不載入任何外部字體或腳本 CDN。

Initial HTML matches the English strings in `site.js`. The language switch updates the homepage including preview tabs and instructions in place. The embedded demo follows the homepage language without reloading. The standalone demo keeps its own language choice. Serve all fonts and scripts locally.

- **互動狀態 / Interaction state**：切換語系更新官網與內嵌展示的文字，保留作用中的分頁、未儲存的欄位、分析結果、搜尋、篩選、路徑展開與探索狀態。重按目前語系不重繪。選取其他案例後重新分析才更新結果。
Changing languages preserves the active tab, edits, report, search, filters, expanded paths and explorer state. Selecting the current language does nothing.

### 官網文字渲染 / Website text rendering

七站沿用 Husky 的原生文字渲染。共用 frame.css 管理字型、合成字重、平滑方式、字距與行高。品牌 20px/700、字距 -0.025em，導覽和操作連結 14px/600，語系 12px/600，行高均為 1.6。導覽圖示 18px，操作列高 36px，語系按鈕高 30px。不得在個站另設字型平滑或合成策略。驗收須比對最終渲染和相同文字的筆畫。
Use native rasterization and the shared frame.css typography across all seven sites. Check rendered glyphs and computed styles in both languages, including navigation and controls.

### 官網排版與預覽 / Website typography and preview

官網共用規格（產品工作台及其預覽內容沿用產品規格）。Shared website rules. Product screens retain their own typography.

- 字型 / Fonts: `"Inter", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif`. Code: `ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace`. Local fonts only. Root 100% (16px default).
- 正文 / Body: 14px/1.6, weight 400. H1: `clamp(1.75rem, 1.2rem + 2vw, 2.65rem)`/1.24, 700, tracking -0.025em. Lead: 0.98rem/1.75, 400. H2: `clamp(1.3rem, 1.05rem + 0.9vw, 1.7rem)`/1.32, 700, tracking -0.02em. H3: 16px/1.4, 700.
- 導覽與按鈕 / Nav and actions: 14px/600. Language switch: 12px/600. Caption 12px/400. Code 13px/1.6.
- 功能分頁 / Feature tabs: horizontal scrolling, 0.35rem gap, 44px minimum height, 0.55rem 0.95rem padding, 0.9rem/600, 3px brand underline on selection. Arrow keys, Home/End and visible focus. Synthetic data only.

## 產品線聯動 / Cross-Project Synchronization

共用元件的異動依 DogStack 流程同步至各產品。圖像、品牌色與業務互動由本產品維護。

Shared component changes start in DogStack and sync to each product. Artwork, brand color and workflows stay here.

### 產品品牌與導覽例外 / Product navigation

Bloodhound 採純頂欄。工作台與架構探索的 38 × 38 px 品牌圖直接使用 mark.svg 內建品牌底色，無白底、內距、常駐框線或外圈陰影。品牌連結保留鍵盤焦點環。管理者、一般讀者與完整 Demo 共用同一頂欄。官網嵌入預覽隱藏產品頂欄，官網本身沿用 Husky 規則。

工作台的變更案與探索頁的目錄、明細均為內容面板，無須加入側欄收合鈕或底部功能選單。

Bloodhound uses a top bar only. Both pages and the standalone demo display the mark on its own brand background with a keyboard focus ring on the link. Embedded previews hide the product header.

## 版本紀錄

- **1.7.0**　套用 DogStack 1.8.0。介面文字改為語言包，伺服器句子附代碼並提供英文。驗證入口改用 README 主視覺，插畫固定淺底。
- **1.6.0**　套用 DogStack 1.7.0，工作台、架構探索與驗證入口新增英文介面與語言選單。官網內嵌展示跟隨官網語言。
- **1.5.0**　套用 DogStack 1.6.0，工作台與驗證入口新增深色主題與主題選單。架構探索改用共用深色底盤，維持固定深色。
- **1.4.0**　套用 DogStack 1.1.1。頁首、面板、切換鈕、狀態、屬性清單與下拉選單改用共用元件。報告改為三個分頁。移除卡片套卡片、圖示方塊底、有色陰影與登入頁漸層，字級最小 12 px，字重收斂為 400、600、700。
