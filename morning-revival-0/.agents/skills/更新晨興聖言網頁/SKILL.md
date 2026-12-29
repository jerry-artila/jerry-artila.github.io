---
name: 更新晨興聖言網頁
description: >-
  執行《晨興聖言》自動化更新管線（scripts/fetch_mr.py），從淡水會所來源網站擷取最新特會與週次內容，並自恢復本聖經網站（line.twgbr.org）擷取本週讀經完整純經文，依 <特會名稱>/<第X週>/ 輸出 9 個標準 Markdown 檔並通過品管驗證，使用 md2html 套用專案樣式表（.md2html.css）批次轉換為手機友善 HTML 網頁，同步推送至 GitHub，最後產生該週首頁（index.html）的 is.gd 短網址供分享。當使用者告知「來源網站已經更新」、「更新晨興聖言」或要求執行晨興聖言更新流程時啟用此技能。
---

# 更新晨興聖言網頁

此技能定義 `morning-revival` 專案的標準自動化更新、`md2html` 靜態網頁轉檔、GitHub 同步部署與本週首頁（`index.html`）短網址產出流程。

> 樣式微調由使用者自行手動執行 `md2html studio` 處理，本流程**不自動啟動** `md2html studio`。

---

## 標準作業流程（Workflow）

### 步驟 1：擷取最新晨興聖言與本週讀經，並通過品管驗證
在 `morning-revival/` 專案根目錄執行擷取與驗證管線：
```bash
python3 scripts/fetch_mr.py
```
1. 確認腳本成功自來源網站（`https://churchintamsui.wixsite.com/index/morning-revival`）解析出：
   - 特會名稱與資料夾（`<特會名稱>`，並更新 `series.json`）
   - 週次（`<第X週>`）、篇題與讀經範圍
2. 確認腳本成功自臺灣福音書房新舊約聖經恢復本（`https://line.twgbr.org/recoveryversion/bible/`）擷取本週讀經經文，並於 `<特會名稱>/<第X週>/` 輸出全數 **9 個 `.md` 檔案**：
   - `index.md`（該週首頁／經文匯總）
   - `本週讀經.md`（本週讀經完整純經文）
   - `綱目.md`（1～5 層完整綱目）
   - `週一.md` ～ `週六.md`
3. 確認 SRS 3.0 品管驗證全數通過。若驗證輸出出現「內容完整性提醒」（例如來源網站某日漏填或本週讀經擷取失敗），務必於最終回覆中明確提醒使用者。

---

### 步驟 2：使用 `md2html` 批次轉換為 HTML 網頁
確認全域 `md2html` CLI 可用，並對本週子目錄執行輕量批次轉檔（`--math none` 關閉 KaTeX 載入以加快手機開啟速度）：
```bash
md2html --version && md2html -r --math none "<特會名稱>/<第X週>"
```
1. `md2html` 會自動向上探索並套用專案根目錄的 `.md2html.css`（包含 Studio 閱讀樣式、`index.md` 每日標題 `→` 點擊提示與全頁右下角浮動 `↑` 回頂部按鈕）。
2. 確認指令結束碼為 `0`，且 `<特會名稱>/<第X週>/` 下已產出全部 **9 個非空 `.html` 檔案**（`index.html`、`本週讀經.html`、`綱目.html`、`週一.html` ～ `週六.html`）。
3. **不自動啟動 `md2html studio`**。

---

### 步驟 3：同步推送至 GitHub
1. 檢查 `git status`（僅針對 `morning-revival/` 內之變更進行暫存，避免誤納入其他子專案未追蹤或修改中的檔案）。
2. 若本地分支落後遠端，先執行 `git pull --ff-only`。
3. 暫存本次新增／更新的特會與週次檔案（以及若有調整的規格、腳本或樣式檔），提交並推送至 `origin/main`：
   ```bash
   git add "<特會名稱>/"
   git commit -m "Update morning-revival: <特會名稱> <第X週>"
   git push origin main
   ```

---

### 步驟 4：產生 `index.html` 短網址（`is.gd`）並回報
1. **網域與網址編碼規範**：
   - 本網站透過 GitHub Pages 自訂網域 **`https://www.blowing-in-the-wind.net`**（含 `www.`）提供服務。
   - 該週首頁完整公開網址格式（中文目錄名需做 UTF-8 URL 編碼，保留 `/`）：
     `https://www.blowing-in-the-wind.net/morning-revival/<URL-Encoded-特會名稱>/<URL-Encoded-第X週>/index.html`
2. **產生完整 URL 並呼叫 `is.gd` API 取得短網址**（使用 `--data-urlencode` 避免已編碼的中文路徑被二次解碼）：
   ```bash
   FULL_URL=$(python3 -c "import urllib.parse, sys; print('https://www.blowing-in-the-wind.net/morning-revival/' + urllib.parse.quote(sys.argv[1]) + '/' + urllib.parse.quote(sys.argv[2]) + '/index.html')" "<特會名稱>" "<第X週>")
   SHORT_URL=$(curl -s --get --data-urlencode "format=simple" --data-urlencode "url=${FULL_URL}" "https://is.gd/create.php")
   echo "FULL_URL=${FULL_URL}"
   echo "SHORT_URL=${SHORT_URL}"
   ```
3. **最終回報格式**：向使用者清楚回報：
   - **特會名稱、週次、篇題與讀經範圍**（附 `index.md` 與 `index.html` 可點擊 `file://` 連結）
   - **驗證與轉檔摘要**（9 個 `.md` / `.html` 檔狀態，以及若有內容完整性提醒）
   - **GitHub 同步狀態與 commit hash**
   - **本週首頁短網址（`is.gd`）**與**完整公開網址**（附註 GitHub Pages 部署約需 1～2 分鐘生效）
