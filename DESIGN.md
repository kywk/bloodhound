---
design-version: 1.0.0
navigation-pattern: topbar
---

# Bloodhound 介面設計

Bloodhound 讓維運工程師分析 API 欄位異動對下游服務與畫面的影響。影響分析建立可重驗的報告，架構探索提供唯讀呼叫圖與清單。兩頁共用 [shell.css](web/shell.css) 和 [shell.js](web/shell.js)。

## 品牌與色彩

[品牌目錄](web/brand/) 的尋血獵犬圖像為暫定版。完整識別用 logo.png，頂欄用 mark.svg，分頁用 favicon.svg，驗證入口用 login-art.png。工作台保留報告空間，頂欄以圖標搭配文字。

| CSS 變數 | 用途與值 |
|---|---|
| `--color-brand-primary`、`--color-brand-hover`、`--color-brand-subtle` | 主操作 #A65718、懸停 #88430F、淡底 #FCF1E6 |
| `--color-surface`、`--color-background`、`--color-border` | 白色 #FFF、頁底 #F5F7FA、分隔 #DFE5EC |
| `--color-text-primary`、`--color-text-secondary` | 本文 #1C293B、輔助文字 #58677A |
| `--nav` | 主色 34% 混合 #091629，深底配白字 |
| `--header-height`、`--sidebar-width`、`--sidebar-collapsed-width` | 64、248、68 px。側欄值只供產品線對照 |
| `--radius-sm`、`--radius-md`、`--radius-lg` | 8、12、16 px |
| `--spacing-unit`、`--font-size-body` | 間距單位 4 px、本文 14 px |

採本機 Inter、Noto Sans TC 和系統字體，技術識別碼用等寬字。頁名 24、區塊 18、導覽 15、分組 12 px。內容外距以 24 px 為基準，左右隨視窗調整為 16 至 40 px。導覽列項目與一般欄位高 40 px，按鈕基準 36 px，線性圖示 20 px。緊密的圖表工具及行內連結可縮小，保留鍵盤焦點和文字名稱。對話框使用原生 dialog、具名標題與可捲動內容。完成提示在右上約 3 秒，錯誤留在操作附近，進度與判定保留文字。

## 身分與導覽

- 身分由站點代理處理。首次載入目錄或呼叫圖收到 401 時，顯示企業驗證入口。站點登入後按「重新驗證身分」重載原網址。代理未提供通用登入或登出網址，前端不收密碼、不建立登入狀態。
- 驗證頁桌機左 55% 放完整插畫、產品名和定位，右 45% 白底、內容上限 400 px、按鈕高 48 px。寬度 800 px 以下上下排列，高度 540 px 以下優先顯示操作。
- 頂欄圖標回工作台。次導覽顯示目前專案、頁面與示範狀態。右上「更多功能」顯示工作區和站點帳號，僅工作台管理者可進入 AI 設定。寬度 960 px 以下由左上按鈕開合主導覽。Esc 或點選空白處關閉並回復焦點，切至其他控制項時保留新焦點。跨越 960 px 斷點時，若焦點仍在即將收起的「AI 設定」，焦點回到「更多功能」。

## 業務互動與驗收

工作台並列變更案與報告，窄版先編輯再讀報告。保留版本指定、多欄位、判定篩選、AI 狀態與來源重驗。紅、黃、綠判定搭配圖示及文字。依[探索規格](docs/requirements/architecture-explorer.md)保留深色頁面，維持服務色、流向和選取對比。目錄與明細可獨立收合，兩者皆收合時圖面滿寬。960 × 540 px 仍用 3D 圖，圖例在畫布下方獨立換行，不遮住節點標籤。工具列換行時保留完整視角操作，無須捲動即可重設視角。900 px 以下使用等價清單，600 px 以下逐列附欄名。保留 Ctrl／⌘ K、分享重查及帶入同版操作。

以 WCAG 2.2 AA 為目標。驗收鍵盤、焦點、減少動態、200% 放大與整頁無橫向溢位。依[驗收命令](.agent-rules/verification.md)重播，涵蓋站點拒絕與重試、窄版選單、時間與版本錯誤、報告和探索。截圖只用合成資料。

## 產品線聯動

共用字體、間距、色彩語意、登入及元件變動，逐一核對 Airedale（含 Collie）、Bloodhound、Charlotte、Corgi、Husky、Pointer、Whippet。頂欄異動同步核對 Pointer 和 Airedale。尋血獵犬圖像、品牌色與業務互動由本產品維護。適用產品同步更新實作、設計與回歸，記錄例外理由。共用設計採 SemVer，架構或視覺語言重大變動升主版，新增規範升次版，一致性修正升修訂版。
