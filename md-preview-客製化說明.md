# Markdown 預覽與列印客製化說明

記錄本次針對 Markdown 文件在 **VS Code 預覽** 與 **列印** 外觀所做的全部調整（2026-12-26）。

## 目標

讓 VS Code 內建 Markdown 預覽、以及 VS Code Print 擴充功能列印的 Markdown，
外觀盡量比照 `md2html` 產出的 HTML（`group-meeting`、`morning-revival`、`宗教哲學` 三個目錄的 `.md2html.css` 已統一為同一套設定，以 `morning-revival` 為基準），
列印時再額外做緊湊化。

## 涉及檔案

| 檔案 | 角色 |
|---|---|
| [my-md-preview.css](my-md-preview.css) | 主要樣式表：供 VS Code Markdown 預覽與列印使用（經 `markdown.styles`、`print.markdown.stylesheets` 套用） |
| [宗教哲學/.md2html.css](宗教哲學/.md2html.css) | md2html 專案樣式；在 `/* md2html:studio:end */` 下方手寫自訂 CSS（studio 不會覆寫） |
| [宗教哲學/緣起.html](宗教哲學/緣起.html) | 由 md2html 重新產生，內嵌上述 CSS |
| `.vscode/settings.json`（未進版控，`.vscode` 在 `.gitignore`） | 列印相關的 workspace 設定 |
| VS Code 使用者設定（原有設定） | `"markdown.preview.fontSize": 16`、`"markdown.styles": ["my-md-preview.css"]` |

## 問題與根因

1. **```` ```無常``` ```` 寫在同一行，只是行內程式碼**：Markdown 只會產生 `<code>無常</code>`，
   不會有 `<pre><code>`；原本只寫 `pre` / `pre code` 選擇器完全匹配不到，所以樣式「起不到作用」。
   要產生程式碼區塊，` ``` ` 必須單獨成行。
2. **套錯檔案**：VS Code 預覽用 `my-md-preview.css`，但 `md2html` 產生的 HTML 只讀用目錄下的 `.md2html.css`（與內建預設樣式）。
   兩邊都要各自設定才會生效。

## my-md-preview.css 的改造內容

### 1. 重現 md2html 樣式

- **CSS 變數**：完整複製統一後 `.md2html.css` 的 `:root` 變數（`--font-size-base: 24px`、`--line-height: 1.8`、
  `--letter-spacing: 0.02em`、`--max-width: 860px`、段落間距、清單縮排與項目間隔、h1~h6 尺寸（h1 1.5rem、h2 1.5rem、h3 1.25rem）、quote 相關變數、亮色色彩系統）。
- **版面**：`html` 基準字級為 `calc(24px * --font-scale)`；md2html 原本的 `main.md-content`
  （置中 860px、`padding: 2rem 1.25rem 4rem`）改套在 `body` 上。
- **標題**：h1 深色＋2px 下邊框（1.5rem）、h2 `#1e3a8a`＋1px 下邊框、h3 `#1d4ed8` 等各自顏色與字級。
- **段落／連結／分隔線／清單**：沿用 `--paragraph-spacing`、`--list-indent`、`--list-item-gap`、`::marker` 樣式。
- **引用區塊**：左側 5px 綠框（`#27d01b`）、斜體、圓角 15px、padding 與背景色；含 `::before` 引號規則（目前 `--quote-mark-content: none`，不顯示）。
- **程式碼**
  - 行內 `code`：等寬字型、0.9em、`#faf6f9` 底、`#b91c5c` 字、padding `0.15em 0.4em`、4px 圓角。
  - `pre`：`#faf6f9` 底、1px 邊框、8px 圓角、padding `12px 16px`、可水平捲動。
  - `pre code`：透明底、繼承字色、字級 16px、無 padding。
- **表格**：折疊邊框、表頭底色、隔列底色、小螢幕可水平捲動。
- **其他**：圖片圓角、數學公式區塊（`.math-display` / `.math-inline`）、`max-width: 640px` 窄螢幕調整、列印樣式。
- **選擇器前綴 `body` 並在關鍵屬性加 `!important`**：蓋過 VS Code 內建預覽樣式表的規則。

### 2. 固定淺色主題

- 原本做過 `body.vscode-dark` 暗色變數，依需求**移除**：即使 VS Code 是暗色模式，預覽仍維持淺色配色（對應 `.md2html.css` 的亮色設定）。
- `html` 背景固定 `#ffffff !important`；不再用 `html:has(body.vscode-dark)` 切暗底。

## 宗教哲學/.md2html.css 的改造內容

在 `/* md2html:studio:end */` 之後新增「手寫自訂樣式」區塊：

- `code`：等寬字型、`#faf6f9` 底、`#b91c5c` 字、padding、圓角（行內程式碼）。
- `pre`：`#faf6f9` 底、8px 圓角、padding `12px 16px`、可水平捲動。
- `pre code`：透明底、繼承字色、字級 16px、無 padding。
- `html[data-theme="dark"] code / pre`：暗色模式配色（`#2a1f33` / `#f472b6`、`#1a1420`）。

之後以 `md2html -i 宗教哲學/緣起.md -o 宗教哲學/緣起.html` 重新產生 HTML，確認新 CSS 已內嵌。

## 列印客製化

### 1. VS Code Print 擴充功能設定（`.vscode/settings.json`）

```json
{
  "print.markdown.stylesheets": [
    "workspace.resource/my-md-preview.css"
  ],
  "print.general.filepathHeadingForIndividuallyPrintedDocuments": false
}
```

- `print.markdown.stylesheets`：列印渲染 Markdown 時套用 `my-md-preview.css`（擴充功能會先載入內建 `default-markdown.css`，自訂樣式在後可覆蓋）。
- `print.general.filepathHeadingForIndividuallyPrintedDocuments: false`：移除列印文件頂端的檔案路徑標題（例如「宗教哲學/緣起.md」）。

### 2. 列印樣式（my-md-preview.css 的 `@media print`）

- 不再把字級縮成 12pt、改成黑白；保留畫面的藍色標題、粉紅程式碼等。
- 加 `print-color-adjust: exact`，讓底色與邊框在列印時不被白化。
- 標題群組補上 `font-family: var(--font-body)`，避免被 Print 擴充內建的標題 `sans-serif` 蓋掉。
- 分頁控制：標題 `page-break-after: avoid`；`pre`、`blockquote`、`table`、`img` 加 `break-inside: avoid`。
- **緊湊化字級與行距**（透過覆寫 CSS 變數，其餘尺寸為 rem/em 會等比縮小）：

| 變數 | 畫面 | 列印 |
|---|---|---|
| `--font-size-base` | 24px | 12pt（16px） |
| `--line-height` | 1.8 | 1.5 |
| `--paragraph-spacing` | 1rem | 0.5rem |
| `--list-item-gap` | 0.35rem | 0.15rem |
| `--size-h1` | 1.5rem | 1.5rem |
| `--size-h2` | 1.5rem | 1.4rem |
| `--size-h3` | 1.25rem | 1.2rem |
| `--size-h4` | 1.1rem | 1.05rem |
| `--size-h5` | 1rem | 1rem |
| `--size-h6` | 0.925rem | 0.9rem |

- 其他：`body` 內距列印改為 `0`；`pre code` 列印字級 `0.875em`。

## 驗證方式

- **預覽**：以 Chrome headless 模擬 VS Code 預覽 DOM（`body.vscode-light` / `body.vscode-dark`，並先載入模擬的 VS Code 預設樣式）渲染 [緣起.md](宗教哲學/緣起.md) 內容，確認亮色／暗色主機下都呈現淺色主題且外觀與 md2html 一致。
- **列印**：以 Print 擴充功能的範本結構（內建 `default-markdown.css` + `my-md-preview.css` + 內容）用 Chrome `--print-to-pdf` 產生 PDF，再轉圖檢查；確認整篇 [緣起.md](宗教哲學/緣起.md) 可放入一頁 A4，底色與標題樣式保留。

## 後續微調入口

- 想調整預覽字級：改 `my-md-preview.css` 的 `--font-size-base`。
- 想調整列印字級／行距：改 `@media print` 裡 `:root` 的 `--font-size-base`、`--line-height` 等變數。
- 想恢復列印路徑標題：把 `.vscode/settings.json` 的 `"print.general.filepathHeadingForIndividuallyPrintedDocuments"` 改回 `true` 或刪除。
- 想控制紙張留白：可在 `@media print` 加上 `@page { margin: 12mm 14mm; }`。

## 備註

- Print 擴充功能 log 出現的 `Cannot find module './base16-atelier-dune-light.css'` 是擴充本身對預設配色（`print.sourcecode.colourScheme`）的錯誤，與本次 CSS 無關。
- 本次修改未包含 git commit。
