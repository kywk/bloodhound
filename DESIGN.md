---
design-version: 1.2.1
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

- **繁體中文（zh-TW）**：Bloodhound 官方介紹網站原始碼位於 [site/](site/)（`index.html`、`site.css`、`site.js`、`demo-data.js`、`demo-api.js`、`build.sh`），透過 `sh site/build.sh <out>` 組裝靜態網頁與合成資料互動展示版（`./demo/`）。展示版由 [web/](web/) 介面、合成基準 [fixtures/go-demo/](fixtures/go-demo/) 與靜態攔截層 [site/demo-api.js](site/demo-api.js) 組成，不更動核心應用原始碼。
- **English (en)**: The Bloodhound homepage source lives under [site/](site/) and builds via `sh site/build.sh <out>` into a static site plus a self-contained synthetic Live Demo (`./demo/`). The demo stages [web/](web/) alongside [fixtures/go-demo/](fixtures/go-demo/) and [site/demo-api.js](site/demo-api.js) without modifying core application source files.

### 頂欄導覽契約 / Top Navigation Bar Contract

- **繁體中文（zh-TW）**：頂欄 `.site-header` 固定高 64 px，採用產品主色 `--color-brand-primary`（`#A65718`）配 `#FFFFFF` 文字與柔和陰影。左側品牌圖標 `mark.svg` 保留白底邊框（`padding: 3px; background: #fff; border-radius: 12px`）以維持清晰辨識。每個主導覽文字連結前皆附 18–20 px 線性 SVG 圖示；右側依序配置分段式語言切換器（`EN` / `繁中`，`role="group"`、`data-locale`、`aria-pressed`）、`Live Demo`（`./demo/`，`data-nav-demo="true"`）與 `GitHub`（`https://github.com/kywk/bloodhound`）。視口寬度 `<= 960 px` 時由漢堡按鈕開合選單，支援 `Escape` 與點擊外部關閉並回復焦點，桌面與行動版皆零水平溢位。
- **English (en)**: The sticky 64 px `.site-header` uses `--color-brand-primary` (`#A65718`) with `#FFFFFF` foreground text. The brand mark (`mark.svg`) keeps a crisp white frame (`padding: 3px; background: #fff; border-radius: 12px`). Every `<nav>` link renders an 18–20 px inline stroke SVG icon before its label. Right-aligned controls provide the segmented `EN` / `繁中` language switcher (`role="group"`, `data-locale`, `aria-pressed`), `Live Demo` (`./demo/`, `data-nav-demo="true"`), and `GitHub` (`https://github.com/kywk/bloodhound`). At `<= 960 px`, a drawer toggle opens and closes cleanly via click or `Escape` (restoring focus) with zero horizontal overflow.

### 五段式頁面結構與文案原則 / 5-Part Section Order & User-Oriented Copy

1. **Hero 區 / Hero Area (`#top`)**：呈現使用者價值標題、精簡重點摘要、直接進入 `Live Demo` 與 `UI Preview` 的行動按鈕，搭配品牌插畫與逐跳流向示意圖。
2. **核心價值 / Core Value (`#core-value`)**：**先說明使用者與團隊目前的痛點**（盲改 API 欄位、漏掉下游畫面異常或嚴格解析器炸裂、靜態文件過期與誤把沒查到當安全），**再說明 Bloodhound 的解法**（跨版本逐跳追查、三種明確判定、每次讀取重驗權限）。
3. **UI／UX 預覽 / UI / UX Preview (`#workbench` + `#explorer`)**：內嵌真實色票與互動模式的工作台與深色架構探索，並提供一鍵開啟完整合成 `Live Demo`。
4. **專案專屬章節 / Project-Specific Section (`#capabilities`)**：說明三種判定規則（有影響 / `Affected`、待確認 / `Needs Review`、已排除 / `Excluded`）與四項核心設計邊界。
5. **簡易快速開始 / Simple Quick Start (`#quickstart`)**：精簡介紹單一 Go 二進位示範命令（`go run . -demo`）與各文件導覽連結，細節導回專案文件。

- 文案以使用者故事與實際工程情境為中心，避免過度深入實作細節，方便讀者快速理解價值並透過文件深入設定。

### 雙語與零外部依賴 / Bilingual Scope & Zero-CDN Policy

- **雙語範圍 / Bilingual Scope**：官網預設以英文載入（`<html lang="en">`），透過頂欄切換器在原頁切換英文（`en`）與繁體中文（`zh-TW`），涵蓋靜態 HTML 與互動式預覽資料（[site/demo-data.js](site/demo-data.js)）。本雙語對齊範圍僅限官網與 `DESIGN.md`；核心產品應用頁面維持既有語言，Bloodhound 示範模式依既有設計免登入直接進入工作台（正式環境由反向代理驗證身分）。
- **互動狀態 / Interaction state**：切換語系只重新翻譯，保留目前案例、搜尋與篩選、各路徑展開及分析進度、架構探索節點；重新點選目前語系不重繪。切換案例是有意的重設。 Locale changes preserve the active scenario, filters, search, path expansion, analysis status, and explorer selection; selecting the same locale is a no-op. Selecting a scenario explicitly resets its preview.
- **零外部 CDN / Zero External CDN**：字體僅使用本機 `"Inter", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, sans-serif` 與等寬字堆疊，不載入任何外部字體或腳本 CDN。

## 產品線聯動 / Cross-Project Synchronization

共用字體、間距、色彩語意、頂欄／導覽架構、登入框架與共用元件等重大設計變更，必須同步核對並更新全部七個相關專案：**Airedale（含 Collie）**、**Bloodhound**、**Charlotte**、**Corgi**、**Husky**、**Pointer**、**Whippet**。頂欄異動同步核對產品線一致規範；尋血獵犬圖像、品牌色與業務互動由本產品維護。適用產品同步更新實作、設計與回歸，記錄例外理由。共用設計採 SemVer，架構或視覺語言重大變動升主版，新增規範升次版，一致性修正升修訂版。

**Synchronization Policy (en):** Major design changes affecting typography, spacing, semantic color tokens, navigation bar/shell patterns, login framework, or shared components MUST be synchronized across all seven related repositories (`airedale` incl. Collie, `bloodhound`, `charlotte`, `corgi`, `husky`, `pointer`, and `whippet`), updating implementations, `DESIGN.md` specifications, and regression checks together under SemVer.
