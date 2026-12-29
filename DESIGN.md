---
design-version: 1.3.3
navigation-pattern: topbar
---

# Bloodhound 介面設計

Bloodhound 讓維運工程師分析 API 欄位異動對下游服務與畫面的影響。影響分析建立可重驗的報告，架構探索提供唯讀呼叫圖與清單。兩頁共用 [shell.css](web/shell.css) 和 [shell.js](web/shell.js)。

## 品牌與色彩

[品牌目錄](web/brand/) 的尋血獵犬圖像為暫定版。完整識別用 logo.png，頂欄用 mark.svg，分頁用 favicon.svg，驗證入口用 login-art.webp（1536 × 1024）。logo.png 只供文件與對外使用，網頁不載入。工作台保留報告空間，頂欄以圖標搭配文字。

| CSS 變數 | 用途與值 |
|---|---|
| `--color-brand-primary`、`--color-brand-hover`、`--color-brand-subtle` | 主操作 #A65718、懸停 #88430F、淡底 #FCF1E6 |
| `--color-surface`、`--color-background`、`--color-border` | 白色 #FFF、頁底 #F5F7FA、分隔 #DFE5EC |
| `--color-text-primary`、`--color-text-secondary` | 本文 #1C293B、輔助文字 #58677A |
| `--nav` | 主色 34% 混合 #091629，深底配白字 |
| `--header-height`、`--sidebar-width`、`--sidebar-collapsed-width` | 64、248、68 px。側欄值只供產品線對照 |
| `--radius-sm`、`--radius-md`、`--radius-lg` | 8、12、16 px |
| `--spacing-unit`、`--font-size-body` | 間距單位 4 px、本文 14 px |

工作台另在 [style.css](web/style.css) 使用下列語意色。文字、圖示與淡底成對出現，不能只靠顏色傳達。

| 語意 | 文字與圖示 | 淡底 | 圖示 |
|---|---|---|---|
| 有影響 | #B72E37 | #FFEDEE | 閃電 |
| 待確認 | #8B5105 | #FFF4D9 | 圓框問號 |
| 已排除 | #076F59 | #E0F6EE | 圓框勾號 |
| 風險提示 | #983716 | #FFF4EC | 三角驚嘆號 |
| 錯誤 | #A13633 | #FFF1EE | 無，用 `role="alert"` |
| 資料缺口 | #845009 | #FFF5DF，框 #F6DFB6 | 可收合清單 |
| 完成提示 | #FFF | #12654C | 無，用 `role="status"` |

互動狀態一律用 `--accent`、`--accent-hover`、`--tint`。

採本機 Inter、Noto Sans TC 和系統字體，技術識別碼用等寬字。頁名 24、區塊 18、導覽 15、分組 12 px。內容外距以 24 px 為基準，左右隨視窗調整為 16 至 40 px。導覽列項目與一般欄位高 40 px，按鈕基準 36 px，線性圖示 20 px。緊密的圖表工具及行內連結可縮小，保留鍵盤焦點和文字名稱。線條粗 1.8、圓角端點、24 × 24 座標。對話框使用原生 dialog、具名標題與可捲動內容，頁首與頁尾固定。操作與欄位選單寬 580 px、證據 800 px、時間與版本 520 px。下拉選單以 chevron.svg 取代系統箭頭，右側留 32 px。多行欄位隨內容增高，上限 40vh。完成提示在右上約 3 秒，錯誤留在操作附近，進度與判定保留文字。

轉場 0.15 秒，只用在顏色、邊框與陰影。未分析示意圖的流向動畫播放一次。`prefers-reduced-motion` 時全部取消。

## 身分與導覽

- 身分由站點代理處理。首次載入目錄或呼叫圖收到 401 時，顯示企業驗證入口。站點登入後按「重新驗證身分」重載原網址。代理未提供通用登入或登出網址，前端不收密碼、不建立登入狀態。
- 驗證頁桌機左 55% 放完整插畫、產品名和定位，右 45% 白底、內容上限 400 px、按鈕高 48 px。寬度 800 px 以下上下排列，高度 540 px 以下優先顯示操作。
- 頂欄圖標回工作台。次導覽顯示目前專案、頁面與示範狀態。右上「更多功能」顯示工作區和站點帳號，僅工作台管理者可進入 AI 設定。寬度 960 px 以下由左上按鈕開合主導覽。Esc 或點選空白處關閉並回復焦點，切至其他控制項時保留新焦點。跨越 960 px 斷點時，若焦點仍在即將收起的「AI 設定」，焦點回到「更多功能」。

## 工作台

頁面由上至下為 64 px 頂欄、44 px 專案脈絡、76 px 頁名區與工作區。工作區兩欄相隔 16 px，白底、細邊框、16 px 圓角。左欄寬 `clamp(365px, 29vw, 420px)`，右欄填滿剩餘寬度、內容上限 1160 px。

1. **左欄**　依序放變更案與重設、部署環境與時間版本、上游操作與目錄、編號變更卡。卡片先選種類和方向，再填欄位、新舊規則及可收合的範例。左欄內容獨立捲動，底部保留 AI 管道與滿寬「開始分析」。
2. **未分析**　右欄標示「尚未分析」，示意圖從上游分流至下游服務與 API，再匯入前端功能。下方放操作提示、僅示範站提供的三個套用案例，以及三種判定的解釋。
3. **已分析**　報告標題、狀態與三個外框按鈕同列，依序為「帶入變更案」、「複製摘要」、「複製連結」。600 px 以下按鈕另起一列等分，425 px 以下只留文字。瀏覽器分頁標題前加操作識別碼。可展開的案件摘要下方，先列去重的服務、API、前端功能，再列可直接篩選的路徑數。非零判定數字加底線。顏色與圖示依[語意色](#品牌與色彩)。資料缺口和 AI 解讀另列。
4. **路徑**　標題、展開控制與搜尋在上，判定篩選、風險、多欄位與分頁在下。每卡先列判定、服務流向與跳數，再列變更編號、終點、風險及理由。展開以品牌色框線標示，逐跳呈現服務、操作、版本、欄位、用途與證據。共同用途按各變更重新從 1 編號。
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

動作在按鈕、提示與文件中使用同一名稱。判定、種類與方向集中在 [terms.js](web/terms.js)。

| 位置 | 文案 |
|---|---|
| 頁名 | 影響分析工作台、架構探索 |
| 區塊 | 變更案、欄位變更、AI 判讀、分析報告、影響路徑 |
| 報告狀態 | 尚未分析、分析中…、分析完成、已儲存報告、先前報告、讀取失敗 |
| 判定 | 有影響、待確認、已排除 |
| 路徑篩選 | 全部、三種判定、有風險、多欄位。後兩者僅在有符合項目時出現 |
| 變更種類 | 語意變更、新增欄位、移除欄位、型別變更、新增列舉值、操作下架 |
| 方向 | 輸入、輸出、雙向、表格 |
| 未分析標題 | 欄位變更會影響哪些服務與畫面？ |
| 空結果 | 沒有符合條件的路徑。沒有符合的上游操作 |
| 探索提示 | 沒有線不代表沒有呼叫。動態呼叫與未索引的服務可能缺漏。 |

## 架構探索

依[探索規格](docs/requirements/architecture-explorer.md)保留深色頁面。畫布 #060B17、面板 #0C1424、正文 #E8EDF8、次要文字 #B4C0D8、操作強調 #FFC489。桌機左目錄、中央工具列與圖面、右明細。兩側各 320 px，901–1180 px 各 250 px，可獨立收合，皆收合時圖面滿寬。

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

- **雙語範圍 / Bilingual Scope**：初始 HTML 與 `site.js` 英文文案一致。官網預設以英文載入（`<html lang="en">`），透過頂欄切換器在原頁切換英文（`en`）與繁體中文（`zh-TW`），涵蓋頁面、功能分頁與操作說明。內嵌展示直接載入合成資料 Demo，保留產品繁中介面，隱藏重複導覽。本雙語對齊範圍僅限官網與 `DESIGN.md`；核心產品應用頁面維持既有語言，Bloodhound 示範模式依既有設計免登入直接進入工作台（正式環境由反向代理驗證身分）。
- **零外部 CDN / Zero External CDN**：字體僅使用本機 `"Inter", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif` 與等寬字堆疊，不載入任何外部字體或腳本 CDN。

Initial HTML matches the English strings in `site.js`. The language switch updates the homepage including preview tabs and instructions in place. The embedded and standalone demo retains the product language. Serve all fonts and scripts locally.

- **互動狀態 / Interaction state**：切換語系只更新官網文字，保留作用中的分頁、未儲存的欄位、分析結果、搜尋、篩選、路徑展開與探索狀態。重按目前語系不重繪。選取其他案例後重新分析才更新結果。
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

共用字體、間距、色彩語意、頂欄／導覽架構、登入框架與共用元件等重大設計變更，必須同步核對並更新全部七個相關專案：**Airedale（含 Collie）**、**Bloodhound**、**Charlotte**、**Corgi**、**Husky**、**Pointer**、**Whippet**。頂欄異動同步核對產品線一致規範；尋血獵犬圖像、品牌色與業務互動由本產品維護。適用產品同步更新實作、設計與回歸，記錄例外理由。共用設計採 SemVer，架構或視覺語言重大變動升主版，新增規範升次版，一致性修正升修訂版。

**Synchronization Policy (en):** Major design changes affecting typography, spacing, semantic color tokens, navigation bar/shell patterns, login framework, or shared components MUST be synchronized across all seven related repositories (`airedale` incl. Collie, `bloodhound`, `charlotte`, `corgi`, `husky`, `pointer`, and `whippet`), updating implementations, `DESIGN.md` specifications, and regression checks together under SemVer.

### 產品品牌與導覽例外 / Product navigation

Bloodhound 採純頂欄。工作台與架構探索的 38 × 38 px 品牌圖直接使用 mark.svg 內建品牌底色，無白底、內距、常駐框線或外圈陰影。品牌連結保留鍵盤焦點環。管理者、一般讀者與完整 Demo 共用同一頂欄。官網嵌入預覽隱藏產品頂欄，官網本身沿用 Husky 規則。

下列側欄尺寸只供產品線對照。工作台的變更案與探索頁的目錄、明細均為內容面板，無須加入側欄收合鈕或底部功能選單。

Bloodhound uses a top bar only. Both pages and the standalone demo display the mark on its own brand background with a keyboard focus ring on the link. Embedded previews hide the product header. The following sidebar rules apply only to products with sidebar navigation.

### 產品側欄共用規則 / Product sidebar

- 桌面頂列高 64px。收合鈕位於主內容頂列首位，距側欄右緣 20px，垂直置中。36×36px 按鈕，1px 分隔色框、8px 圓角、表面底色。沿用 Whippet 雙態同圖示，20×20px、viewBox 0 0 20 20、無填色、currentColor 1.6 圓端圓角，rect x3 y4 width14 height12 rx2，path M7.5 4v12。切換時更新可讀名稱與 aria-expanded。
- 展開寬 248px，收合寬 68px。保留品牌、主要導覽與底部功能的圖示、目前位置、鍵盤操作及可讀名稱，滑鼠或鍵盤聚焦時顯示提示。手機保留抽屜。
- 產品品牌圖用品牌底色與側欄區隔，無常駐邊框、白底外框或外圈陰影。保留鍵盤焦點環。
- 展開時底部功能選單彈層左右各內縮 14px（248px 側欄內為 220px），對齊觸發鈕，長內容可捲動。收合時在圖示旁開啟可讀寬度選單，限制在視窗內。支援 Escape 與外部點擊關閉。
