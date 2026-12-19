---
name: 生成小排信息網頁
description: >-
  將排聚會（group-meeting）新增子目錄中的屬靈信息圖片（如《職事文摘》掃描/截圖）完整擷取文字，產生 Markdown 檔、手機友善的響應式全文網頁（index.html）與綱要摘要網頁（摘要.html），並同步更新總目錄（雙按鈕連結）與前後篇導航連結。當使用者提及新增小排信息子目錄、整理屬靈信息圖片成網頁、或執行「生成小排信息網頁」時啟用此技能。
---

# 生成小排信息網頁

此技能定義將 `group-meeting` 子目錄中的屬靈信息圖片（通常為《職事文摘》共 8 頁直排截圖）轉換為標準 Markdown、響應式全文網頁 (`index.html`) 與綱要摘要網頁 (`摘要.html`) 的完整規範與流程。

---

## 標準作業流程 (Workflow)

### 步驟 1：檢視子目錄與讀取圖片
1. 確認目標子目錄路徑（例如 `group-meeting/<子目錄名稱>/`）內的所有圖片檔案（`.png`, `.PNG`, `.jpg`, `.jpeg`）。
2. 依檔名順序使用 `read_file` 檢視每一張圖片，辨識以下資訊：
   - **篇題名稱**（以首頁大標題為準；若子目錄名稱因打字或符號簡化略有差異，**請保留子目錄名稱不變**，但文章內文與網頁標題使用圖片上的正確篇題）。
   - **專欄類別**：圖片頁眉右上角標示（如：`真理`、`生命`、`事奉`、`福音` 等）。
   - **卷期與頁碼**：圖片頁尾標示（如：`第十一卷．第三期`）。
   - **完整內文**：注意原文為**繁體中文直排（由右至左、由上至下）**，且常分為上下兩欄。請逐字精確轉錄，保留完整標點符號（如『』、「」、—、…）與經節括號出處，以及最後一頁的「參讀」書目。
   - **異體字規範**：維持原文用字習慣（如：`裏`、`纔`、`彀`、`豫`、`喫`、`題` 等）。

### 步驟 2：建立 Markdown 檔案 (`<篇題名稱>.md`)
在該子目錄下建立 `<篇題名稱>.md`，結構如下：
```markdown
# <篇題名稱>

<引言段落 1>

<引言段落 2（若有）>

## <小標題一>

<內文段落...>

## <小標題二>

<內文段落...>

---

> （參讀：<參讀書目內容>。）
```

### 步驟 3：建立全文網頁 (`<子目錄名稱>/index.html`) 與綱要摘要網頁 (`<子目錄名稱>/摘要.html`)
1. 讀取 HTML 範本：[article-template.html](./references/article-template.html)（內建支援 **`22px / 26px / 30px`** 三級字體大小循環切換、Sepia / Light / Dark 主題模式切換、側邊欄漢堡選單目錄導航、以及頂部 **「📖 閱讀全文 / 📋 綱要摘要」** 雙按鈕切換列 `.mode-tabs`）。
2. **統一主題色與共用 CSS 鐵律**：
   - 所有文章（不論專欄為生命、真理、事奉或福音）**一律統一採用護眼綠色系主題**（已直接內建於 `references/article-template.html` 中，不再依專欄類別分色）：
     - Sepia：`--accent-color: #215a36`、`--accent-light: rgba(33, 90, 54, 0.08)`
     - Light：`--accent-color: #27673e`、`--accent-light: rgba(39, 103, 62, 0.08)`
     - Dark：`--accent-color: #68b984`、`--accent-light: rgba(104, 185, 132, 0.16)`
   - **完整沿用 `<style>` 區塊**：生成 `index.html` 與 `摘要.html` 時，**必須 100% 逐字複製並保留 `references/article-template.html` 的整個 `<style>...</style>` 區塊**，切勿因某篇文章未用到列表、次標題或專欄框而自行刪減或修改共用 CSS，確保所有文章網頁版型與樣式完全一致。

3. **建立全文網頁 (`index.html`)**：
   - 頂部 `.mode-tabs` 設定 `index.html` 為 `.active`。
   - 第一個區塊為 `#sec-intro`，將引言段落包在 `<div class="lead-box">` 內，並在側邊欄目錄列為 `引言：<簡短引言主題>`。
   - 每個主標題使用 `<section id="sec-xxx"><h2 class="section-title">...</h2><p>...</p></section>`，並在側邊欄目錄依序標示 `一、...`、`二、...`。
   - **次標題與分段小標規範**：凡原文有次標題或明顯的重點分段小標（如粗體小標），一律統一使用 `<h3 id="sec-sub-xxx" class="sub-section-title">...</h3>` 獨立呈現，並在側邊欄目錄加入縮排子項 `<li class="toc-item"><a href="#sec-sub-xxx" class="toc-link toc-sub">· ...</a></li>`，避免部分文章用 `<h3>`、部分文章用行內 `<p><strong>` 造成版型不一致。
   - 最後為 `#sec-reference`（`<div class="reference-box">📖 參讀：...</div>`），並在側邊欄目錄列為 `參讀書目`。
   - 設定頁尾導航 (`.footer-nav`)：左側按鈕連結至上一篇文章（`../<上一篇子目錄>/index.html`），右側按鈕連結回總目錄（`../index.html`）。

4. **建立綱要摘要網頁 (`摘要.html`)**：
   - **必須完整保留與 `article-template.html` / `index.html` 100% 一致的 `<style>` 區塊**、統一綠色主題與 `22px / 26px / 30px` 字級切換，適合長輩手機閱讀。
   - 頂部 `.mode-tabs` 設定 `摘要.html` 為 `.active`。
   - **摘要內容結構與長度規範**（比照《以撒豫表父神的愛子基督/摘要.html》）：
     - 分為 **壹、貳、參、肆、伍、陸（或柒）** 共 6～7 個大點，涵蓋引言與各段落核心負擔。
     - 壹、引言使用 `<div class="lead-box">` 濃縮全篇核心啟示（約 3～4 句話）。
     - 貳～柒大點依內容性質使用 `<ul class="summary-list">` 或 `<ol class="summary-list">`，每點以 `<li><strong>重點小標（含經節出處）：</strong>精煉說明內容...</li>` 呈現，條理分明、重點加粗醒目。
   - 側邊欄目錄 (`drawer-toc-list`) 對應列出 `壹、...` 至 `柒、...` 及 `參讀出處`。
   - 頁尾導航 (`.footer-nav`) 左側按鈕指向 `index.html`（`📖 閱讀本篇全文`），右側按鈕指向 `../index.html`（`聚會文章列表 →`）。

### 步驟 4：更新上一篇文章的頁尾導航與根目錄 `group-meeting/index.html`
1. **更新上一篇文章的 `index.html`**：
   - 將原本指向 `../index.html`（返回目錄）的右側導航按鈕，改為指向新文章 `../<新子目錄名稱>/index.html`：
     ```html
     <a href="../<新子目錄名稱>/index.html" class="nav-card-btn" style="text-align: right;">
       <span class="nav-card-sub">下一篇</span>
       <span class="nav-card-title"><新篇題名稱> →</span>
     </a>
     ```
2. **更新總目錄 `group-meeting/index.html`**：
   - 在 `<meta name="description">` 中加入新篇題名稱。
   - 在 `.article-list` 最下方新增一張 `.article-card`（包含 **「📖 全文連結」** 與 **「📋 摘要連結」** 並列雙按鈕）：
     ```html
     <div class="article-card">
       <span class="card-badge"><類別>篇 · 職事文摘 <卷期></span>
       <h2 class="card-title"><新篇題名稱></h2>
       <p class="card-desc">
         <2～3 句精煉摘要，概述本篇信息核心負擔>
       </p>
       <div class="card-meta">
         <span><頁數> 頁內容完整擷取</span>
         <span>含 <引言+小標題總數> 個段落目錄導航</span>
       </div>
       <div class="card-actions">
         <a href="<新子目錄名稱>/index.html" class="card-btn card-btn-primary">📖 全文連結</a>
         <a href="<新子目錄名稱>/摘要.html" class="card-btn card-btn-secondary">📋 摘要連結</a>
       </div>
     </div>
     ```

### 步驟 5：驗證檢查
- 確認 `group-meeting/.gitignore` 已忽略圖片檔（`*.jpg`, `*.jpeg`, `*.png`, `*.PNG`），不會將圖片加入 Git 追蹤。
- **CSS 一致性檢查**：確認新生成的 `index.html` 與 `摘要.html` 的 `<style>...</style>` 區塊與 `references/article-template.html` **完全一致（0 差異）**。
- 確認 `index.html` 與 `摘要.html` 的所有內部錨點 (`#sec-...`) 與側邊欄目錄連結 (`href="#sec-..."`) 完全對應。
- 確認總目錄雙按鈕連結、內頁頂部「閱讀全文 / 綱要摘要」切換按鈕、以及前後篇導航相對路徑正確無誤。

### 步驟 6：Git 推送與產生短網址連結
1. **網域規範**：本網站已由 `https://jerry-artila.github.io` 映射至自訂網域 **`https://www.blowing-in-the-wind.net`**（注意需包含 `www.`）。
   - 總目錄網址：`https://www.blowing-in-the-wind.net/group-meeting/`
   - 全文網址：`https://www.blowing-in-the-wind.net/group-meeting/<URL-encoded子目錄名稱>/index.html`
   - 摘要網址：`https://www.blowing-in-the-wind.net/group-meeting/<URL-encoded子目錄名稱>/%E6%91%98%E8%A6%81.html`
2. **產生短網址（is.gd）**：
   為避免中文路徑經過 URL 編碼後過長不便分享（如 LINE 群組傳送），提供連結給使用者 review 時，**必須使用 `is.gd` 將網址轉換為短網址**（使用 `--data-urlencode` 確保已編碼的中文路徑不會被二次解碼）：
   ```bash
   curl -s --get --data-urlencode "format=simple" --data-urlencode "url=<完整URL-encoded網址>" "https://is.gd/create.php"
   ```
3. **回覆格式**：向使用者回報時，清楚列出：
   - 📖 **最新信息《篇題名稱》— 全文閱讀**（短網址 + 原網址）
   - 📋 **最新信息《篇題名稱》— 綱要摘要**（短網址 + 原網址）
   - 📚 **排聚會追求系列總目錄**（短網址 + 原網址）
